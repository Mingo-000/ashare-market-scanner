import unittest

from ashare.analysis.opening_0945 import analyze_opening_stock, analyze_opening_pool
from ashare.strategies.opening_0945 import evaluate_opening_0945


class Opening0945AnalysisTests(unittest.TestCase):
    def setUp(self):
        self.rows = [
            {"trade_date": "2026-12-09", "signal_date": "2026-12-08",
             "board": "main_sh", "code": "600001", "name": "测试股票",
             "opening_price": 10.0, "bar_end": "09:35", "open": 10.0,
             "high": 10.2, "low": 9.9, "close": 10.1, "volume": 100.0},
            {"trade_date": "2026-12-09", "signal_date": "2026-12-08",
             "board": "main_sh", "code": "600001", "name": "测试股票",
             "opening_price": 10.0, "bar_end": "09:40", "open": 10.1,
             "high": 10.3, "low": 10.0, "close": 10.2, "volume": 150.0},
            {"trade_date": "2026-12-09", "signal_date": "2026-12-08",
             "board": "main_sh", "code": "600001", "name": "测试股票",
             "opening_price": 10.0, "bar_end": "09:45", "open": 10.2,
             "high": 10.4, "low": 10.1, "close": 10.3, "volume": 200.0},
        ]

    def test_opening_features_use_exact_first_three_bars(self):
        features = analyze_opening_stock(self.rows, {"close": 9.8, "volume": 10000})
        self.assertAlmostEqual(features["opening_gap_pct"], (10.0 / 9.8 - 1) * 100)
        self.assertAlmostEqual(features["three_bar_return_pct"], 3.0)
        self.assertEqual(features["three_bar_volume"], 450.0)
        self.assertEqual(features["close_direction"], "UP")
        self.assertEqual(features["data_status"], "AVAILABLE")

    def test_missing_prior_daily_history_is_explicitly_partial(self):
        features = analyze_opening_stock(self.rows, None)
        self.assertEqual(features["prior_history_status"], "MISSING")
        self.assertEqual(features["data_status"], "PARTIAL")
        self.assertIsNone(features["opening_gap_pct"])

    def test_incomplete_three_bar_sequence_is_rejected(self):
        with self.assertRaises(ValueError):
            analyze_opening_stock(self.rows[:2], {"close": 9.8, "volume": 10000})

    def test_pool_analysis_returns_per_stock_features(self):
        analyzed, rejected = analyze_opening_pool(self.rows, {"600001": {"close": 9.8, "volume": 10000}})
        self.assertEqual(len(analyzed), 1)
        self.assertEqual(rejected, [])
        self.assertEqual(analyzed[0]["code"], "600001")

    def test_strategy_remains_pending_until_rules_are_confirmed(self):
        _, reason = evaluate_opening_0945({"data_status": "AVAILABLE"})
        self.assertEqual(reason, "NOT_EVALUATED_RULES_UNCONFIRMED")
        _, reason = evaluate_opening_0945({"data_status": "PARTIAL"})
        self.assertEqual(reason, "NOT_EVALUATED_INPUT_DATA_INCOMPLETE")


if __name__ == "__main__":
    unittest.main()
