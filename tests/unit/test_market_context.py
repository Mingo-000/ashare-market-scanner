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


if __name__ == "__main__":
    unittest.main()
