"""Offline tests for the confirmed shared auction strategy gates."""
import unittest

from ashare.strategies.auction import evaluate_auction_record


def complete(change):
    return {"row_status": "COMPLETE", "auction_change_pct": change}


class AuctionStrategyQualificationTests(unittest.TestCase):
    def test_exactly_three_percent_enters_follow_up_judgment(self):
        result = evaluate_auction_record(
            complete(3.0), prior_signal={"pattern_A": True}
        )
        self.assertEqual(result["auction_gate_status"], "PASS")
        self.assertEqual(result["ab_pattern_strategy_status"], "PENDING_RULES")
        self.assertEqual(result["ordinary_limit_up_strategy_status"], "PENDING_RULES")
        self.assertEqual(result["buy_decision"], "NOT_EVALUATED_RULES_UNCONFIRMED")
        self.assertIsNone(result["auction_score"])

    def test_ab_only_strategy_requires_prior_ab_signal(self):
        result = evaluate_auction_record(complete(1.2), prior_signal={})
        self.assertEqual(
            result["ab_pattern_strategy_status"],
            "NOT_APPLICABLE_NO_PRIOR_AB_SIGNAL",
        )
        self.assertEqual(result["ordinary_limit_up_strategy_status"], "PENDING_RULES")

    def test_both_prior_ab_tags_make_ab_strategy_eligible(self):
        result = evaluate_auction_record(
            complete(0.5), prior_signal={"pattern_A": True, "pattern_B": True}
        )
        self.assertTrue(result["ab_pattern_eligible"])
        self.assertEqual(result["ab_pattern_strategy_status"], "PENDING_RULES")

    def test_above_three_percent_is_hard_rejection_for_both_strategies(self):
        result = evaluate_auction_record(
            complete(3.0001), prior_signal={"pattern_B": True}
        )
        self.assertEqual(result["auction_gate_status"], "REJECTED_CHANGE_ABOVE_MAX")
        self.assertEqual(result["ab_pattern_strategy_status"], "REJECTED_CHANGE_ABOVE_MAX")
        self.assertEqual(
            result["ordinary_limit_up_strategy_status"], "REJECTED_CHANGE_ABOVE_MAX"
        )

    def test_incomplete_source_is_not_a_strategy_failure_or_buy_signal(self):
        result = evaluate_auction_record(
            {"row_status": "SOURCE_ERROR", "auction_change_pct": 1.0},
            prior_signal={"pattern_A": True},
        )
        self.assertEqual(result["auction_gate_status"], "NOT_EVALUATED_DATA_INCOMPLETE")
        self.assertEqual(
            result["ordinary_limit_up_strategy_status"], "NOT_EVALUATED_DATA_INCOMPLETE"
        )

    def test_invalid_change_is_not_evaluated(self):
        result = evaluate_auction_record(complete("not-a-number"))
        self.assertEqual(result["auction_gate_status"], "NOT_EVALUATED_INVALID_CHANGE")

    def test_threshold_must_be_non_negative_and_finite(self):
        with self.assertRaises(ValueError):
            evaluate_auction_record(complete(1.0), max_auction_change_pct=-1)


if __name__ == "__main__":
    unittest.main()
