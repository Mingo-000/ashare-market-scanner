import unittest
from unittest.mock import patch

from ashare.orchestration.auction_task import run_auction_task


class AuctionTaskOrchestrationTests(unittest.TestCase):
    def test_task_only_collects_market_context_and_auction_inputs(self):
        events = []
        market_result = {"sector_daily": {"status": "PASS"}}
        collection_result = {
            "final_result_status": "COMPLETE",
            "pool_count": 2,
            "signal_date": "2026-12-04",
        }

        class MarketIndexCollector:
            def collect_snapshot(self, version, trade_date=None):
                events.append(("market", version, trade_date))
                return market_result

        def collect(trade_date=None):
            events.append(("auction", trade_date))
            return collection_result

        with patch("ashare.orchestration.auction_task.MarketIndexCollector", MarketIndexCollector), patch(
            "ashare.orchestration.auction_task.collect_auction_data", side_effect=collect
        ):
            result = run_auction_task("2026-12-05")

        self.assertCountEqual(events, [
            ("market", "0926", "2026-12-05"),
            ("auction", "2026-12-05"),
        ])
        self.assertEqual(result["market_context_status"], "PASS")
        self.assertEqual(result["auction_collection_status"], "COMPLETE")
        self.assertEqual(result["auction_pool_count"], 2)
        self.assertEqual(result["auction_signal_date"], "2026-12-04")
        self.assertEqual(result["analysis"], "NOT_RUN")
        self.assertEqual(result["strategy_report"], "NOT_GENERATED")
        self.assertEqual(result["notification"], "NOT_SENT")


if __name__ == "__main__":
    unittest.main()
