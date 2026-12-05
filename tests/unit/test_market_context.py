import tempfile
import unittest
from pathlib import Path

from ashare.collectors.market_context import (
    FLOW_METHODOLOGY,
    MarketContextCollector,
    clist_url,
    flow_url,
    history_url,
    normalize_member,
    normalize_sector_flow,
    normalize_sector_kline,
)


class MarketContextNormalizationTests(unittest.TestCase):
    def setUp(self):
        self.sector = {
            "sector_type": "industry",
            "sector_code": "BK0001",
            "sector_name": "示例行业",
        }
        self.collected_at = "2026-12-05T10:00:00+08:00"

    def test_url_builders_preserve_query_contracts(self):
        self.assertIn("m:90+t:2", clist_url("m:90+t:2", "f12,f14"))
        self.assertIn("secid=90.BK0001", history_url("90.BK0001", "2026-06-01", "2026-12-01"))
        self.assertIn("secid=90.BK0001", flow_url("90.BK0001", "2026-06-01", "2026-12-01"))

    def test_normalize_sector_kline(self):
        row = normalize_sector_kline(
            self.sector,
            "2026-11-30,10,11,12,9,100,200,3,4,1,2",
            "2026-06-01", "2026-12-01", self.collected_at,
        )
        self.assertEqual(row["trade_date"], "2026-11-30")
        self.assertEqual(row["close"], "11")
        self.assertEqual(row["source"], "eastmoney")

    def test_kline_rejects_short_or_out_of_range_rows(self):
        self.assertIsNone(normalize_sector_kline(
            self.sector, "2026-12-04,10,11", "2026-06-01", "2026-12-01", self.collected_at
        ))
        self.assertIsNone(normalize_sector_kline(
            self.sector, "2026-12-04,10,11,12,9,100,200,3,4,1,2",
            "2026-06-01", "2026-12-01", self.collected_at
        ))

    def test_kline_rejects_non_finite_negative_or_inconsistent_values(self):
        for line in (
            "2026-11-30,10,11,9,12,100,200,3,4,1,2",
            "2026-11-30,10,11,12,9,nan,200,3,4,1,2",
            "2026-11-30,10,11,12,9,-1,200,3,4,1,2",
            "2026-11-30,10,11,12,9,100,200,3,4,1,inf",
        ):
            self.assertIsNone(normalize_sector_kline(
                self.sector, line, "2026-06-01", "2026-12-01", self.collected_at
            ))

    def test_flow_rejects_non_numeric_or_non_finite_values(self):
        for line in (
            "2026-12-04,1,2,3,4,NaN,6",
            "2026-12-04,1,2,3,4,5,inf",
            "2026-12-04,1,2,3,4",
        ):
            self.assertIsNone(normalize_sector_flow(
                self.sector, line, "2026-06-01", "2026-12-31", self.collected_at
            ))

    def test_flow_is_explicitly_vendor_calculated(self):
        row = normalize_sector_flow(
            self.sector, "2026-12-04,1,2,3,4,5,6",
            "2026-06-01", "2026-12-31", self.collected_at,
        )
        self.assertEqual(row["source"], "eastmoney_vendor_calculated")
        self.assertEqual(row["flow_methodology"], FLOW_METHODOLOGY)

    def test_current_membership_is_never_historical(self):
        row = normalize_member(self.sector, {"f12": "600000", "f13": "1", "f14": "示例股"},
                               "2026-12-05", self.collected_at)
        self.assertIs(row["historical_membership"], False)
        self.assertEqual(row["source"], "eastmoney_current_snapshot")

    def test_current_member_rejects_invalid_blank_code_rows(self):
        row = normalize_member(self.sector, {"f13": "1", "f14": "名称缺失代码"},
                               "2026-12-05", self.collected_at)
        self.assertIsNone(row)

    def test_collector_injection_and_no_import_side_effects(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            collector = MarketContextCollector(
                fetch_json=lambda _url: {"data": {"total": 0, "diff": []}},
                sleep=lambda _seconds: None,
                data_dir=root / "data",
                report_dir=root / "reports",
            )
            self.assertFalse((root / "data").exists())
            self.assertEqual(collector.data_dir, root / "data")


if __name__ == "__main__":
    unittest.main()
