import csv
import json
import tempfile
import unittest
from pathlib import Path

from ashare.analysis.market_context import analyze_market_context, attach_stock_context
from ashare.analysis.data_access.market_snapshots import resolve_market_context_files


class MarketContextSinaAnalysisTests(unittest.TestCase):
    def test_live_snapshot_uses_nearest_prior_date_sector_snapshot_for_volume_comparison(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            daily = base / "daily"
            daily.mkdir()
            for filename in (
                "2026-12-08_live_142300000000.csv",
                "2026-12-09_1440.csv",
                "2026-12-09_live_141900000000.csv",
                "2026-12-09_live_142500000000.csv",
            ):
                (daily / filename).write_text("fixture", encoding="utf-8")
            resolved = resolve_market_context_files(
                "2026-12-10", "live_142300000000", context_root=base,
            )
            self.assertEqual(
                resolved["previous_sector_daily"].name,
                "2026-12-09_live_142500000000.csv",
            )
            self.assertEqual(
                resolved["previous_sector_daily_policy"],
                "nearest-time-of-day-on-latest-prior-date",
            )

    def test_reads_latest_membership_snapshot_and_exact_index_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            snapshot = base / "members" / "snapshots" / "2026-12-04_baseline"
            snapshot.mkdir(parents=True)
            (snapshot / "manifest.json").write_text(json.dumps({"snapshot_id": snapshot.name, "status": "PASS"}))
            with (snapshot / "sector_master.csv").open("w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=[
                    "sector_type", "sector_code", "sector_name",
                    "member_count_actual", "membership_status",
                ])
                writer.writeheader()
                writer.writerows([
                    {"sector_type": "industry", "sector_code": "new_a", "sector_name": "行业A",
                     "member_count_actual": 1, "membership_status": "COMPLETE_COUNT_DISCREPANCY"},
                    {"sector_type": "concept", "sector_code": "gn_a", "sector_name": "概念A",
                     "member_count_actual": 1, "membership_status": "COMPLETE"},
                ])
            with (snapshot / "members.csv").open("w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=["sector_type", "sector_code", "stock_code"])
                writer.writeheader()
                writer.writerows([
                    {"sector_type": "industry", "sector_code": "new_a", "stock_code": "600001"},
                    {"sector_type": "concept", "sector_code": "gn_a", "stock_code": "600001"},
                ])
            (base / "daily").mkdir()
            with (base / "daily" / "2026-12-07_1530.csv").open("w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=[
                    "sector_type", "sector_code", "sector_name", "change_pct", "volume", "amount",
                ])
                writer.writeheader()
                writer.writerows([
                    {"sector_type": "industry", "sector_code": "new_a", "sector_name": "行业A",
                     "change_pct": 2.5, "volume": 100, "amount": 10000},
                    {"sector_type": "concept", "sector_code": "gn_a", "sector_name": "概念A",
                     "change_pct": -1.0, "volume": 200, "amount": 20000},
                ])
            result = analyze_market_context("2026-12-07", "1530", base)
            self.assertEqual(result["status"], "PASS")
            self.assertEqual(result["summary"]["membership_sector_coverage"], 1.0)
            self.assertEqual(result["summary"]["membership_count_discrepancy_sector_count"], 1)
            self.assertEqual(result["summary"]["membership_snapshot_status"], "PASS")
            stock = {"code": "sh.600001"}
            attach_stock_context(stock, result)
            self.assertEqual(stock["market_context_industry_names"], "行业A")
            self.assertEqual(stock["market_context_concept_names"], "概念A")


if __name__ == "__main__":
    unittest.main()
