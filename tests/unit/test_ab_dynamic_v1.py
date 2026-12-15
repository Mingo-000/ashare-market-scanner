import unittest

from ashare.research.optimization.ab_dynamic_v1 import (
    _baseline_config, _candidate_pool, _matches,
)


def event(a=None, b=None):
    return {
        "date":"2026-01-01","index":30,"board":"main_sh","code":"sh.600001",
        "name":"测试股份","close":11.0,"previous_close":10.0,"volume_ratio":2.0,
        "candle":{"bull":True,"body_pct":2.0,"range_pct":3.0,"close_pos":0.9,"upper":0.1},
        "a":a,
        "b_states":b or {},
        "forward":{"1":1.0,"3":2.0,"5":3.0,"10":4.0},
    }


class DynamicABOptimizerTests(unittest.TestCase):
    def test_a_baseline_encodes_limit_up_pullback_and_stabilization(self):
        a={
            "days":5,"drawdown_pct":10.0,"volume_decay":0.5,
            "stop_volume_ratio":0.3,"anchor_age":6,
            "stop_candle":{"range_pct":2.0,"close_pos":0.5},
        }
        self.assertTrue(_matches(event(a=a),_baseline_config("A")))

    def test_b_baseline_encodes_decline_retest_and_second_start(self):
        b={
            "decline_pct":6.0,"retest_low_break_pct":1.0,
            "retest_volume_ratio":0.7,"stop_close_pos":0.5,
        }
        e=event(b={(5,2):b})
        self.assertTrue(_matches(e,_baseline_config("B")))

    def test_ab_requires_both_independent_state_machines(self):
        a={
            "days":5,"drawdown_pct":10.0,"volume_decay":0.5,
            "stop_volume_ratio":0.3,"anchor_age":6,
            "stop_candle":{"range_pct":2.0,"close_pos":0.5},
        }
        b={
            "decline_pct":6.0,"retest_low_break_pct":1.0,
            "retest_volume_ratio":0.7,"stop_close_pos":0.5,
        }
        cfg=_baseline_config("AB")
        self.assertTrue(_matches(event(a=a,b={(5,2):b}),cfg))
        self.assertFalse(_matches(event(a=a,b={}),cfg))

    def test_candidate_generation_is_reproducible_and_model_specific(self):
        first=_candidate_pool("A",100,123)
        second=_candidate_pool("A",100,123)
        self.assertEqual(first,second)
        self.assertEqual(len(first),100)
        self.assertTrue(all(x["model"]=="A" and not x["B"] for x in first))


if __name__ == "__main__":
    unittest.main()
