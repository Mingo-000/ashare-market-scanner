import unittest
from pathlib import Path
import tempfile

import pandas as pd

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
        collector = MarketContextCollector(
            data_dir=Path("/tmp/unused-data"),
            report_dir=Path("/tmp/unused-report"),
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


if __name__ == "__main__":
    unittest.main()
