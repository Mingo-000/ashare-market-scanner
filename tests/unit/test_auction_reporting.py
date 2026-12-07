import csv
import tempfile
import unittest
from pathlib import Path

from ashare.reporting.auction import build_auction_report


class AuctionReportingTests(unittest.TestCase):
    def test_full_pool_is_saved_and_unconfigured_rules_never_become_recommendations(self):
        rows = [
            {
                "code": "600001",
                "name": "测试股票",
                "auction_gate_status": "PASS",
                "ab_pattern_strategy_status": "PENDING_RULES",
                "ordinary_limit_up_strategy_status": "PENDING_RULES",
                "buy_decision": "NOT_EVALUATED_RULES_UNCONFIRMED",
                "auction_score": None,
                "strategy_reason": "Rules not configured",
            },
            {
                "code": "600002",
                "name": "缺失股票",
                "auction_gate_status": "NOT_EVALUATED_DATA_INCOMPLETE",
                "ab_pattern_strategy_status": "NOT_EVALUATED_DATA_INCOMPLETE",
                "ordinary_limit_up_strategy_status": "NOT_EVALUATED_DATA_INCOMPLETE",
                "buy_decision": "NOT_EVALUATED_DATA_INCOMPLETE",
                "auction_score": None,
                "strategy_reason": "Source missing",
            },
        ]
        with tempfile.TemporaryDirectory() as temp:
            report = build_auction_report("2026-12-03", rows, Path(temp))
            self.assertEqual(report["pool_count"], 2)
            self.assertEqual(report["recommendation_count"], 0)
            self.assertEqual(report["notification_status"], "NOT_SENT_TASK1_PAUSED")
            with open(report["full_pool_csv"], newline="", encoding="utf-8-sig") as handle:
                saved = list(csv.DictReader(handle))
            self.assertEqual([row["code"] for row in saved], ["600001", "600002"])
            body = Path(report["report_body"]).read_text(encoding="utf-8")
            self.assertIn("本次未生成可执行买入推荐", body)
            self.assertIn("尚未配置", body)


if __name__ == "__main__":
    unittest.main()
