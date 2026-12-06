import unittest

from ashare.research.replay.daily_v2 import classify_day


class ReplayDailyABIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.history = [
            {"date": f"2026-12-{day:02d}", "close": close, "volume": volume, "high": high, "low": low}
            for day, (close, volume, high, low) in enumerate(zip(
                [10.0, 9.9, 9.8, 9.7, 9.6],
                [1000.0, 1000.0, 1000.0, 700.0, 700.0],
                [10.1, 10.0, 9.9, 9.8, 9.7],
                [9.9, 9.8, 9.7, 9.6, 9.5],
            ), start=1)
        ]
        self.signal = {
            "open": 9.7, "high": 10.0, "low": 9.5,
            "date": "2026-12-06", "close": 9.9, "volume": 840.0,
        }

    def test_classify_day_preserves_both_a_and_b_tags_and_result_fields(self):
        result = classify_day(self.signal, self.history, "main_sh")
        self.assertIsNotNone(result)
        self.assertTrue(result["A"])
        self.assertTrue(result["B"])
        self.assertAlmostEqual(result["prior5_range_pct"], 0.6 / 9.8 * 100)
        self.assertEqual(result["volume_ratio_today_vs_prev"], 1.2)
        self.assertAlmostEqual(result["yesterday_vs_prev3_avg_volume"], 700.0 / 900.0)
        self.assertAlmostEqual(result["ma5"], 9.78)
        self.assertAlmostEqual(result["ma5_deviation_pct"], (9.9 / 9.78 - 1.0) * 100.0)
        self.assertAlmostEqual(result["close_position"], 0.8)
        self.assertAlmostEqual(result["upper_shadow_ratio"], 0.2)
        self.assertAlmostEqual(result["lower_shadow_ratio"], 0.4)
        self.assertEqual(result["limit_up"], False)
        self.assertEqual(
            set(result),
            {
                "ma5", "ma5_deviation_pct", "volume_ratio_today_vs_prev",
                "yesterday_vs_prev3_avg_volume", "close_position",
                "upper_shadow_ratio", "lower_shadow_ratio", "prior5_range_pct",
                "A", "B", "score", "prev_close", "limit_up",
            },
        )

    def test_classify_day_keeps_base_filters_outside_shared_ab_rule(self):
        signal = dict(self.signal, volume=700.0)
        self.assertIsNone(classify_day(signal, self.history, "main_sh"))


if __name__ == "__main__":
    unittest.main()
