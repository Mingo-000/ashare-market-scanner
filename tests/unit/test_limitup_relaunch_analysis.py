import unittest

from ashare.research.strategy_lab.limitup_relaunch import build_model_readiness_matrix

from scripts.research.analyze_limitup_events import (
    bucket_ma10_distance,
    bucket_volume_ratio,
    build_signal_outcomes,
    summarize_group,
    build_market_breadth,
    attach_event_market_context,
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


    def test_market_breadth_is_derived_from_point_in_time_daily_rows(self):
        daily = {}
        for code_index in range(10):
            rows = []
            for day_index in range(5):
                rows.append({
                    "date": f"2026-01-0{day_index + 1}",
                    "previous_close": 10.0,
                    "valid_session_index": 6,
                    "return_pct": 1.0 if code_index < 8 else -1.0,
                    "is_limit_up": code_index == 0 and day_index == 4,
                    "is_limit_down": code_index == 9 and day_index == 4,
                })
            daily[("main_sh", f"sh.{600000 + code_index}")] = rows
        breadth = build_market_breadth(daily)
        self.assertEqual(len(breadth), 5)
        self.assertEqual(breadth[-1]["eligible_stock_count"], 10)
        self.assertEqual(breadth[-1]["advancer_ratio"], 0.8)
        self.assertEqual(breadth[-1]["market_regime"], "BREADTH_STRONG_UP")
        self.assertEqual(breadth[-1]["limit_up_count"], 1)
        self.assertEqual(breadth[-1]["limit_down_count"], 1)

    def test_event_market_context_joins_t0_and_t2_regimes(self):
        breadth = [
            {"date": "d1", "market_regime": "BREADTH_STRONG_UP", "advancer_ratio": 0.7,
             "advancer_ratio_5d_mean": 0.65, "limit_up_count": 50, "limit_down_count": 2,
             "limit_up_activity_bucket": "HIGH"},
            {"date": "d2", "market_regime": "BREADTH_WEAK_DOWN", "advancer_ratio": 0.3,
             "advancer_ratio_5d_mean": 0.35, "limit_up_count": 5, "limit_down_count": 40,
             "limit_up_activity_bucket": "LOW"},
        ]
        events = [{"event_id": "e1", "board": "main_sh", "code": "sh.600000",
                   "t0_date": "d1", "t2_date": "d2"}]
        result = attach_event_market_context(events, breadth)[0]
        self.assertEqual(result["t0_market_regime"], "BREADTH_STRONG_UP")
        self.assertEqual(result["t2_market_regime"], "BREADTH_WEAK_DOWN")
        self.assertEqual(result["t2_limit_up_count"], 5)


    def test_six_model_matrix_is_complete_and_blocked_by_missing_intraday_data(self):
        coverage = {
            "available_target_times": ["14:10", "14:20", "14:40"],
            "intraday_session_count": 7,
            "historical_5m_continuity_verified": False,
            "point_in_time_security_status_verified": False,
            "corporate_actions_verified": False,
        }
        matrix = build_model_readiness_matrix(coverage)
        self.assertEqual({row["model_id"] for row in matrix}, {"A1", "A2", "B1", "B2", "C1", "C2"})
        self.assertTrue(all(row["status"] == "BLOCKED_DATA" for row in matrix))
        tail = next(row for row in matrix if row["model_id"] == "A1")
        next_day = next(row for row in matrix if row["model_id"] == "A2")
        self.assertEqual(tail["missing_entry_times"], ["14:30", "14:50"])
        self.assertEqual(next_day["missing_entry_times"], ["09:45", "09:50", "10:00"])
        self.assertTrue(all(not row["production_eligible"] for row in matrix))

    def test_model_matrix_becomes_pilot_ready_only_when_all_data_gates_pass(self):
        coverage = {
            "available_target_times": ["14:30", "14:40", "14:50", "09:45", "09:50", "10:00"],
            "intraday_session_count": 60,
            "historical_5m_continuity_verified": True,
            "point_in_time_security_status_verified": True,
            "corporate_actions_verified": True,
        }
        matrix = build_model_readiness_matrix(coverage)
        self.assertTrue(all(row["status"] == "READY_FOR_PILOT" for row in matrix))
        self.assertTrue(all(not row["robust_sample_gate_met"] for row in matrix))


if __name__ == "__main__":
    unittest.main()
