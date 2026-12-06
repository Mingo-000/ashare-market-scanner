import tempfile
import unittest
from pathlib import Path

import pandas as pd

from ashare.analysis.market_context import analyze_market_context, attach_stock_context


class MarketContextAnalysisTests(unittest.TestCase):
    def test_reads_ths_snapshot_and_maps_stock_to_industry_and_concept(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "daily").mkdir()
            (base / "members").mkdir()
            pd.DataFrame([
                {"sector_type": "industry", "sector_code": "881001", "sector_name": "行业A"},
                {"sector_type": "concept", "sector_code": "301001", "sector_name": "概念A"},
            ]).to_csv(base / "sector_master_snapshot_2026-12-05_1530.csv", index=False, encoding="utf-8-sig")
            pd.DataFrame([
                {"trade_date": "2026-12-05", "source": "ths", "sector_type": "industry",
                 "sector_code": "881001", "change_pct": 2.5, "volume": 100},
                {"trade_date": "2026-12-05", "source": "ths", "sector_type": "concept",
                 "sector_code": "301001", "change_pct": -1.0, "volume": 200},
            ]).to_csv(base / "daily" / "2026-12-05_1530.csv", index=False, encoding="utf-8-sig")
            pd.DataFrame([
                {"sector_type": "industry", "sector_code": "881001", "stock_code": "600001"},
                {"sector_type": "concept", "sector_code": "301001", "stock_code": "600001"},
            ]).to_csv(base / "members" / "current_2026-12-05_1530.csv", index=False, encoding="utf-8-sig")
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
