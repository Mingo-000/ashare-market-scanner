"""Collection failures must not block a valid 15:30 diagnostic report."""
import csv
import tempfile
import unittest
from pathlib import Path

from ashare.reporting.lifecycle import validate_report, write_manifest


class DailyCloseReportDeliveryTests(unittest.TestCase):
    def test_partial_board_and_missing_market_data_do_not_fail_artifact_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            csv_names = [
                "沪深主板AB与收盘涨停交集.csv",
                "close_candidates.csv",
                "limit_up_candidates.csv",
                "沪深主板全市场逐股筛选结果.csv",
            ]
            for name in csv_names:
                with (root / name).open("w", newline="", encoding="utf-8-sig") as handle:
                    csv.writer(handle).writerow(["code", "name"])

            report = {
                "trade_date": "2026-12-09",
                "candidate_count": 0,
                "limit_up_pool_count": 0,
                "main_board_universe_rows": 0,
                "board_status": {
                    "main_sh": {"status": "PARTIAL"},
                    "main_sz": {"status": "FAILED"},
                    "chinext": {"status": "NOT_REQUESTED"},
                    "star": {"status": "NOT_REQUESTED"},
                },
                "market_context": {"status": "MISSING"},
                "data_quality_status": "FAIL",
                "failure_types": [{"type": "industry_sector_quotes", "status": "FAIL"}],
                "candidates": [],
            }

            quality = validate_report("daily_close", report, root, csv_names)

            self.assertEqual(quality["status"], "PASS")
            self.assertEqual(quality["errors"], [])

            manifest_path = write_manifest(
                "daily_close", report, root, quality, run_id="unit-test",
            )
            import json
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(manifest["status"], "DIAGNOSTIC_NOT_FORMAL")


if __name__ == "__main__":
    unittest.main()
