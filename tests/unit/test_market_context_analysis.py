import csv
import json
import tempfile
import unittest
from pathlib import Path

from ashare.analysis.market_context import analyze_market_context, attach_stock_context


class MarketContextAnalysisTests(unittest.TestCase):
    def test_reads_sina_baseline_and_maps_stock_to_industry_and_concept(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            snapshot = base / "members" / "snapshots" / "2026-12-05_baseline"
            snapshot.mkdir(parents=True)
            (snapshot / "manifest.json").write_text(
                json.dumps({"snapshot_id": snapshot.name, "status": "PASS"}), encoding="utf-8"
            )
            with (snapshot / "sector_master.csv").open("w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=[
                    "sector_type", "sector_code", "sector_name", "index_available",
                    "member_count_actual", "membership_status",
                ])
                writer.writeheader()
                writer.writerows([
                    {"sector_type": "industry", "sector_code": "new_a", "sector_name": "行业A",
                     "index_available": "True", "member_count_actual": 1, "membership_status": "COMPLETE"},
                    {"sector_type": "concept", "sector_code": "gn_a", "sector_name": "概念A",
                     "index_available": "True", "member_count_actual": 1, "membership_status": "COMPLETE"},
                ])
            with (snapshot / "members.csv").open("w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=["sector_type", "sector_code", "stock_code"])
                writer.writeheader()
                writer.writerows([
                    {"sector_type": "industry", "sector_code": "new_a", "stock_code": "600001"},
                    {"sector_type": "concept", "sector_code": "gn_a", "stock_code": "600001"},
                ])
            (base / "daily").mkdir()
            with (base / "daily" / "2026-12-05_1530.csv").open("w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=[
                    "sector_type", "sector_code", "change_pct", "volume",
                ])
                writer.writeheader()
                writer.writerows([
                    {"sector_type": "industry", "sector_code": "new_a", "change_pct": 2.5, "volume": 100},
                    {"sector_type": "concept", "sector_code": "gn_a", "change_pct": -1.0, "volume": 200},
                ])
            result = analyze_market_context("2026-12-05", "1530", base)
            self.assertEqual(result["status"], "PASS")
            self.assertEqual(result["summary"]["industry"]["average_change_pct"], 2.5)
            stock = {"code": "sh.600001"}
            attach_stock_context(stock, result)
            self.assertEqual(stock["market_context_industry_names"], "行业A")
            self.assertEqual(stock["market_context_concept_names"], "概念A")

    def test_missing_snapshot_does_not_fallback_to_another_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = analyze_market_context("2026-12-05", "0926", Path(tmp))
            self.assertEqual(result["status"], "MISSING")


if __name__ == "__main__":
    unittest.main()
