import tempfile
import unittest
from pathlib import Path

import pandas as pd

from ashare.analysis.market_context import analyze_market_context, attach_stock_context


class MarketContextAnalysisTests(unittest.TestCase):
    def _write(self, root, version):
        base = Path(root)
        (base / "daily").mkdir(parents=True, exist_ok=True)
        (base / "capital_flow").mkdir(parents=True, exist_ok=True)
        (base / "members").mkdir(parents=True, exist_ok=True)
        pd.DataFrame([
            {"sector_type": "industry", "sector_code": "BK01", "sector_name": "电子"},
            {"sector_type": "concept", "sector_code": "BK02", "sector_name": "AI"},
        ]).to_csv(base / f"sector_master_snapshot_2026-12-05_{version}.csv", index=False, encoding="utf-8-sig")
        pd.DataFrame([
            {"trade_date": "2026-12-05", "sector_type": "industry", "sector_code": "BK01", "change_pct": "2.5", "volume": "100"},
            {"trade_date": "2026-12-05", "sector_type": "concept", "sector_code": "BK02", "change_pct": "-1.0", "volume": "200"},
        ]).to_csv(base / "daily" / f"2026-12-05_{version}.csv", index=False, encoding="utf-8-sig")
        pd.DataFrame([
            {"trade_date": "2026-12-04", "sector_type": "industry", "sector_code": "BK01", "volume": "50"},
            {"trade_date": "2026-12-04", "sector_type": "concept", "sector_code": "BK02", "volume": "100"},
        ]).to_csv(base / "daily" / "2026-12-04.csv", index=False, encoding="utf-8-sig")
        pd.DataFrame([
            {"trade_date": "2026-12-05", "sector_type": "industry", "sector_code": "BK01", "main_net_inflow": "100"},
            {"trade_date": "2026-12-05", "sector_type": "concept", "sector_code": "BK02", "main_net_inflow": "-20"},
        ]).to_csv(base / "capital_flow" / f"2026-12-05_{version}.csv", index=False, encoding="utf-8-sig")
        pd.DataFrame([
            {"snapshot_date": "2026-12-05", "sector_type": "industry", "sector_code": "BK01", "stock_code": "600001"},
            {"snapshot_date": "2026-12-05", "sector_type": "concept", "sector_code": "BK02", "stock_code": "600001"},
        ]).to_csv(base / "members" / f"current_2026-12-05_{version}.csv", index=False, encoding="utf-8-sig")

    def test_reads_exact_version_and_maps_stock_to_industry_and_concept(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._write(Path(tmp) / "market_context" / "eastmoney_sectors", "1440")
            result = analyze_market_context(
                "2026-12-05", "1440", Path(tmp) / "market_context" / "eastmoney_sectors"
            )
            self.assertEqual(result["status"], "PASS")
            self.assertEqual(result["summary"]["industry"]["average_change_pct"], 2.5)
            self.assertEqual(result["summary"]["concept"]["average_change_pct"], -1.0)
            self.assertEqual(result["summary"]["industry"]["average_volume_change_pct"], 100.0)
            stock = {"code": "sh.600001"}
            attach_stock_context(stock, result)
            self.assertEqual(stock["market_context_snapshot_version"], "1440")
            self.assertEqual(stock["market_context_industry_names"], "电子")
            self.assertEqual(stock["market_context_concept_names"], "AI")
            self.assertEqual(stock["market_context_industry_main_net_inflow"], 100.0)
            self.assertEqual(stock["market_context_industry_avg_volume_change_pct"], 100.0)

    def test_missing_snapshot_is_explicit_and_does_not_fallback_to_another_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._write(Path(tmp) / "market_context" / "eastmoney_sectors", "1530")
            result = analyze_market_context(
                "2026-12-05", "0926", Path(tmp) / "market_context" / "eastmoney_sectors"
            )
            self.assertEqual(result["status"], "MISSING")
            self.assertEqual(len(result["missing_files"]), 4)
            stock = {"code": "600001"}
            attach_stock_context(stock, result)
            self.assertEqual(stock["market_context_status"], "MISSING")
            self.assertIsNone(stock["market_context_industry_avg_change_pct"])


if __name__ == "__main__":
    unittest.main()
