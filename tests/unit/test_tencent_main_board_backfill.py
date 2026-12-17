import csv
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ashare.collectors import tencent_main_board_backfill as backfill


class TencentMainBoardBackfillTests(unittest.TestCase):
    def test_main_board_membership_classification(self):
        self.assertEqual(backfill.board_for("sh.600000"), "main_sh")
        self.assertEqual(backfill.board_for("sz.000001"), "main_sz")
        self.assertIsNone(backfill.board_for("sh.688001"))
        self.assertIsNone(backfill.board_for("sz.300001"))

    def test_limit_up_uses_main_board_and_st_price_limits(self):
        indexes = {"2026-12-16": 0, "2026-12-17": 1}
        row = {"date": "2026-12-17", "close": "11.00", "name": "普通股份"}
        self.assertEqual(backfill._limit_up_value(row, "10.00", "", indexes), "true")
        st_row = {**row, "close": "10.50", "name": "*ST风险"}
        self.assertEqual(backfill._limit_up_value(st_row, "10.00", "", indexes), "true")
        self.assertEqual(backfill._limit_up_value(row, None, "", indexes), "unknown")

    def test_ipo_no_limit_sessions_are_false(self):
        indexes = {
            "2026-12-14": 0, "2026-12-15": 1, "2026-12-16": 2,
            "2026-12-17": 3, "2026-12-18": 4, "2026-12-21": 5,
        }
        row = {"date": "2026-12-17", "close": "20.00", "name": "新股"}
        self.assertEqual(
            backfill._limit_up_value(row, "10.00", "2026-12-14", indexes), "false"
        )
        row["date"] = "2026-12-21"
        self.assertEqual(
            backfill._limit_up_value(row, "10.00", "2026-12-14", indexes), "true"
        )

    def test_snapshot_publish_backs_up_existing_file_and_persists_limit_flag(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "daily.csv"
            target.write_text("old,data\n1,2\n", encoding="utf-8")
            rows = [{
                "date": "2026-12-17", "code": "sh.600000", "name": "浦发银行",
                "open": "10", "high": "11", "low": "9", "close": "11",
                "volume": "1000", "amount": "11000", "is_limit_up": "true",
            }]
            result = backfill._publish_snapshot(target, rows, {"sh.600000"})
            self.assertTrue(Path(result["backup_path"]).is_file())
            with target.open(newline="", encoding="utf-8-sig") as stream:
                saved = list(csv.DictReader(stream))
            self.assertEqual(saved[0]["is_limit_up"], "true")
            self.assertEqual(result["rows"], 1)


if __name__ == "__main__":
    unittest.main()
