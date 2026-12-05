import unittest

from ashare.strategies.adapters import score_afternoon_record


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

    def test_a_and_b_flags_are_independent_of_other_record_fields(self):
        a_only = score_afternoon_record(dict(self.record, pattern_B_pass=False))
        b_only = score_afternoon_record(dict(self.record, pattern_A_pass=False))
        self.assertEqual(a_only["score_shape"], 26.0)
        self.assertEqual(b_only["score_shape"], 24.0)


if __name__ == "__main__":
    unittest.main()
