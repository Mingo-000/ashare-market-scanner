import math
import unittest

from ashare.features.daily_price import (
    candle_metrics,
    daily_return_pct,
    deviation_pct,
    moving_average,
    moving_average_with_signal,
    prior_range_pct,
)
from ashare.features.volume import (
    previous_volume_vs_prior3_average,
    volume_ratio,
)


class DailyPriceFeatureTests(unittest.TestCase):
    def test_candle_metrics_golden_fixture_p1(self):
        result = candle_metrics(open_price=10.0, high=12.0, low=9.0, close=11.4)
        self.assertAlmostEqual(result["range"], 3.0)
        self.assertAlmostEqual(result["close_position"], 0.8)
        self.assertAlmostEqual(result["upper_shadow_ratio"], 0.2)
        self.assertAlmostEqual(result["lower_shadow_ratio"], 1.0 / 3.0)
        self.assertAlmostEqual(result["body_ratio"], 1.4 / 3.0)

    def test_moving_average_and_signal_ma5_golden_fixture_p2(self):
        self.assertAlmostEqual(moving_average([8, 9, 10, 11, 12], 5), 10.0)
        self.assertAlmostEqual(moving_average_with_signal([8, 9, 10, 11], 12), 10.0)
        self.assertAlmostEqual(deviation_pct(12, 10), 20.0)

    def test_ma_requires_full_window(self):
        with self.assertRaises(ValueError):
            moving_average([1, 2, 3], 5)
        with self.assertRaises(ValueError):
            moving_average_with_signal([1, 2], 12, window=5)

    def test_invalid_candle_range_is_rejected(self):
        with self.assertRaises(ValueError):
            candle_metrics(10, 10, 10, 10)

    def test_non_finite_price_is_rejected(self):
        with self.assertRaises(ValueError):
            candle_metrics(10, math.inf, 9, 11)

    def test_prior_range_golden_fixture_r1(self):
        result = prior_range_pct(
            highs=[11, 12, 11.5, 12.5, 12],
            lows=[9, 9.5, 10, 10, 10.5],
            closes=[10, 10.5, 10.8, 11, 11.2],
        )
        self.assertAlmostEqual(result, 3.5 / 10.7 * 100.0)

    def test_daily_return(self):
        self.assertAlmostEqual(daily_return_pct(11, 10), 10.0)
        with self.assertRaises(ValueError):
            daily_return_pct(11, 0)


class VolumeFeatureTests(unittest.TestCase):
    def test_volume_ratio_golden_fixture_v1(self):
        self.assertAlmostEqual(volume_ratio(120, 100), 1.2)

    def test_previous_volume_shrink_golden_fixture_v2(self):
        self.assertAlmostEqual(
            previous_volume_vs_prior3_average([50, 60, 70, 80]),
            80.0 / 60.0,
        )

    def test_volume_ratio_rejects_zero_denominator(self):
        with self.assertRaises(ValueError):
            volume_ratio(100, 0)

    def test_shrink_requires_four_completed_sessions(self):
        with self.assertRaises(ValueError):
            previous_volume_vs_prior3_average([50, 60, 80])


if __name__ == "__main__":
    unittest.main()
