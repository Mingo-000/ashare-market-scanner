import unittest
from unittest.mock import patch

from ashare.config import load_strategy_params
from ashare.strategies.engine import execute_strategy
from ashare.strategies.inputs import prepare_strategy_input
from ashare.strategies.outputs import build_strategy_result, rank_candidates, to_report_payload, to_report_payloads
from ashare.strategies.parameters import load_parameters, parameter_metadata
from ashare.strategies.registry import (
    StrategyDefinition, get_strategy, list_strategies, set_strategy_enabled,
)


class StrategyLayerArchitectureTests(unittest.TestCase):
    def test_registry_contains_independent_lifecycle_entries(self):
        ids = {item.strategy_id for item in list_strategies()}
        self.assertTrue({"intraday_1440", "daily_close", "auction_next_day", "daily_replay", "opening_0945"} <= ids)
        self.assertTrue(get_strategy("intraday_1440", require_enabled=True).enabled)
        self.assertTrue(get_strategy("auction_next_day").enabled)
        self.assertEqual(get_strategy("auction_next_day").lifecycle, "FOUNDATION_ONLY")

    def test_strategy_switch_is_independent_and_process_local(self):
        before = get_strategy("daily_close").enabled
        try:
            changed = set_strategy_enabled("daily_close", not before)
            self.assertEqual(changed.enabled, not before)
            self.assertEqual(get_strategy("intraday_1440").enabled, True)
        finally:
            set_strategy_enabled("daily_close", before)

    def test_parameter_profiles_are_strategy_owned_and_versioned(self):
        params = load_parameters("intraday_1440")
        self.assertEqual(params["today_vs_prevday_min"], 1.1)
        self.assertEqual(params["today_vs_prevday_max"], 3.5)
        self.assertEqual(params["yesterday_volume_ratio_max"], 0.85)
        self.assertEqual(parameter_metadata("intraday_1440")["parameter_version"], "1.0.0")
        self.assertEqual(load_strategy_params(), params)
        self.assertEqual(load_parameters("daily_close"), params)

    def test_unknown_parameter_version_is_rejected(self):
        with self.assertRaises(KeyError):
            load_parameters("intraday_1440", version="0.0.1")

    def test_analysis_output_adapter_validates_without_reading_source_paths(self):
        features = {
            "session_close": 10, "session_open": 9, "session_low": 8,
            "session_high": 11, "yesterday_close": 9,
            "today_vs_previous_day_volume_multiple": 1.5,
            "yesterday_vs_previous_3day_avg_multiple": 0.8,
            "ma5_deviation_pct": 2, "upper_shadow_ratio": 0.2,
            "close_position": 0.8, "name": "测试", "board": "main_sh",
            "prior_five_daily_rows": [{"close": 9, "volume": 10, "high": 11, "low": 8}] * 5,
        }
        prepared = prepare_strategy_input(
            "intraday_1440", features, trade_date="2026-12-07",
            snapshot_version="1440",
        )
        self.assertEqual(prepared.trade_date, "2026-12-07")
        self.assertEqual(prepared.snapshot_version, "1440")
        with self.assertRaises(ValueError):
            prepare_strategy_input(
                "intraday_1440", {"session_close": 10},
                trade_date="2026-12-07", snapshot_version="1440",
            )
        with self.assertRaises(ValueError):
            prepare_strategy_input(
                "intraday_1440", features, trade_date="2026-12-07",
                snapshot_version="1440", data_status="PARTIAL",
            )
        other_collection_time = prepare_strategy_input(
            "intraday_1440", features, trade_date="2026-12-07",
            snapshot_version="1045",
        )
        self.assertEqual(other_collection_time.snapshot_version, "1045")

    def test_auction_foundation_dispatch_uses_standard_batch_result(self):
        row = {"code": "600001", "buy_decision": "NOT_EVALUATED_RULES_UNCONFIRMED"}
        definition = StrategyDefinition(
            strategy_id="auction_next_day", version="0.1.0",
            input_contract="auction_input_0926_v1", output_contract="strategy_result_v1",
            parameter_profile=None, lifecycle="FOUNDATION_ONLY", enabled=True,
            evaluator=lambda request: [row],
        )
        with patch("ashare.strategies.engine.get_strategy", return_value=definition):
            results = execute_strategy("auction_next_day", object())
        self.assertEqual(len(results), 1)
        self.assertFalse(results[0]["candidate"])
        self.assertEqual(to_report_payloads(results), [row])

    def test_opening_0945_strategy_is_registered_but_does_not_invent_buy_rules(self):
        result = execute_strategy("opening_0945", {
            "trade_date": "2026-12-09", "data_status": "AVAILABLE",
            "code": "600001", "name": "测试股票",
        })
        self.assertEqual(result["strategy_id"], "opening_0945")
        self.assertFalse(result["candidate"])
        self.assertEqual(result["reason"], "NOT_EVALUATED_RULES_UNCONFIRMED")

    def test_result_contract_preserves_legacy_report_payload(self):
        payload = {"code": "600001", "pattern_A": True, "score_total": 88.5}
        result = build_strategy_result(
            strategy_id="daily_close", strategy_version="1.0.0",
            trade_date="2026-12-07", payload=payload, reason="candidate",
            parameter_version="1.0.0",
        )
        self.assertEqual(result["result_contract"], "strategy_result_v1")
        self.assertTrue(result["candidate"])
        self.assertEqual(result["score"], 88.5)
        self.assertEqual(to_report_payload(result), payload)
        self.assertEqual(rank_candidates([result])[0]["rank"], 1)

    def test_engine_dispatches_registered_strategy_and_wraps_output(self):
        definition = StrategyDefinition(
            strategy_id="intraday_1440", version="1.2.3",
            input_contract="test", output_contract="strategy_result_v1",
            parameter_profile=None, lifecycle="ACTIVE", enabled=True,
            evaluator=lambda features, params: (
                {"code": "600001", "final_candidate": True, "score_total": 91},
                "candidate",
            ),
        )
        with patch("ashare.strategies.engine.get_strategy", return_value=definition):
            result = execute_strategy(
                "intraday_1440", {"trade_date": "2026-12-07", "value": 1}
            )
        self.assertEqual(result["strategy_version"], "1.2.3")
        self.assertEqual(result["stock_code"], "600001")
        self.assertTrue(result["candidate"])
        self.assertEqual(result["reason"], "candidate")


if __name__ == "__main__":
    unittest.main()
