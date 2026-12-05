import unittest
from unittest.mock import patch

from ashare.orchestration.auction_analysis import evaluate_auction_batch_with_market_context


class AuctionAnalysisOrchestrationTests(unittest.TestCase):
    @patch("ashare.orchestration.auction_analysis.evaluate_auction_batch")
    @patch("ashare.orchestration.auction_analysis.load_auction_market_context")
    def test_loads_context_and_passes_it_to_strategy_without_enabling_buy(self, load_context, evaluate):
        context = [{"signal_date": "2026-12-04", "board": "main_sh",
                    "code": "600001", "market_context_status": "AVAILABLE"}]
        load_context.return_value = context
        evaluate.return_value = [{"code": "600001", "auction_gate_status": "PENDING_RULES"}]
        result = evaluate_auction_batch_with_market_context(
            [{"signal_date": "2026-12-04", "board": "main_sh", "code": "600001"}],
            prior_limit_up_pool=[{"signal_date": "2026-12-04", "board": "main_sh",
                                  "code": "600001", "limit_up_close": True}],
            ab_pattern_candidates=[],
            decision_at="2026-12-05T09:26:00+08:00",
            data_dir="/tmp/auction-context-test",
        )
        load_context.assert_called_once_with(
            "2026-12-04", ["600001"],
            decision_at="2026-12-05T09:26:00+08:00",
            data_dir="/tmp/auction-context-test",
        )
        self.assertEqual(evaluate.call_args.kwargs["market_context_rows"], context)
        self.assertFalse(result["buy_decisions_enabled"])
        self.assertEqual(result["strategy_rules_status"], "PENDING_RULES")
        self.assertEqual(result["results"][0]["auction_gate_status"], "PENDING_RULES")

    def test_rejects_mixed_signal_dates(self):
        with self.assertRaises(ValueError):
            evaluate_auction_batch_with_market_context(
                [{"signal_date": "2026-12-04", "code": "600001"},
                 {"signal_date": "2026-12-03", "code": "600002"}],
                prior_limit_up_pool=[], ab_pattern_candidates=[],
                decision_at="2026-12-05T09:26:00+08:00",
            )


if __name__ == "__main__":
    unittest.main()
