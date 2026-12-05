import unittest

from ashare.strategies.adapters import evaluate_ab_daily_rows, score_afternoon_record


class AfternoonScoringAdapterTests(unittest.TestCase):
    def setUp(self):
        self.record = {
            "pattern_A_pass": True,
            "pattern_B_pass": True,
            "today_vs_previous_day_volume_multiple": 2.0,
            "ma5_deviation_pct": 2.0,
            "upper_shadow_ratio": 0.0,
            "close_position": 0.8,
            "session_close": 11.0,
            "session_open": 10.0,
            "session_low": 9.0,
            "lower_shadow_ratio": 0.25,
        }

    def test_maps_legacy_record_fields_and_returns_legacy_score_keys(self):
        result = score_afternoon_record(self.record)
        self.assertEqual(set(result), {
            "score_shape", "score_volume", "score_ma5",
            "score_candle", "score_price", "score_total",
        })
        self.assertEqual(result["score_total"], 96.75)

    def test_missing_required_legacy_field_keeps_all_scores_null(self):
        record = dict(self.record, upper_shadow_ratio=None)
        result = score_afternoon_record(record)
        self.assertTrue(all(value is None for value in result.values()))

    def test_legacy_optional_candle_fields_default_to_zero(self):
        record = dict(self.record)
        record.pop("session_close")
        record.pop("session_open")
        record.pop("session_low")
        record.pop("lower_shadow_ratio")
        result = score_afternoon_record(record)
        self.assertEqual(result["score_candle"], 7.5)


    def test_daily_row_adapter_preserves_five_session_a_and_b_results(self):
        prior_rows = [
            {"close": close, "volume": volume, "high": high, "low": low}
            for close, volume, high, low in zip(
                [10.0, 9.8, 9.7, 9.6, 9.5],
                [100.0, 100.0, 100.0, 80.0, 80.0],
                [10.2, 10.0, 9.9, 9.8, 9.7],
                [9.8, 9.6, 9.5, 9.4, 9.3],
            )
        ]
        result = evaluate_ab_daily_rows(
            prior_rows,
            signal_close=9.8,
            close_position=0.8,
            a_close_position_min=0.6,
            b_close_position_min=0.7,
            b_range_max_pct=12.0,
        )
        self.assertTrue(result["pattern_a"])
        self.assertTrue(result["pattern_b"])
        self.assertAlmostEqual(result["prior5_range_pct"], 0.9 / 9.72 * 100)

    def test_daily_row_adapter_requires_exactly_five_rows(self):
        with self.assertRaises(ValueError):
            evaluate_ab_daily_rows(
                [{"close": 10, "volume": 10, "high": 11, "low": 9}],
                signal_close=10,
                close_position=0.8,
                a_close_position_min=0.6,
                b_close_position_min=0.7,
                b_range_max_pct=12.0,
            )

    def test_daily_row_adapter_preserves_legacy_nonpositive_mean_close_fallback(self):
        prior_rows = [
            {"close": 0.0, "volume": volume, "high": 1.0, "low": -1.0}
            for volume in (100.0, 100.0, 100.0, 80.0, 80.0)
        ]
        result = evaluate_ab_daily_rows(
            prior_rows,
            signal_close=1.0,
            close_position=0.8,
            a_close_position_min=0.6,
            b_close_position_min=0.7,
            b_range_max_pct=12.0,
        )
        self.assertFalse(result["pattern_a"])
        self.assertFalse(result["pattern_b"])
        self.assertEqual(result["prior5_range_pct"], 20000.0)
        self.assertTrue(result["volume_contraction"])

    def test_daily_row_adapter_preserves_chronological_order(self):
        prior_rows = [
            {"close": close, "volume": volume, "high": high, "low": low}
            for close, volume, high, low in zip(
                [9.5, 9.6, 9.7, 9.8, 10.0],
                [80.0, 80.0, 100.0, 100.0, 100.0],
                [9.7, 9.8, 9.9, 10.0, 10.2],
                [9.3, 9.4, 9.5, 9.6, 9.8],
            )
        ]
        result = evaluate_ab_daily_rows(
            prior_rows,
            signal_close=10.1,
            close_position=0.8,
            a_close_position_min=0.6,
            b_close_position_min=0.7,
            b_range_max_pct=12.0,
        )
        self.assertFalse(result["pattern_a"])
        self.assertFalse(result["volume_contraction"])

    def test_a_and_b_flags_are_independent_of_other_record_fields(self):
        a_only = score_afternoon_record(dict(self.record, pattern_B_pass=False))
        b_only = score_afternoon_record(dict(self.record, pattern_A_pass=False))
        self.assertEqual(a_only["score_shape"], 26.0)
        self.assertEqual(b_only["score_shape"], 24.0)


if __name__ == "__main__":
    unittest.main()
