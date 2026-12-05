import unittest

from ashare.features.market_breadth import (
    arithmetic_mean,
    breadth_pct,
    legacy_amount_change_pct,
    legacy_five_session_trend,
    market_return_summary,
    mean_volume_ratio,
    upper_median,
)


class MarketBreadthFeatureTests(unittest.TestCase):
    def test_breadth_uses_strictly_positive_returns(self):
        self.assertAlmostEqual(breadth_pct([1.0, 0.0, -1.0, 2.0]), 50.0)
        self.assertEqual(breadth_pct([]), 0.0)

    def test_even_sample_uses_legacy_upper_median(self):
        self.assertEqual(upper_median([-2.0, 1.0, 3.0, 9.0]), 3.0)
        self.assertEqual(upper_median([]), 0.0)

    def test_arithmetic_mean(self):
        self.assertAlmostEqual(arithmetic_mean([1.0, 2.0, 6.0]), 3.0)
        self.assertEqual(arithmetic_mean([]), 0.0)

    def test_volume_ratio_mean_empty_defaults_to_one(self):
        self.assertAlmostEqual(mean_volume_ratio([1.0, 1.5, 2.0]), 1.5)
        self.assertEqual(mean_volume_ratio([]), 1.0)

    def test_legacy_amount_change_keeps_separate_cohort_inputs(self):
        # Current side includes an extra stock; do not silently match cohorts.
        self.assertAlmostEqual(
            legacy_amount_change_pct([100.0, 50.0], [100.0]),
            50.0,
        )
        self.assertEqual(legacy_amount_change_pct([10.0], []), 0.0)

    def test_five_session_trend_skips_empty_days(self):
        sessions = [
            [1.0, 3.0],       # upper median 3
            [],               # skipped
            [-2.0, 2.0],      # upper median 2
            [0.0],            # median 0
            [4.0, 8.0, 9.0],  # median 8
        ]
        self.assertAlmostEqual(legacy_five_session_trend(sessions), (3 + 2 + 0 + 8) / 4)

    def test_five_session_trend_requires_five_sessions(self):
        self.assertEqual(legacy_five_session_trend([[1], [2], [3], [4]]), 0.0)

    def test_market_summary_and_invalid_values(self):
        result = market_return_summary([-1.0, 0.0, 2.0, 4.0])
        self.assertEqual(result["breadth_pct"], 50.0)
        self.assertEqual(result["median_return_pct"], 2.0)
        self.assertEqual(result["valid_stock_count"], 4)
        with self.assertRaises(ValueError):
            breadth_pct([float("nan")])


if __name__ == "__main__":
    unittest.main()
