"""Partial Sina snapshot diagnostics remain measurable when a daily file is missing."""
import csv
import json
import tempfile
import unittest
from pathlib import Path

from ashare.analysis.market_context import analyze_market_context


class MarketContextPartialSnapshotTests(unittest.TestCase):
    def _write_csv(self, path, rows, fields):
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)

    def test_missing_sector_daily_is_partial_with_zero_quote_coverage(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            snapshot = root / "members" / "snapshots" / "2026-12-01_baseline"
            snapshot.mkdir(parents=True)
            (snapshot / "manifest.json").write_text(
                json.dumps({"status": "PASS", "snapshot_id": "2026-12-01_baseline"}),
                encoding="utf-8",
            )
            self._write_csv(
                snapshot / "sector_master.csv",
                [{
                    "sector_type": "industry", "sector_code": "ind_a",
                    "sector_name": "行业A", "index_available": "true",
                    "membership_status": "COMPLETE", "member_count_actual": 1,
                }],
                ["sector_type", "sector_code", "sector_name", "index_available",
                 "membership_status", "member_count_actual"],
            )
            self._write_csv(
                snapshot / "members.csv",
                [{"stock_code": "600001", "sector_type": "industry", "sector_code": "ind_a"}],
                ["stock_code", "sector_type", "sector_code"],
            )

            result = analyze_market_context("2026-12-02", "1530", context_root=root)

            self.assertEqual(result["status"], "PARTIAL")
            self.assertAlmostEqual(result["summary"]["sector_daily_coverage"], 0.0)
            self.assertAlmostEqual(result["summary"]["industry_sector_daily_coverage"], 0.0)
            self.assertEqual(result["summary"]["industry_expected_sector_count"], 1)
            self.assertEqual(result["summary"]["industry_collected_sector_count"], 0)
            self.assertAlmostEqual(result["summary"]["membership_sector_coverage"], 1.0)
            self.assertTrue(any("2026-12-02_1530.csv" in item for item in result["missing_files"]))

    def test_missing_baseline_reports_unknown_denominator_without_crashing(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = analyze_market_context("2026-12-02", "1530", context_root=Path(tmp))
            self.assertEqual(result["status"], "MISSING")
            self.assertIsNone(result["summary"]["sector_daily_coverage"])
            self.assertIsNone(result["summary"]["membership_sector_coverage"])


if __name__ == "__main__":
    unittest.main()
