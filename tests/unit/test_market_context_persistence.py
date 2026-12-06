import csv
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from ashare.collectors.market_context_ths import MarketContextCollector


class FakeAK:
    @staticmethod
    def stock_board_industry_name_ths():
        return pd.DataFrame([{"name": "行业A", "code": "881001"}])

    @staticmethod
    def stock_board_concept_name_ths():
        return pd.DataFrame([{"name": "概念A", "code": "301001"}])


class MarketContextTHSPersistenceTests(unittest.TestCase):
    def test_members_and_taxonomy_are_fetched_once_and_shared_across_intraday_versions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            collector = MarketContextCollector(
                data_dir=root / "ths_sectors",
                report_dir=root / "reports",
                sleep=lambda _: None,
                ak_module=FakeAK,
            )
            member_calls = []
            collector._index_frame = lambda sector, start, end: pd.DataFrame([
                {"日期": "2026-12-05", "trade_date": "2026-12-05",
                 "开盘价": 10, "最高价": 12, "最低价": 9,
                 "收盘价": 11, "成交量": 100, "成交额": 200},
            ])
            def fake_members(sector):
                member_calls.append((sector["sector_type"], sector["sector_code"]))
                return [{
                    "snapshot_date": "", "source": "ths_current_snapshot",
                    "sector_type": sector["sector_type"], "sector_code": sector["sector_code"],
                    "sector_name": sector["sector_name"], "stock_code": "600001",
                    "market": "SH", "stock_name": "样本股", "historical_membership": False,
                    "collected_at": "", "snapshot_version": "",
                }]
            collector._members = fake_members

            weekly = collector.collect_members_snapshot(
                trade_date="2026-12-05",
                now=datetime(2026, 12, 5, 8, 30, tzinfo=timezone.utc),
            )
            first = collector.collect_snapshot(
                "0926", trade_date="2026-12-05",
                now=datetime(2026, 12, 5, 9, 26, tzinfo=timezone.utc),
            )
            second = collector.collect_snapshot(
                "1440", trade_date="2026-12-05",
                now=datetime(2026, 12, 5, 14, 40, tzinfo=timezone.utc),
            )

            self.assertEqual(weekly["status"], "PASS")
            self.assertEqual(len(member_calls), 2)
            self.assertEqual(first["sector_membership"]["sectors_fetched"], 0)
            self.assertEqual(first["sector_membership"]["sectors_reused"], 2)
            self.assertEqual(second["sector_membership"]["sectors_fetched"], 0)
            self.assertEqual(second["sector_membership"]["sectors_reused"], 2)
            base = root / "ths_sectors"
            self.assertTrue((base / "members" / "weekly_2026-W49.csv").is_file())
            self.assertTrue((base / "sector_master_snapshot_2026-12-05.csv").is_file())
            self.assertTrue((base / "daily" / "2026-12-05_0926.csv").is_file())
            self.assertTrue((base / "daily" / "2026-12-05_1440.csv").is_file())
            self.assertFalse((base / "members" / "current_2026-12-05_1440.csv").exists())

    def test_persists_ths_daily_members_master_without_overwriting_old_assets(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            old = root / "data" / "eastmoney_sectors" / "keep.csv"
            old.parent.mkdir(parents=True)
            old.write_text("permanent\n", encoding="utf-8")

            collector = MarketContextCollector(
                data_dir=root / "data" / "ths_sectors",
                report_dir=root / "reports",
                sleep=lambda _: None,
                ak_module=FakeAK,
            )
            collector._index_frame = lambda sector, start, end: pd.DataFrame([
                {"日期": "2026-12-04", "trade_date": "2026-12-04",
                 "开盘价": 10, "最高价": 12, "最低价": 9,
                 "收盘价": 11, "成交量": 100, "成交额": 200},
                {"日期": "2026-12-05", "trade_date": "2026-12-05",
                 "开盘价": 11, "最高价": 13, "最低价": 10,
                 "收盘价": 12, "成交量": 120, "成交额": 250},
            ])
            collector._members = lambda sector: [{
                "snapshot_date": "", "source": "ths_current_snapshot",
                "sector_type": sector["sector_type"], "sector_code": sector["sector_code"],
                "sector_name": sector["sector_name"], "stock_code": "600001",
                "market": "SH", "stock_name": "样本股", "historical_membership": False,
                "collected_at": "", "snapshot_version": "",
            }]
            now = datetime(2026, 12, 5, 15, 30, tzinfo=timezone.utc)
            member_result = collector.collect_members_snapshot(
                trade_date="2026-12-05",
                now=now,
            )
            self.assertEqual(member_result["status"], "PASS")
            result = collector.collect(
                "2026-12-04", "2026-12-05", ["2026-12-04", "2026-12-05"],
                now=now,
                snapshot_version="1530",
                collect_members=False,
            )
            base = root / "data" / "ths_sectors"
            self.assertEqual(result["sector_daily"]["status"], "PASS")
            with (base / "daily" / "2026-12-05_1530.csv").open(
                encoding="utf-8-sig", newline=""
            ) as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(len(rows), 2)
            self.assertEqual({row["source"] for row in rows}, {"ths"})
            latest = next(row for row in rows if row["trade_date"] == "2026-12-05")
            self.assertAlmostEqual(float(latest["change_pct"]), 9.0909, places=3)
            self.assertTrue((base / "members" / "weekly_2026-W49.csv").is_file())
            self.assertTrue((base / "sector_master_snapshot_2026-12-05.csv").is_file())
            self.assertEqual(old.read_text(encoding="utf-8"), "permanent\n")


if __name__ == "__main__":
    unittest.main()
