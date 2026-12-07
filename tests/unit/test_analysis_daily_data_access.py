import tempfile
import unittest
from pathlib import Path

import pandas as pd

from ashare.analysis.data_access.daily_bars import (
    load_board_daily_bars, load_board_universe, load_daily_history_by_code,
)


class DailyBarsAccessTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        daily = self.root / "boards" / "main_sh" / "daily"
        daily.mkdir(parents=True)
        pd.DataFrame([
            {"date": "2026-01-02", "code": "sh.600001", "open": 10, "high": 11,
             "low": 9, "close": 10.5, "volume": 100},
            {"date": "2026-01-03", "code": "sh.600001", "open": 10.5, "high": 12,
             "low": 10, "close": 11.5, "volume": 120},
        ]).to_csv(daily / "2026-01-03.csv", index=False)
        pd.DataFrame([
            {"date": "2026-01-03", "code": "sh.600001", "open": 10.5, "high": 12,
             "low": 10, "close": 11.6, "volume": 125},
        ]).to_csv(daily / "2026-01-03z-correction.csv", index=False)
        universe = self.root / "boards" / "main_sh" / "universe.csv"
        pd.DataFrame([
            {"board": "main_sh", "code": "sh.600001", "name": "测试"},
            {"board": "main_sz", "code": "sz.000001", "name": "其他板"},
        ]).to_csv(universe, index=False)

    def tearDown(self):
        self.temp.cleanup()

    def test_daily_bars_are_normalized_deduplicated_and_date_filtered(self):
        frame = load_board_daily_bars("main_sh", root=self.root, start_date="2026-01-03")
        self.assertEqual(len(frame), 1)
        self.assertAlmostEqual(float(frame.iloc[0]["close"]), 11.6)
        self.assertEqual(str(frame.iloc[0]["date"].date()), "2026-01-03")

    def test_history_is_grouped_by_code(self):
        grouped = load_daily_history_by_code("main_sh", root=self.root)
        self.assertEqual(list(grouped), ["sh.600001"])
        self.assertEqual(len(grouped["sh.600001"]), 2)

    def test_universe_reader_filters_requested_board(self):
        frame = load_board_universe("main_sh", root=self.root)
        self.assertEqual(frame["code"].tolist(), ["sh.600001"])

    def test_unknown_board_is_rejected(self):
        with self.assertRaises(ValueError):
            load_board_daily_bars("other", root=self.root)


if __name__ == "__main__":
    unittest.main()
