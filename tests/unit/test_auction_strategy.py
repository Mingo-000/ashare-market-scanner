"""Offline tests for the two-strategy auction analysis entry points."""
import unittest

from ashare.strategies.auction import (
    evaluate_auction_batch,
    evaluate_auction_record,
)


POOL_ROW = {
    "signal_date": "2026-12-02",
    "board": "main_sh",
    "code": "600001",
    "name": "测试股票",
    "limit_up_close": True,
}

AB_ROW = {
    **POOL_ROW,
    "pattern_A": True,
    "pattern_B": False,
}


def complete(change):
    return {
        "trade_date": "2026-12-03",
        "signal_date": "2026-12-02",
        "board": "main_sh",
        "code": "600001",
        "name": "测试股票",
        "row_status": "COMPLETE",
        "source_semantics_status": "VALIDATED",
        "record_type": "auction_final_result_source_0926",
        "source_timestamp": "2026-12-03 09:26:00",
        "business_signal_time": "09:25",
        "auction_price": 11.0,
        "previous_close": 10.0,
        "auction_change_pct": change,
        "auction_volume_to_prevday_pct": 12.5,
    }


class AuctionStrategyQualificationTests(unittest.TestCase):
    def test_exactly_three_percent_enters_follow_up_judgment(self):
        record = complete(3.0)
        record["auction_price"] = 10.3
        prior = {**POOL_ROW, "pattern_A": True}
        result = evaluate_auction_record(record, prior_signal=prior)
        self.assertEqual(result["auction_gate_status"], "PASS")
        self.assertEqual(result["ab_pattern_strategy_status"], "PENDING_RULES")
        self.assertEqual(result["ordinary_limit_up_strategy_status"], "PENDING_RULES")
        self.assertEqual(result["buy_decision"], "NOT_EVALUATED_RULES_UNCONFIRMED")
        self.assertIsNone(result["auction_score"])


    def test_unverified_0926_source_semantics_blocks_strategy_evaluation(self):
        record = complete(1.0)
        record["source_semantics_status"] = "PENDING_FULL_POOL_VALIDATION"
        result = evaluate_auction_record(record, prior_signal={**POOL_ROW, "pattern_A": True})
        self.assertEqual(
            result["auction_gate_status"], "NOT_EVALUATED_SOURCE_SEMANTICS_UNVERIFIED"
        )
        self.assertEqual(
            result["ordinary_limit_up_strategy_status"],
            "NOT_EVALUATED_SOURCE_SEMANTICS_UNVERIFIED",
        )
        self.assertNotEqual(result["buy_decision"], "BUY")

    def test_zero_or_negative_opening_gap_is_rejected_for_both_strategies(self):
        for change in (0.0, -0.01):
            result = evaluate_auction_record(complete(change), prior_signal={**POOL_ROW, "pattern_A": True})
            self.assertEqual(result["auction_gate_status"], "REJECTED_NON_POSITIVE_GAP")
            self.assertEqual(result["ab_pattern_strategy_status"], "REJECTED_NON_POSITIVE_GAP")
            self.assertEqual(result["ordinary_limit_up_strategy_status"], "REJECTED_NON_POSITIVE_GAP")

    def test_ordinary_strategy_does_not_require_ab_signal(self):
        result = evaluate_auction_record(
            complete(1.2), prior_signal={**POOL_ROW, "pattern_A": False, "pattern_B": False}
        )
        self.assertEqual(
            result["ab_pattern_strategy_status"],
            "NOT_APPLICABLE_NO_PRIOR_AB_SIGNAL",
        )
        self.assertEqual(result["ordinary_limit_up_strategy_status"], "PENDING_RULES")

    def test_ab_strategy_accepts_either_prior_pattern(self):
        result = evaluate_auction_record(
            complete(0.5), prior_signal={**POOL_ROW, "pattern_A": False, "pattern_B": True}
        )
        self.assertTrue(result["ab_pattern_eligible"])
        self.assertEqual(result["ab_pattern_strategy_status"], "PENDING_RULES")

    def test_above_three_percent_remains_for_contextual_evaluation(self):
        result = evaluate_auction_record(
            complete(5.2), prior_signal={**POOL_ROW, "pattern_A": True},
            market_context={
                "industry_context": "strong",
                "concept_context": "strong",
                "stock_vs_industry_5d": 2.1,
                "stock_vs_concept_5d": 3.4,
            },
        )
        self.assertEqual(result["auction_gate_status"], "PASS")
        self.assertEqual(result["auction_change_vs_reference"], "ABOVE_REFERENCE")
        self.assertEqual(result["market_context_status"], "AVAILABLE")
        self.assertEqual(result["ab_pattern_strategy_status"], "PENDING_RULES")
        self.assertEqual(result["ordinary_limit_up_strategy_status"], "PENDING_RULES")

    def test_incomplete_source_is_not_a_strategy_failure_or_buy_signal(self):
        record = complete(1.0)
        record["row_status"] = "SOURCE_ERROR"
        result = evaluate_auction_record(record, prior_signal={**POOL_ROW, "pattern_A": True})
        self.assertEqual(result["auction_gate_status"], "NOT_EVALUATED_DATA_INCOMPLETE")
        self.assertEqual(
            result["ordinary_limit_up_strategy_status"], "NOT_EVALUATED_DATA_INCOMPLETE"
        )

    def test_source_contract_and_signal_time_are_enforced(self):
        record = complete(1.0)
        record["record_type"] = "raw_intraday_snapshot"
        result = evaluate_auction_record(record, prior_signal=POOL_ROW)
        self.assertEqual(result["auction_gate_status"], "NOT_EVALUATED_SOURCE_CONTRACT_MISMATCH")
        record = complete(1.0)
        record["business_signal_time"] = "09:26"
        result = evaluate_auction_record(record, prior_signal=POOL_ROW)
        self.assertEqual(result["auction_gate_status"], "NOT_EVALUATED_SIGNAL_TIME_MISMATCH")

    def test_missing_prior_pool_membership_is_not_evaluated(self):
        result = evaluate_auction_record(complete(1.0), prior_signal=None)
        self.assertEqual(result["auction_gate_status"], "NOT_EVALUATED_PRIOR_POOL_MISSING")

    def test_non_limit_up_stock_is_not_applicable(self):
        prior = {**POOL_ROW, "limit_up_close": False}
        result = evaluate_auction_record(complete(1.0), prior_signal=prior)
        self.assertEqual(result["auction_gate_status"], "NOT_APPLICABLE_NOT_PRIOR_LIMIT_UP")

    def test_invalid_change_is_not_evaluated(self):
        result = evaluate_auction_record(
            complete("not-a-number"), prior_signal=POOL_ROW
        )
        self.assertEqual(result["auction_gate_status"], "NOT_EVALUATED_INVALID_CHANGE")

    def test_reference_and_minimum_threshold_must_be_non_negative(self):
        with self.assertRaises(ValueError):
            evaluate_auction_record(
                complete(1.0), prior_signal=POOL_ROW, auction_change_reference_pct=-1
            )
        with self.assertRaises(ValueError):
            evaluate_auction_record(
                complete(1.0), prior_signal=POOL_ROW,
                min_auction_change_exclusive_pct=-0.1,
            )

    def test_batch_join_marks_both_strategy_overlap(self):
        results = evaluate_auction_batch(
            [complete(1.0)],
            prior_limit_up_pool=[POOL_ROW],
            ab_pattern_candidates=[AB_ROW],
        )
        self.assertEqual(len(results), 1)
        self.assertTrue(results[0]["ab_pattern_eligible"])
        self.assertEqual(results[0]["ab_pattern_strategy_status"], "PENDING_RULES")
        self.assertEqual(results[0]["ordinary_limit_up_strategy_status"], "PENDING_RULES")

    def test_batch_join_keeps_ordinary_limit_up_only_candidate(self):
        results = evaluate_auction_batch(
            [complete(1.0)],
            prior_limit_up_pool=[POOL_ROW],
            ab_pattern_candidates=[],
        )
        self.assertFalse(results[0]["ab_pattern_eligible"])
        self.assertEqual(
            results[0]["ab_pattern_strategy_status"],
            "NOT_APPLICABLE_NO_PRIOR_AB_SIGNAL",
        )
        self.assertEqual(results[0]["ordinary_limit_up_strategy_status"], "PENDING_RULES")


    def test_batch_joins_market_context_by_signal_date_board_and_code(self):
        context = {
            "signal_date": "2026-12-02",
            "board": "main_sh",
            "code": "600001",
            "industry_context": "strong",
            "concept_context": "strong",
            "industry_rank": 2,
            "concept_rank": 1,
        }
        results = evaluate_auction_batch(
            [complete(4.8)],
            prior_limit_up_pool=[POOL_ROW],
            ab_pattern_candidates=[AB_ROW],
            market_context_rows=[context],
        )
        self.assertEqual(results[0]["auction_change_vs_reference"], "ABOVE_REFERENCE")
        self.assertEqual(results[0]["market_context_status"], "AVAILABLE")
        self.assertEqual(results[0]["industry_rank"], 2)
        self.assertEqual(results[0]["concept_rank"], 1)

    def test_batch_rejects_record_missing_from_prior_limit_up_pool(self):
        results = evaluate_auction_batch(
            [complete(1.0)],
            prior_limit_up_pool=[],
            ab_pattern_candidates=[],
        )
        self.assertEqual(
            results[0]["auction_gate_status"], "NOT_EVALUATED_PRIOR_POOL_MISMATCH"
        )

    def test_duplicate_pool_keys_are_rejected(self):
        with self.assertRaises(ValueError):
            evaluate_auction_batch(
                [complete(1.0)],
                prior_limit_up_pool=[POOL_ROW, POOL_ROW],
                ab_pattern_candidates=[],
            )


if __name__ == "__main__":
    unittest.main()
