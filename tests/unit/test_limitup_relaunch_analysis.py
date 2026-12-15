import unittest

from scripts.research.analyze_limitup_events import (
    bucket_ma10_distance,
    bucket_volume_ratio,
    build_signal_outcomes,
    summarize_group,
    summarize_signal_outcomes,
    wilson_interval,
)


class LimitupRelaunchAnalysisTests(unittest.TestCase):
    def test_ma10_and_volume_buckets_have_stable_boundaries(self):
        self.assertEqual(bucket_ma10_distance(-0.1), "AT_OR_BELOW_MA10")
        self.assertEqual(bucket_ma10_distance(0.5), "ABOVE_0_TO_1")
        self.assertEqual(bucket_ma10_distance(2.0), "ABOVE_1_TO_3")
        self.assertEqual(bucket_ma10_distance(4.0), "ABOVE_3_TO_5")
        self.assertEqual(bucket_ma10_distance(5.1), "ABOVE_5")
        self.assertEqual(bucket_volume_ratio(0.49), "LT_0_5")
        self.assertEqual(bucket_volume_ratio(0.5), "0_5_TO_0_8")
        self.assertEqual(bucket_volume_ratio(0.8), "0_8_TO_1_0")
        self.assertEqual(bucket_volume_ratio(1.0), "GE_1_0")

    def test_wilson_interval_and_group_maturity_counts(self):
        low, high = wilson_interval(5, 10)
        self.assertLess(low, 0.5)
        self.assertGreater(high, 0.5)
        rows = [
            {"again_limit_up_3d": True, "again_limit_up_5d": False, "t2_close_return_5d_pct": 2.0},
            {"again_limit_up_3d": False, "again_limit_up_5d": None, "t2_close_return_5d_pct": -1.0},
        ]
        summary = summarize_group(rows)
        self.assertEqual(summary["again_limit_up_3d"]["matured_n"], 2)
        self.assertEqual(summary["again_limit_up_5d"]["matured_n"], 1)
        self.assertEqual(summary["t2_close_return_5d_pct"]["matured_n"], 2)

    def test_signal_outcomes_mark_locked_limit_up_as_unfillable(self):
        rows = [
            {"date": "d1", "close": 10.0, "high": 10.1, "low": 9.9, "volume": 100, "is_limit_up": False, "one_price_limit_up": False},
            {"date": "d2", "close": 10.0, "high": 10.1, "low": 9.9, "volume": 100, "is_limit_up": False, "one_price_limit_up": False},
            {"date": "d3", "close": 10.0, "high": 10.1, "low": 9.9, "volume": 100, "is_limit_up": False, "one_price_limit_up": False},
            {"date": "d4", "close": 10.0, "high": 10.1, "low": 9.9, "volume": 100, "is_limit_up": False, "one_price_limit_up": False},
            {"date": "d5", "close": 10.0, "high": 10.1, "low": 9.9, "volume": 100, "is_limit_up": False, "one_price_limit_up": False},
            {"date": "d6", "close": 11.0, "high": 11.0, "low": 11.0, "volume": 100, "is_limit_up": True, "one_price_limit_up": True},
            {"date": "d7", "close": 10.8, "high": 11.0, "low": 10.7, "volume": 100, "is_limit_up": False, "one_price_limit_up": False},
            {"date": "d8", "close": 10.9, "high": 11.0, "low": 10.8, "volume": 100, "is_limit_up": False, "one_price_limit_up": False},
        ]
        events = [{
            "event_id": "event-1", "board": "main_sh", "code": "sh.600001",
            "first_repair_date": "d6", "t3_date": "d6", "t4_date": "d7", "t5_date": "d8",
            "first_ma5_reclaim_date": None, "first_range_breakout_date": None,
            "first_low_volume_strength_date": None, "first_limit_up_t3_t5_date": "d6",
        }]
        outcomes = build_signal_outcomes(events, {("main_sh", "sh.600001"): rows})
        repair = next(row for row in outcomes if row["signal_type"] == "price_repair")
        self.assertEqual(repair["signal_status"], "ONE_PRICE_LIMIT_UP_UNFILLABLE")
        summary = summarize_signal_outcomes(outcomes)
        repair_summary = next(row for row in summary if row["signal_type"] == "price_repair")
        self.assertEqual(repair_summary["one_price_limit_up_unfillable_count"], 1)
        self.assertEqual(repair_summary["daily_close_proxy_count"], 0)


if __name__ == "__main__":
    unittest.main()
