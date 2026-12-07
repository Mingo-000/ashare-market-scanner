import math
import unittest

from ashare.strategies.scoring import score_afternoon_1440, score_replay_daily
from ashare.research.optimization.scoring import score_optimizer_event


class AfternoonScoringTests(unittest.TestCase):
    def setUp(self):
        self.inputs = {
            "pattern_a": True,
            "pattern_b": True,
            "volume_multiple": 2.0,
            "ma5_deviation_pct": 2.0,
            "upper_shadow_ratio": 0.0,
            "close_position": 0.8,
            "session_close": 11.0,
            "session_open": 10.0,
            "session_low": 9.0,
            "lower_shadow_ratio": 0.25,
        }

    def test_golden_fixture_scores_all_components(self):
        result = score_afternoon_1440(**self.inputs)
        self.assertEqual(result, {
            "score_shape": 30.0,
            "score_volume": 25.0,
            "score_ma5": 20.0,
            "score_candle": 13.75,
            "score_price": 8.0,
            "score_total": 96.75,
        })

    def test_shape_component_preserves_a_b_weights(self):
        for a, b, expected in (
            (True, True, 30.0), (True, False, 26.0),
            (False, True, 24.0), (False, False, 0.0),
        ):
            sample = dict(self.inputs, pattern_a=a, pattern_b=b)
            self.assertEqual(score_afternoon_1440(**sample)["score_shape"], expected)

    def test_volume_ma5_and_upper_shadow_scores_clip_at_zero(self):
        sample = dict(
            self.inputs,
            volume_multiple=3.5,
            ma5_deviation_pct=6.0,
            upper_shadow_ratio=0.9,
        )
        result = score_afternoon_1440(**sample)
        self.assertEqual(result["score_volume"], 0.0)
        self.assertEqual(result["score_ma5"], 0.0)
        self.assertEqual(result["score_candle"], 8.75)

    def test_missing_required_inputs_return_null_score_components(self):
        sample = dict(self.inputs, volume_multiple=None)
        result = score_afternoon_1440(**sample)
        self.assertTrue(all(value is None for value in result.values()))

    def test_non_finite_inputs_are_rejected(self):
        sample = dict(self.inputs, close_position=math.inf)
        with self.assertRaises(ValueError):
            score_afternoon_1440(**sample)

    def test_new_score_matches_legacy_formula_across_fixtures(self):
        fixtures = [
            dict(self.inputs),
            dict(self.inputs, pattern_a=True, pattern_b=False,
                 volume_multiple=1.1, ma5_deviation_pct=0.0,
                 upper_shadow_ratio=0.45, close_position=0.6,
                 lower_shadow_ratio=0.5),
            dict(self.inputs, pattern_a=False, pattern_b=True,
                 volume_multiple=3.5, ma5_deviation_pct=6.0,
                 upper_shadow_ratio=0.9, close_position=1.2,
                 session_close=9.0, session_open=9.0, session_low=9.0,
                 lower_shadow_ratio=1.0),
        ]
        for sample in fixtures:
            shape = 30.0 if sample["pattern_a"] and sample["pattern_b"] else (
                26.0 if sample["pattern_a"] else (24.0 if sample["pattern_b"] else 0.0)
            )
            volume = 25.0 * max(0.0, 1.0 - abs(sample["volume_multiple"] - 2.0) / 1.5)
            ma5 = 20.0 * max(0.0, 1.0 - abs(sample["ma5_deviation_pct"] - 2.0) / 4.0)
            bullish = 5.0 if sample["session_close"] > sample["session_open"] else 0.0
            upper = 5.0 * max(0.0, 1.0 - sample["upper_shadow_ratio"] / 0.45)
            rebound = 2.5 if sample["session_close"] > sample["session_low"] else 0.0
            lower = 2.5 * max(0.0, 1.0 - sample["lower_shadow_ratio"] / 0.5)
            candle = bullish + upper + rebound + lower
            price = 10.0 * min(1.0, max(0.0, sample["close_position"]))
            expected = [round(x, 2) for x in (shape, volume, ma5, candle, price)]
            actual = score_afternoon_1440(**sample)
            self.assertEqual(
                [actual["score_shape"], actual["score_volume"], actual["score_ma5"],
                 actual["score_candle"], actual["score_price"]],
                expected,
            )
            self.assertEqual(actual["score_total"], round(sum(expected), 2))


class PathSpecificScoringTests(unittest.TestCase):
    def test_replay_score_matches_legacy_formula(self):
        actual = score_replay_daily(
            close_position=0.8, volume_ratio_today_vs_prev=1.2,
            ma5_deviation_pct=1.5, previous_volume_shrink=0.7,
            signal_open=9.7, signal_high=10.0, signal_low=9.5,
            signal_close=9.9, pattern_a=True, pattern_b=True,
        )
        expected = round(
            0.8 * 20
            + max(0, 15 - abs(1.2 - 1.8) * 5)
            + max(0, 15 - abs(1.5 - 2.5) * 3)
            + max(0, min(15, (0.85 - 0.7) * 20))
            + max(0, min(10, (9.9 - 9.7) / (10.0 - 9.5) * 10))
            + 5 + 5,
            3,
        )
        self.assertEqual(actual, expected)

    def test_optimizer_score_matches_legacy_profile_formula(self):
        event = {
            "close_position": 0.8, "volume_ratio": 1.2,
            "prev_volume_shrink": 0.7, "ma5_deviation_pct": 1.5,
            "upper_shadow": 0.2, "day_return_pct": 2.0,
            "board_breadth": 55.0, "board_median_return": 0.5,
            "board_trend5_pct": 0.2, "board_amount_change_pct": 3.0,
            "market_breadth": 52.0, "market_median_return": 0.3,
            "next_gap_pct": 2.0,
        }
        weights = {"close": .2, "volume": .15, "shrink": .15,
                   "dev": .15, "shadow": .1, "ret": .1,
                   "board": .1, "market": .05, "gap": 0}
        def pct(value):
            return max(0.0, min(1.0, value))
        factors = {
            "close": pct(event["close_position"]),
            "volume": pct(1-abs(event["volume_ratio"]-1.8)/3.0),
            "shrink": pct((1.15-event["prev_volume_shrink"])/.55),
            "dev": pct(1-abs(event["ma5_deviation_pct"]-2.5)/7),
            "shadow": pct(1-event["upper_shadow"]),
            "ret": pct((event["day_return_pct"]+1)/7),
            "board": pct(.45*event["board_breadth"]/100+.20*(event["board_median_return"]+3)/6+.20*(event["board_trend5_pct"]+3)/6+.15*(event["board_amount_change_pct"]+50)/100),
            "market": pct(.65*event["market_breadth"]/100+.35*(event["market_median_return"]+3)/6),
            "gap": pct(1-abs((event["next_gap_pct"] or 0)-3)/7),
        }
        expected = sum(weights[key]*factors[key] for key in weights)
        self.assertEqual(score_optimizer_event(event, weights), expected)


if __name__ == "__main__":
    unittest.main()
