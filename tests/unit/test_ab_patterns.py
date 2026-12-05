import unittest
from ashare.strategies.patterns import evaluate_ab_patterns


class ABPatternTests(unittest.TestCase):
    def setUp(self):
        self.inputs = {
            "prior_closes": [10.0, 9.8, 9.7, 9.6, 9.5],
            "prior_volumes": [100.0, 100.0, 100.0, 80.0, 80.0],
            "prior_highs": [10.2, 10.0, 9.9, 9.8, 9.7],
            "prior_lows": [9.8, 9.6, 9.5, 9.4, 9.3],
            "signal_close": 9.8, "close_position": 0.8,
            "a_close_position_min": 0.6, "b_close_position_min": 0.7,
            "b_range_max_pct": 12.0,
        }

    def test_both_patterns_match_five_session_fixture(self):
        result = evaluate_ab_patterns(**self.inputs)
        self.assertTrue(result["pattern_a"])
        self.assertTrue(result["pattern_b"])
        self.assertTrue(result["volume_contraction"])
        self.assertAlmostEqual(result["prior_mean_close"], 9.72)
        self.assertAlmostEqual(result["prior5_range_pct"], 0.9 / 9.72 * 100)

    def test_a_uses_first_and_last_close_not_consecutive_declines(self):
        sample = dict(self.inputs)
        sample["prior_closes"] = [10.0, 9.5, 10.2, 9.4, 9.9]
        sample["close_position"] = 0.6
        self.assertTrue(evaluate_ab_patterns(**sample)["pattern_a"])

    def test_a_close_position_threshold_is_inclusive(self):
        sample = dict(self.inputs)
        sample["close_position"] = 0.5999
        self.assertFalse(evaluate_ab_patterns(**sample)["pattern_a"])

    def test_b_requires_signal_close_at_or_above_prior_mean(self):
        sample = dict(self.inputs)
        sample["signal_close"] = 9.719
        self.assertFalse(evaluate_ab_patterns(**sample)["pattern_b"])

    def test_b_range_threshold_is_inclusive(self):
        sample = dict(self.inputs)
        sample["b_range_max_pct"] = (
            (max(sample["prior_highs"]) - min(sample["prior_lows"]))
            / (sum(sample["prior_closes"]) / 5) * 100
        )
        self.assertTrue(evaluate_ab_patterns(**sample)["pattern_b"])

    def test_patterns_do_not_apply_task_base_filters(self):
        self.assertTrue(evaluate_ab_patterns(**self.inputs)["pattern_a"])

    def test_exactly_five_prior_sessions_are_required(self):
        sample = dict(self.inputs)
        sample["prior_closes"] = [9.8, 9.7, 9.6, 9.5]
        with self.assertRaises(ValueError):
            evaluate_ab_patterns(**sample)

    def test_non_finite_inputs_are_rejected(self):
        sample = dict(self.inputs)
        sample["prior_volumes"] = [100, 100, 100, float("nan"), 80]
        with self.assertRaises(ValueError):
            evaluate_ab_patterns(**sample)


    def test_b_range_uses_shared_prior_range_feature(self):
        result = evaluate_ab_patterns(**self.inputs)
        expected = (max(self.inputs["prior_highs"]) - min(self.inputs["prior_lows"])) / (sum(self.inputs["prior_closes"]) / 5) * 100
        self.assertAlmostEqual(result["prior5_range_pct"], expected)

    def test_invalid_prior_range_is_rejected(self):
        sample = dict(self.inputs)
        sample["prior_closes"] = [-10, -10, -10, -10, -10]
        with self.assertRaises(ValueError):
            evaluate_ab_patterns(**sample)


if __name__ == "__main__":
    unittest.main()
