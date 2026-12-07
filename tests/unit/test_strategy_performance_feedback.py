import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ashare.research.events.recommendations import (
    append_recommendation_snapshot,
    build_recommendation_snapshot,
    snapshot_from_strategy_result,
)
from ashare.research.events.outcomes import track_recommendation_outcomes
from ashare.research.evaluation.performance import (
    evaluate_fixed_horizons,
    summarize_signal_potential,
)
from ashare.research.experiments.tracks import compare_paired_tracks
from ashare.research.monitoring.cadence import review_schedule, candidate_observation_gate
from ashare.research.monitoring.feedback_cycle import (
    build_performance_feedback,
    save_feedback_proposal,
)
from ashare.research.replay.execution import assess_daily_fill, ExecutionModel
from ashare.research.replay.exit_policies import ExitPolicy, simulate_daily_exit


class StrategyPerformanceFeedbackTests(unittest.TestCase):
    def snapshot(self):
        return build_recommendation_snapshot(
            {"code": "600000", "board": "main_sh", "signal_date": "2026-12-01",
             "recommendation_type": "CLOSE", "decision_price": 10.0, "score": 88},
            strategy={"strategy_id": "daily_close", "version": "1.0"},
            parameters={"vol_min": 1.1, "vol_max": 3.5},
            score_profile={"weights": {"shape": 30}},
        )

    def test_snapshot_identity_integrity_and_write_once(self):
        first = self.snapshot()
        second = self.snapshot()
        self.assertEqual(first["event_id"], second["event_id"])
        with tempfile.TemporaryDirectory() as tmp:
            with patch("ashare.research.events.recommendations.research_root",
                       side_effect=lambda store: Path(tmp) / store):
                target = append_recommendation_snapshot(first)
                self.assertTrue(target.is_file())
                with self.assertRaises(FileExistsError):
                    append_recommendation_snapshot(first)
                tampered = dict(first)
                tampered["score"] = 1
                with self.assertRaises(ValueError):
                    append_recommendation_snapshot(tampered)

    def test_strategy_result_adapter_accepts_only_passed_candidates(self):
        result = {
            "result_contract": "strategy_result_v1", "strategy_id": "daily_close",
            "strategy_version": "1.0", "trade_date": "2026-12-01",
            "stock_code": "600000", "passed": True, "candidate": True,
            "payload": {"code": "600000", "pattern_A": True},
            "parameter_sha256": "deliberately-different-hash",
            "score": 90, "score_details": {"score_shape": 30},
        }
        snapshot = snapshot_from_strategy_result(
            result, board="main_sh", recommendation_type="CLOSE",
            parameters={"vol_min": 1.1},
        )
        self.assertEqual(snapshot["code"], "600000")
        self.assertEqual(snapshot["strategy"]["strategy_id"], "daily_close")
        self.assertEqual(snapshot["parameter_hash_consistency"], "MISMATCH")
        result["candidate"] = False
        with self.assertRaises(ValueError):
            snapshot_from_strategy_result(
                result, board="main_sh", recommendation_type="CLOSE",
                parameters={"vol_min": 1.1},
            )

    def test_snapshot_records_decision_and_occurrence_identity_quality(self):
        snapshot = self.snapshot()
        self.assertEqual(snapshot["decision_date"], "2026-12-01")
        self.assertEqual(snapshot["event_identity_quality"], "DATE_LEVEL_ONLY")
        self.assertEqual(snapshot["decision_price_status"], "AVAILABLE")
        self.assertEqual(snapshot["opportunity_grouping_policy"],
                         "STOCK_STRATEGY_EPISODE_GAP_V1_PENDING_PHASE_4")
        self.assertTrue(snapshot["lineage_missing_fields"])
        self.assertTrue(snapshot["context_missing_fields"])

    def test_non_positive_decision_price_is_blocked_not_stored_as_reference(self):
        snapshot = build_recommendation_snapshot(
            {"code": "600000", "board": "main_sh", "signal_date": "2026-12-01",
             "recommendation_type": "CLOSE", "decision_price": 0},
            strategy={"strategy_id": "daily_close", "version": "1.0"},
            parameters={},
        )
        self.assertIsNone(snapshot["decision_price"])
        self.assertEqual(snapshot["decision_price_status"], "MISSING")

    def test_legacy_snapshot_identity_integrity_remains_readable(self):
        snapshot = self.snapshot()
        legacy_identity_fields = (
            "code", "board", "signal_date", "signal_timestamp", "recommendation_type",
            "strategy_id", "strategy_version", "track", "parameter_sha256",
            "score_profile_sha256",
        )
        for key in ("decision_date", "event_occurrence_id"):
            snapshot.pop(key, None)
        legacy_identity = {key: snapshot.get(key) for key in legacy_identity_fields}
        canonical = lambda value: json.dumps(
            dict(value), sort_keys=True, ensure_ascii=False,
            separators=(",", ":"), default=str,
        ).encode("utf-8")
        snapshot["event_id"] = hashlib.sha256(canonical(legacy_identity)).hexdigest()
        snapshot.pop("snapshot_sha256", None)
        snapshot["snapshot_sha256"] = hashlib.sha256(canonical(snapshot)).hexdigest()
        with tempfile.TemporaryDirectory() as tmp:
            with patch("ashare.research.events.recommendations.research_root",
                       side_effect=lambda store: Path(tmp) / store):
                self.assertTrue(append_recommendation_snapshot(snapshot).is_file())

    def test_auction_adapter_preserves_source_signal_date_and_decision_date(self):
        result = {
            "result_contract": "strategy_result_v1", "strategy_id": "auction_next_day",
            "strategy_version": "0.1.0", "trade_date": "2026-12-02",
            "stock_code": "600000", "passed": True, "candidate": True,
            "payload": {"code": "600000", "signal_date": "2026-12-01",
                        "decision_price": 10.2, "recommendation_type": "NEXT_DAY"},
            "score": 88, "score_details": {},
        }
        snapshot = snapshot_from_strategy_result(
            result, board="main_sh", recommendation_type="NEXT_DAY",
            parameters={}, decision_timestamp="2026-12-02T09:26:00+08:00",
            event_occurrence_id="auction-run-42",
            lineage={"source_run_id": "42"},
        )
        self.assertEqual(snapshot["signal_date"], "2026-12-01")
        self.assertEqual(snapshot["decision_date"], "2026-12-02")
        self.assertEqual(snapshot["decision_timestamp"], "2026-12-02T09:26:00+08:00")
        self.assertEqual(snapshot["event_identity_quality"], "EXPLICIT_OCCURRENCE_ID")
        self.assertEqual(snapshot["decision_price_status"], "AVAILABLE")

    def test_event_identity_distinguishes_intraday_occurrences(self):
        base = {
            "code": "600000", "board": "main_sh", "signal_date": "2026-12-01",
            "recommendation_type": "INTRADAY",
        }
        kwargs = {"strategy": {"strategy_id": "intraday_1440", "version": "1.0"},
                  "parameters": {"x": 1}}
        first = build_recommendation_snapshot(
            {**base, "signal_timestamp": "2026-12-01T14:40:00+08:00"}, **kwargs)
        second = build_recommendation_snapshot(
            {**base, "signal_timestamp": "2026-12-01T14:45:00+08:00"}, **kwargs)
        self.assertNotEqual(first["event_id"], second["event_id"])
        self.assertEqual(first["opportunity_series_id"], second["opportunity_series_id"])

    def test_outcome_tracking_exact_sessions_maturity_and_missing_bars(self):
        dates = ["2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04"]
        event = {"event_id": "e1", "board": "main_sh", "code": "600000",
                 "signal_date": dates[0]}
        bars = {"main_sh": {"600000": {
            dates[0]: {"close": 10},
            dates[1]: {"open": 10, "high": 11, "low": 9.5, "close": 10.5},
            dates[2]: {"open": 10.5, "high": 12, "low": 10, "close": 11.5},
            dates[3]: {"open": 11.5, "high": 11.8, "low": 10.8, "close": 11},
        }}}
        result = track_recommendation_outcomes([event], bars, dates, horizons=(1, 4))[0]
        self.assertAlmostEqual(result["close_return_1d_pct"], 5.0)
        self.assertAlmostEqual(result["mfe_1d_pct"], 10.0)
        self.assertEqual(result["maturity_4d"], "IN_PROGRESS")
        event_with_decision_price = {**event, "decision_price": 12.0}
        one_day = track_recommendation_outcomes(
            [event_with_decision_price], bars, dates, horizons=(1,),
        )[0]
        self.assertEqual(one_day["outcome_reference_price_source"], "frozen_decision_price")
        self.assertAlmostEqual(one_day["mfe_1d_pct"], (11 / 12 - 1) * 100)
        del bars["main_sh"]["600000"][dates[2]]
        result = track_recommendation_outcomes([event], bars, dates, horizons=(2,))[0]
        self.assertEqual(result["maturity_2d"], "DATA_BLOCKED")

    def test_outcome_tracking_rejects_unsorted_calendar(self):
        with self.assertRaises(ValueError):
            track_recommendation_outcomes([], {}, ["2026-12-02", "2026-12-01"])

    def test_execution_model_handles_t_plus_one_limit_lock_and_partial_fill(self):
        same_day = assess_daily_fill(
            "d1", "d1", {"open": 10, "high": 10, "low": 10, "close": 10,
                         "volume": 1000}, board="main_sh", side="SELL",
        )
        self.assertEqual(same_day["reason"], "T_PLUS_ONE_RESTRICTION")
        locked = assess_daily_fill(
            "d1", "d2", {"open": 11, "high": 11, "low": 11, "close": 11,
                         "volume": 1000, "previous_close": 10}, board="main_sh",
        )
        self.assertEqual(locked["reason"], "one_price_limit_lock")
        partial = assess_daily_fill(
            "d1", "d2", {"open": 10, "high": 11, "low": 9, "close": 10,
                         "volume": 10}, board="main_sh",
            model=ExecutionModel(max_participation_rate=.1), quantity=2,
        )
        self.assertEqual(partial["status"], "PARTIAL_FILL")
        suspended = assess_daily_fill(
            "d1", "d2", {"open": 10, "high": 11, "low": 9, "close": 10,
                         "volume": 1000, "status": "SUSPENDED"}, board="main_sh",
        )
        self.assertEqual(suspended["reason"], "suspended_or_halted")

    def test_exit_policy_respects_t_plus_one_and_incomplete_horizon(self):
        policy = ExitPolicy("stop", stop_loss_pct=5, max_holding_days=3)
        entry_only = simulate_daily_exit(
            10, 0, [{"date": "d1", "open": 10, "high": 10, "low": 10, "close": 10}],
            policy=policy,
        )
        self.assertEqual(entry_only["status"], "IN_PROGRESS")
        early_history = simulate_daily_exit(
            10, 0,
            [{"date": "d1", "open": 10, "high": 10, "low": 10, "close": 10},
             {"date": "d2", "open": 10, "high": 10, "low": 9, "close": 9}],
            policy=policy,
        )
        self.assertEqual(early_history["status"], "EXITED")
        no_trigger = simulate_daily_exit(
            10, 0,
            [{"date": "d1", "open": 10, "high": 10, "low": 10, "close": 10},
             {"date": "d2", "open": 10, "high": 10.2, "low": 9.9, "close": 10},
             {"date": "d3", "open": 10, "high": 10.2, "low": 9.9, "close": 10}],
            policy=policy,
        )
        self.assertEqual(no_trigger["status"], "IN_PROGRESS")
        suspended_exit = simulate_daily_exit(
            10, 0,
            [{"date": "d1", "open": 10, "high": 10, "low": 10, "close": 10},
             {"date": "d2", "open": 10, "high": 10, "low": 10, "close": 10,
              "status": "SUSPENDED"}],
            policy=policy,
        )
        self.assertEqual(suspended_exit["status"], "DATA_BLOCKED")

    def test_same_day_stop_target_ambiguity_is_not_favorable_first(self):
        policy = ExitPolicy("both", take_profit_pct=5, stop_loss_pct=5,
                            ambiguity_policy="MARK_AS_AMBIGUOUS")
        result = simulate_daily_exit(
            10, 0,
            [{"date": "d1", "open": 10, "high": 10, "low": 10, "close": 10},
             {"date": "d2", "open": 10, "high": 11, "low": 9, "close": 10}],
            policy=policy,
        )
        self.assertEqual(result["status"], "AMBIGUOUS")

    def test_performance_uses_horizon_specific_maturity_and_denominators(self):
        rows = [
            {"board": "main_sh", "code": "600000", "signal_date": "2026-12-01",
             "maturity_1d": "MATURED", "close_return_1d_pct": 2,
             "mfe_1d_pct": 3, "mae_1d_pct": -1},
            {"board": "main_sh", "code": "600001", "signal_date": "2026-12-01",
             "maturity_1d": "IN_PROGRESS", "close_return_1d_pct": None},
        ]
        result = evaluate_fixed_horizons(rows, horizons=(1,))
        self.assertEqual(result["1d"]["signal_event_view"]["count"], 1)
        potential = summarize_signal_potential(rows, horizons=(1,))
        self.assertEqual(potential["horizons"]["1d"]["matured_events"], 1)

    def test_formal_candidate_pairing_excludes_unmatured_and_invalid_returns(self):
        formal = [{"signal_date": "d1", "board": "main_sh", "code": "a",
                   "outcome_status": "MATURED", "net_return_pct": 1}]
        candidate = [{"signal_date": "d1", "board": "main_sh", "code": "a",
                      "outcome_status": "IN_PROGRESS", "net_return_pct": 9}]
        result = compare_paired_tracks(formal, candidate)
        self.assertEqual(result["paired_count"], 0)
        self.assertEqual(result["unmatured_pair_count"], 1)

    def test_cadence_only_fires_on_exchange_period_end(self):
        ordinary = review_schedule("2026-12-07")
        self.assertFalse(ordinary["monthly_formal_evaluation_due"])
        self.assertFalse(ordinary["quarterly_strategic_review_due"])
        month_end = review_schedule(
            "2026-12-31", is_month_end_trading_day=True,
            is_quarter_end_trading_day=True,
        )
        self.assertTrue(month_end["monthly_formal_evaluation_due"])
        self.assertTrue(month_end["quarterly_strategic_review_due"])

    def test_candidate_gate_requires_observation_and_context_coverage(self):
        blocked = candidate_observation_gate(
            trading_days_observed=10, valid_events=40,
            effective_sample_size=None, regime_coverage=1,
        )
        self.assertEqual(blocked["status"], "CONTINUE_OBSERVATION")
        passed = candidate_observation_gate(
            trading_days_observed=20, valid_events=100,
            effective_sample_size=50, regime_coverage=2,
        )
        self.assertEqual(passed["status"], "PASS_PROCESS_GATE")

    def test_feedback_proposal_is_research_only_and_write_once(self):
        events = [{"board": "main_sh", "code": "600000", "signal_date": "2026-12-01",
                   "outcome_status": "MATURED", "net_return_pct": 2,
                   "maturity_1d": "MATURED", "close_return_1d_pct": 2,
                   "maturity_3d": "MATURED", "close_return_3d_pct": 1,
                   "maturity_5d": "MATURED", "close_return_5d_pct": 1,
                   "maturity_10d": "MATURED", "close_return_10d_pct": 1,
                   "mfe_1d_pct": 3, "mae_1d_pct": -1}]
        result = build_performance_feedback(
            events=events, evidence={}, proposed_change={"recommendation": "NO_CHANGE"},
        )
        self.assertFalse(result["governance"]["automatic_parameter_activation"])
        self.assertEqual(result["proposal"]["status"], "BLOCKED")
        with tempfile.TemporaryDirectory() as tmp:
            with patch("ashare.research.monitoring.feedback_cycle.research_root",
                       side_effect=lambda store: Path(tmp) / store):
                target = save_feedback_proposal(result["proposal"])
                self.assertTrue(target.is_file())
                with self.assertRaises(FileExistsError):
                    save_feedback_proposal(result["proposal"])


if __name__ == "__main__":
    unittest.main()
