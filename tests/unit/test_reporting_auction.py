import tempfile
import unittest
from pathlib import Path

from ashare.reporting.auction import build_auction_report


class AuctionReportingTests(unittest.TestCase):
    def test_buy_recommendations_render_as_four_board_name_score_matrix(self):
        rows = [
            {"code": "600001", "name": "沪市测试", "board": "main_sh",
             "auction_score": 88, "buy_decision": "BUY"},
            {"code": "000001", "name": "深市测试", "board": "main_sz",
             "auction_score": 79, "buy_decision": "BUY"},
        ]
        with tempfile.TemporaryDirectory() as temp:
            result = build_auction_report("2026-12-07", rows, Path(temp))
            body = Path(result["report_body"]).read_text(encoding="utf-8")

        self.assertEqual(result["recommendation_count"], 2)
        for label in ("沪市主板", "深市主板", "创业板", "科创板", "沪市测试", "深市测试", "88", "79"):
            self.assertIn(label, body)
        self.assertEqual(body.count("colspan='2'"), 4)

    def test_unconfigured_strategy_report_does_not_reintroduce_three_percent_gate(self):
        rows = [{
            "code": "600001",
            "name": "测试股票",
            "auction_change_pct": 4.2,
            "buy_decision": "NOT_EVALUATED_RULES_UNCONFIRMED",
            "ab_pattern_strategy_status": "PENDING_RULES",
            "ordinary_limit_up_strategy_status": "PENDING_RULES",
            "score_status": "NOT_CONFIGURED",
        }]
        with tempfile.TemporaryDirectory() as temp:
            result = build_auction_report("2026-12-07", rows, Path(temp))
            body = Path(result["report_body"]).read_text(encoding="utf-8")

        self.assertEqual(result["strategy_rules_status"], "NOT_CONFIGURED")
        self.assertEqual(result["recommendation_count"], 0)
        self.assertEqual(result["archive_status"], "PENDING_NOTIFICATION_AND_ARCHIVE")
        self.assertIn("subject", result["email_draft"])
        self.assertEqual([x[0] for x in result["email_draft"]["attachments"]],
                         ["auction_full_pool_analysis.csv", "竞价推荐名单.csv"])
        list_csv=result["email_draft"]["attachments"][1][1].decode("utf-8-sig")
        self.assertEqual(len(list_csv.splitlines()[0].split(",")), 4)
        self.assertNotIn("3%", body)
        self.assertIn("连续特征", body)
        self.assertIn("不设置固定涨幅门槛", body)
        self.assertIn("尚未配置并验收", body)
        self.assertNotIn("市场行情", result["email_draft"]["html_text"])
        self.assertNotIn("市场环境", result["email_draft"]["html_text"])
        self.assertNotIn("市场采集", result["email_draft"]["plain_text"])
        self.assertNotIn("市场数据", result["email_draft"]["plain_text"])


if __name__ == "__main__":
    unittest.main()
