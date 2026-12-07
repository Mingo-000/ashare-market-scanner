import unittest

import pandas as pd

from ashare.analysis.daily_close import analyze_daily_close
from ashare.strategies.daily_close import evaluate_daily_close
from ashare.config import load_strategy_params

PARAMS = load_strategy_params()

def evaluate(board, stock, hist, trade_date):
    features, status = analyze_daily_close(board, stock, hist, trade_date, {"main_sh":"沪市主板","main_sz":"深市主板","chinext":"创业板","star":"科创板"})
    return evaluate_daily_close(features, PARAMS) if features is not None else (None, status)


class DailyCloseEvaluateTests(unittest.TestCase):
    def make_history(self, today_volume=840.0, today_close=10.12):
        dates = pd.date_range("2026-11-25", periods=7, freq="B")
        prior = pd.DataFrame({
            "date": dates[:6],
            "open": [10.2, 10.0, 9.8, 9.6, 9.4, 9.2],
            "high": [10.4, 10.2, 10.0, 9.8, 9.6, 9.4],
            "low": [10.0, 9.8, 9.6, 9.4, 9.2, 9.0],
            "close": [10.2, 10.0, 9.8, 9.6, 9.4, 9.2],
            "volume": [1000, 1000, 1000, 1000, 700, 700],
        })
        today = pd.DataFrame([{
            "date": pd.Timestamp("2026-12-03"),
            "open": 9.4,
            "high": 10.12,
            "low": 9.3,
            "close": today_close,
            "volume": today_volume,
        }])
        return pd.concat([prior, today], ignore_index=True)

    def test_a_candidate_and_limit_up_intersection_are_preserved(self):
        record, reason = evaluate(
            "main_sh", {"code": "sh.600001", "name": "测试股份"},
            self.make_history(), "2026-12-03",
        )
        self.assertEqual(reason, "candidate")
        self.assertTrue(record["pattern_A"])
        self.assertTrue(record["limit_up_close"])
        self.assertEqual(record["types"], ["A", "涨停"])
        self.assertAlmostEqual(record["volume_ratio"], 1.2)
        self.assertAlmostEqual(record["yesterday_volume_ratio"], 700.0 / 900.0)
        self.assertAlmostEqual(record["ma5"], 9.624)
        self.assertAlmostEqual(record["ma5_deviation_pct"], (10.12 / 9.624 - 1.0) * 100.0)
        self.assertAlmostEqual(record["close_position"], 1.0)
        self.assertAlmostEqual(record["upper_shadow_ratio"], 0.0)

    def test_limit_up_only_pool_remains_separate_from_ab_intersection(self):
        record, reason = evaluate(
            "main_sh", {"code": "sh.600001", "name": "测试股份"},
            self.make_history(today_volume=700.0), "2026-12-03",
        )
        self.assertEqual(reason, "limit_up_only")
        self.assertTrue(record["limit_up_close"])
        self.assertFalse(record["pattern_A"])
        self.assertFalse(record["pattern_B"])

    def test_legacy_volume_shrink_handles_zero_inside_prior_three_sessions(self):
        history = self.make_history()
        history.loc[2, "volume"] = 0.0
        prior = history[history.date < pd.Timestamp("2026-12-03")]
        expected = float(prior.iloc[-1].volume) / float(prior.volume.iloc[-4:-1].mean())
        record, reason = evaluate(
            "main_sh", {"code": "sh.600001", "name": "测试股份"},
            history, "2026-12-03",
        )
        self.assertIsNotNone(record)
        self.assertAlmostEqual(record["yesterday_volume_ratio"], expected)
        self.assertEqual(reason, "limit_up_only")

    def test_non_limit_up_stock_is_still_excluded_before_candidate_output(self):
        record, reason = evaluate(
            "main_sh", {"code": "sh.600001", "name": "测试股份"},
            self.make_history(today_close=9.936), "2026-12-03",
        )
        self.assertIsNone(record)
        self.assertEqual(reason, "not_close_limit_up")


if __name__ == "__main__":
    unittest.main()
