import unittest
from unittest.mock import patch

from ashare.orchestration.auction_task import run_auction_task


class AuctionTaskOrchestrationTests(unittest.TestCase):
    def test_task_runs_market_snapshot_collection_analysis_then_paused_notification(self):
        events = []
        market_result = {"sector_daily": {"status": "PASS"}}
        collection_result = {"final_result_status": "COMPLETE", "pool_count": 2}
        analysis_result = {
            "json_report": "/tmp/auction-analysis.json",
            "strategy_rules_status": "NOT_CONFIGURED_OR_NO_BUY_SIGNAL",
            "score_status": "NOT_CONFIGURED",
        }

        class MarketCollector:
            def collect_snapshot(self, version, trade_date=None):
                events.append(("market", version, trade_date))
                return market_result

        def collect(trade_date=None):
            events.append(("auction", trade_date))
            return collection_result

        def analyze(trade_date):
            events.append(("analysis", trade_date))
            return analysis_result

        def notify(report, *, enabled=False):
            events.append(("notify", enabled))
            return "NOT_SENT_TASK1_PAUSED"

        with patch("ashare.orchestration.auction_task.MarketContextCollector", MarketCollector), patch(
            "ashare.orchestration.auction_task.collect_auction_data", side_effect=collect
        ), patch(
            "ashare.orchestration.auction_task.run_auction_analysis", side_effect=analyze
        ), patch(
            "ashare.orchestration.auction_task.notify_auction_report", side_effect=notify
        ), patch(
            "ashare.orchestration.auction_task.results_root", return_value=__import__("pathlib").Path("/tmp")
        ), patch(
            "ashare.orchestration.auction_task.write_json_report"
        ):
            result = run_auction_task("2026-12-05")

        self.assertEqual(set(events[:2]), {
            ("market", "0926", "2026-12-05"),
            ("auction", "2026-12-05"),
        })
        self.assertEqual(events[2:], [
            ("analysis", "2026-12-05"),
            ("notify", False),
        ])
        self.assertEqual(result["task1_activation"], "PAUSED")
        self.assertEqual(result["notification_status"], "NOT_SENT_TASK1_PAUSED")
        self.assertEqual(result["score_status"], "NOT_CONFIGURED")


if __name__ == "__main__":
    unittest.main()
