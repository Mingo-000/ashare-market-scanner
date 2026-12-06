import unittest
from pathlib import Path
import tempfile

import pandas as pd
import requests

from ashare.collectors.market_context_ths import MarketContextCollector, _market


class FakeAK:
    @staticmethod
    def stock_board_industry_name_ths():
        return pd.DataFrame([{"name": "行业A", "code": "881001"}])

    @staticmethod
    def stock_board_concept_name_ths():
        return pd.DataFrame([{"name": "概念A", "code": "301001"}])


class MarketContextTHSTests(unittest.TestCase):
    def test_market_mapping(self):
        self.assertEqual(_market("600001"), "SH")
        self.assertEqual(_market("300001"), "SZ")
        self.assertEqual(_market("830001"), "")

    def test_sector_universe_uses_ths_taxonomy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            collector = MarketContextCollector(
                data_dir=root / "data",
                report_dir=root / "reports",
                sleep=lambda _: None,
                ak_module=FakeAK,
            )
            audit = {"sector_universe": {}}
            rows = collector.get_sector_universe("2026-12-06", audit)
            self.assertEqual({row["source"] for row in rows}, {"ths"})
            self.assertEqual({row["sector_type"] for row in rows}, {"industry", "concept"})
            self.assertEqual(audit["sector_universe"]["industry"]["unique_valid"], 1)

    def test_weekly_members_snapshot_is_reused_and_not_refetched_by_intraday_collection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            collector = MarketContextCollector(
                data_dir=root / "data",
                report_dir=root / "reports",
                sleep=lambda _: None,
                ak_module=FakeAK,
            )
            calls = []

            def fake_members(sector):
                calls.append(sector["sector_code"])
                return [{
                    "snapshot_date": "",
                    "source": "ths_current_snapshot",
                    "sector_type": sector["sector_type"],
                    "sector_code": sector["sector_code"],
                    "sector_name": sector["sector_name"],
                    "stock_code": "600001",
                    "market": "SH",
                    "stock_name": "测试股",
                    "historical_membership": False,
                    "collected_at": "",
                    "snapshot_version": "",
                }]

            collector._members = fake_members
            monday = pd.Timestamp("2026-12-07 15:30:00", tz="Asia/Shanghai").to_pydatetime()
            first = collector.collect_members_snapshot(trade_date="2026-12-07", now=monday)
            self.assertEqual(first["status"], "PASS")
            self.assertEqual(len(calls), 2)
            weekly_file = root / "data" / "members" / "weekly_2026-W50.csv"
            self.assertTrue(weekly_file.is_file())

            collector._members = lambda sector: (_ for _ in ()).throw(AssertionError("must not refetch"))
            second = collector.collect_members_snapshot(trade_date="2026-12-08", now=monday)
            self.assertEqual(second["status"], "SKIPPED_ALREADY_COLLECTED_THIS_WEEK")

            def fake_index(sector, start_date, end_date):
                return pd.DataFrame([{
                    "trade_date": end_date,
                    "收盘价": 10.0,
                    "开盘价": 9.8,
                    "最高价": 10.1,
                    "最低价": 9.7,
                    "成交量": 1000,
                    "成交额": 10000,
                }])

            collector._index_frame = fake_index
            intraday = collector.collect_snapshot("0926", trade_date="2026-12-08", now=monday)
            self.assertEqual(intraday["sector_membership"]["sectors_fetched"], 0)
            self.assertEqual(intraday["sector_membership"]["sectors_reused"], 2)
            self.assertEqual(intraday["sector_membership"]["sectors_missing"], 0)
            self.assertEqual(len(calls), 2)

            next_monday = pd.Timestamp("2026-12-14 15:30:00", tz="Asia/Shanghai").to_pydatetime()
            failed_refresh = collector.collect_members_snapshot(
                trade_date="2026-12-14",
                now=next_monday,
            )
            self.assertEqual(failed_refresh["status"], "PARTIAL_USING_PREVIOUS_SNAPSHOT")
            self.assertEqual(failed_refresh["fallback_snapshot_file"], str(weekly_file))
            self.assertFalse((root / "data" / "members" / "weekly_2026-W51.csv").exists())


    def test_403_stops_weekly_members_scan_immediately_and_preserves_previous_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            members_dir = root / "data" / "members"
            members_dir.mkdir(parents=True)
            previous = members_dir / "weekly_2026-W50.csv"
            pd.DataFrame([{
                "snapshot_date": "2026-12-11",
                "source": "ths_current_snapshot",
                "sector_type": "industry",
                "sector_code": "881001",
                "sector_name": "行业A",
                "stock_code": "600001",
                "market": "SH",
                "stock_name": "测试股",
                "historical_membership": False,
                "collected_at": "2026-12-11T16:00:00+08:00",
                "snapshot_version": "WEEKLY",
            }]).to_csv(previous, index=False, encoding="utf-8-sig")

            collector = MarketContextCollector(
                data_dir=root / "data",
                report_dir=root / "reports",
                sleep=lambda _: None,
                ak_module=FakeAK,
            )
            calls = []

            def forbidden(sector):
                calls.append(sector["sector_code"])
                response = requests.Response()
                response.status_code = 403
                response.url = "https://q.10jqka.com.cn/gn/detail/code/301001/"
                response.request = requests.Request("GET", response.url).prepare()
                raise requests.HTTPError("403 Forbidden", response=response)

            collector._members = forbidden
            now = pd.Timestamp("2026-12-14 16:00:00", tz="Asia/Shanghai").to_pydatetime()
            result = collector.collect_members_snapshot(trade_date="2026-12-14", now=now)

            self.assertEqual(calls, ["881001"])
            self.assertEqual(result["status"], "PARTIAL_USING_PREVIOUS_SNAPSHOT")
            self.assertEqual(result["sectors_attempted"], 1)
            self.assertEqual(result["sectors_completed"], 0)
            self.assertEqual(result["sectors_unattempted"], 1)
            self.assertEqual(result["circuit_breaker"]["reason"], "access_denied")
            self.assertEqual(result["circuit_breaker"]["http_status"], 403)
            self.assertEqual(result["errors"][0]["failure_classification"], "access_denied_or_anti_bot")
            self.assertTrue(previous.is_file())
            self.assertFalse((members_dir / "weekly_2026-W51.csv").exists())


    def test_index_403_stops_remaining_sectors_and_does_not_publish_partial_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            collector = MarketContextCollector(
                data_dir=root / "data",
                report_dir=root / "reports",
                sleep=lambda _: None,
                ak_module=FakeAK,
            )
            calls = []

            def forbidden(sector, start_date, end_date):
                calls.append(sector["sector_code"])
                response = requests.Response()
                response.status_code = 403
                response.url = "https://q.10jqka.com.cn/ths/index/881001"
                response.request = requests.Request("GET", response.url).prepare()
                raise requests.HTTPError("403 Forbidden", response=response)

            collector._index_frame = forbidden
            result = collector.collect_snapshot(
                "1530",
                trade_date="2026-12-14",
                now=pd.Timestamp("2026-12-14 15:30:00", tz="Asia/Shanghai").to_pydatetime(),
            )

            self.assertEqual(calls, ["881001"])
            self.assertEqual(result["sector_daily"]["status"], "FAILED_CIRCUIT_BREAKER")
            self.assertEqual(result["sector_daily"]["sectors_attempted"], 1)
            self.assertEqual(result["sector_daily"]["sectors_completed"], 0)
            self.assertEqual(result["sector_daily"]["sectors_unattempted"], 1)
            self.assertEqual(result["sector_daily"]["circuit_breaker"]["http_status"], 403)
            self.assertEqual(
                result["sector_daily"]["sectors_without_history"][0]["failure_classification"],
                "access_denied_or_anti_bot",
            )
            self.assertFalse((root / "data" / "daily" / "2026-12-14_1530.csv").exists())


    def test_weekly_member_change_log_compares_complete_snapshots(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            members_dir = root / "data" / "members"
            members_dir.mkdir(parents=True)
            previous_rows = [
                {
                    "snapshot_date": "2026-12-11", "source": "ths_current_snapshot",
                    "sector_type": "industry", "sector_code": "881001", "sector_name": "行业A",
                    "stock_code": "600001", "market": "SH", "stock_name": "旧股A",
                    "historical_membership": False, "collected_at": "", "snapshot_version": "WEEKLY",
                },
                {
                    "snapshot_date": "2026-12-11", "source": "ths_current_snapshot",
                    "sector_type": "concept", "sector_code": "301001", "sector_name": "概念A",
                    "stock_code": "600002", "market": "SH", "stock_name": "旧股B",
                    "historical_membership": False, "collected_at": "", "snapshot_version": "WEEKLY",
                },
            ]
            pd.DataFrame(previous_rows).to_csv(
                members_dir / "weekly_2026-W50.csv",
                index=False,
                encoding="utf-8-sig",
            )
            collector = MarketContextCollector(
                data_dir=root / "data",
                report_dir=root / "reports",
                sleep=lambda _: None,
                ak_module=FakeAK,
            )

            def current_members(sector):
                code = "600001" if sector["sector_type"] == "industry" else "600003"
                name = "旧股A" if code == "600001" else "新股C"
                return [{
                    "snapshot_date": "",
                    "source": "ths_current_snapshot",
                    "sector_type": sector["sector_type"],
                    "sector_code": sector["sector_code"],
                    "sector_name": sector["sector_name"],
                    "stock_code": code,
                    "market": "SH",
                    "stock_name": name,
                    "historical_membership": False,
                    "collected_at": "",
                    "snapshot_version": "",
                }]

            collector._members = current_members
            now = pd.Timestamp("2026-12-14 08:30:00", tz="Asia/Shanghai").to_pydatetime()
            result = collector.collect_members_snapshot(trade_date="2026-12-14", now=now)

            self.assertEqual(result["status"], "PASS")
            self.assertEqual(result["changes_added"], 1)
            self.assertEqual(result["changes_removed"], 1)
            changes = pd.read_csv(result["changes_file"], dtype=str)
            self.assertEqual(set(changes["action"]), {"add", "remove"})
            self.assertEqual(set(changes["stock_code"]), {"600002", "600003"})


if __name__ == "__main__":
    unittest.main()
