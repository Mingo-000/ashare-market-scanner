import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from email import policy
from email.parser import BytesParser

from ashare.reporting.afternoon_1440 import save_screening_csvs, write_reports, build_email_draft
from ashare.notifications.afternoon_1440 import send_email


class Afternoon1440ReportingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def sample_report(self):
        return {
            "trade_date": "2026-12-04",
            "candidate_total": 1,
            "overall_status": "PASS",
            "email_status": "PENDING",
            "boards": [{
                "board": "main_sh",
                "board_name": "沪市主板",
                "status": "PASS",
                "coverage": 1.0,
                "candidate_count": 1,
                "filter_stages": [{"filter": "A/B", "passed": 1, "eliminated": 0}],
                "validation_rows": [{"private": "omit from JSON"}],
                "all_stock_rows": [{"code": "600001", "screening_result": "candidate"}],
                "candidates": [{
                    "code": "600001", "name": "测试股份", "types": ["A", "B"],
                    "final_candidate": True, "score_total": 82,
                    "score_shape": 27, "score_volume": 21, "score_ma5": 17,
                    "score_candle": 9, "score_price": 8,
                    "chart_file": None, "pattern": "缩量整理后转强",
                    "session_close": 10.2, "ma5": 10.0, "ma5_deviation_pct": 2.0,
                    "today_vs_previous_day_volume_multiple": 1.8,
                    "yesterday_vs_previous_3day_avg_multiple": 0.8,
                    "lower_shadow_ratio": 0.1, "upper_shadow_ratio": 0.2,
                    "close_position": 0.8,
                }],
            }],
        }

    def test_csv_contract_keeps_full_market_and_candidate_outputs_separate(self):
        report = self.sample_report()
        paths = save_screening_csvs(report, self.out)
        self.assertEqual([p.name for p in paths], ["全市场逐股筛选结果.csv", "候选股票明细.csv"])
        self.assertIn("600001", paths[0].read_text(encoding="utf-8-sig"))
        self.assertIn("600001", paths[1].read_text(encoding="utf-8-sig"))
        self.assertEqual(report["csv_attachments"]["all_market"]["rows"], 1)
        self.assertEqual(report["csv_attachments"]["candidates"]["rows"], 1)

    def test_report_json_and_markdown_preserve_business_summary(self):
        report = self.sample_report()
        write_reports(report, self.out)
        saved = json.loads((self.out / "four_board_afternoon_report.json").read_text(encoding="utf-8"))
        markdown = (self.out / "four_board_afternoon_report.md").read_text(encoding="utf-8")
        self.assertNotIn("validation_rows", saved["boards"][0])
        self.assertIn("候选总数：1", markdown)
        self.assertIn("沪市主板", markdown)
        self.assertIn("初始100分排序", markdown)

    def test_email_body_keeps_candidate_and_score_and_two_csv_attachments(self):
        report = self.sample_report()
        csv_paths = save_screening_csvs(report, self.out)
        env = {
            "SMTP_HOST": "smtp.invalid", "SMTP_PORT": "465",
            "SMTP_USER": "sender@example.com", "SMTP_PASSWORD": "not-used",
            "EMAIL_TO": "receiver@example.com",
        }
        with patch.dict(os.environ, env, clear=True), patch(
            "ashare.notifications.afternoon_1440.send_mime_message"
        ) as send:
            draft = build_email_draft(report, csv_paths, self.out)
            status = send_email(draft)
        self.assertEqual(status, "SMTP_ACCEPTED_INLINE_DAILY_CHARTS:0")
        self.assertEqual(send.call_count, 1)
        message = BytesParser(policy=policy.default).parsebytes(send.call_args.args[0].as_bytes())
        parts = message.get_payload()
        html = parts[0].get_payload()[0].get_payload()[1].get_content()
        self.assertIn("600001 测试股份", html)
        self.assertIn("评分 82/100", html)
        self.assertEqual([p.get_filename() for p in parts[1:]], [
            "全市场逐股筛选结果.csv", "候选股票明细.csv"
        ])

    def test_missing_secrets_does_not_attempt_smtp(self):
        report = self.sample_report()
        paths = save_screening_csvs(report, self.out)
        with patch.dict(os.environ, {}, clear=True), patch(
            "ashare.notifications.afternoon_1440.send_mime_message"
        ) as send:
            draft = build_email_draft(report, paths, self.out)
            status = send_email(draft)
        self.assertTrue(status.startswith("NOT_SENT_MISSING_SECRETS:"))
        send.assert_not_called()


if __name__ == "__main__":
    unittest.main()
