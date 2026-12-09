import unittest
from unittest.mock import patch
from ashare.strategies.daily_close import evaluate_daily_close

PARAMS = {
    "today_vs_prevday_min": 0.0, "today_vs_prevday_max": 10.0,
    "yesterday_volume_ratio_max": 10.0,
    "ma5_deviation_min": -20.0, "ma5_deviation_max": 20.0,
    "upper_shadow_ratio_max": 1.0,
    "close_position_a_min": 0.0, "close_position_b_min": 0.0,
    "b_range_max_pct": 100.0,
}

def make_features(board, close, trade_date="2026-12-08"):
    return {
        "name": "普通股票", "board": board, "trade_date": trade_date,
        "previous_close": 10.0, "close": close, "open": 9.9, "low": 9.8,
        "high": close, "board_name": board, "code": "000001",
        "volume": 1000.0, "volume_ratio": 1.2,
        "yesterday_volume_ratio": 0.8, "ma5": 10.0,
        "ma5_deviation_pct": 1.0, "upper_shadow_ratio": 0.0,
        "close_position": 1.0, "prior_five_daily_rows": [],
    }

class DailyCloseBoardStrategyTests(unittest.TestCase):
    def evaluate(self, board, close, trade_date="2026-12-08"):
        with patch("ashare.strategies.daily_close.evaluate_ab_daily_rows",
                   return_value={"pattern_a": True, "pattern_b": False}):
            return evaluate_daily_close(make_features(board, close, trade_date), PARAMS)

    def test_main_boards_use_ten_percent_limit(self):
        for board in ("main_sh", "main_sz"):
            result, reason = self.evaluate(board, 11.0)
            self.assertIsNotNone(result, (board, reason))
            self.assertEqual(result["limit_price"], 11.0)

    def test_star_uses_twenty_percent_limit(self):
        result, reason = self.evaluate("star", 12.0)
        self.assertIsNotNone(result, reason)
        self.assertEqual(result["limit_price"], 12.0)

    def test_chinext_uses_twenty_percent_after_reform(self):
        result, reason = self.evaluate("chinext", 12.0)
        self.assertIsNotNone(result, reason)
        self.assertEqual(result["limit_price"], 12.0)

    def test_chinext_uses_ten_percent_before_reform(self):
        result, reason = self.evaluate("chinext", 11.0, "2020-08-21")
        self.assertIsNotNone(result, reason)
        self.assertEqual(result["limit_price"], 11.0)

    def test_wrong_limit_ratio_is_not_a_candidate(self):
        result, reason = self.evaluate("chinext", 11.0)
        self.assertIsNone(result)
        self.assertEqual(reason, "not_close_limit_up")

if __name__ == "__main__":
    unittest.main()
