import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from email import policy
from email.parser import BytesParser

from ashare.reporting.daily_close import save_csv, build_email_draft
from ashare.notifications.daily_close import send_email


class DailyCloseReportingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name)
        self.png = self.out / "candidate.png"
        self.png.write_bytes(bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010802000000"))
        self.all_csv = self.out / "all.csv"
        self.candidate_csv = self.out / "intersection.csv"
        self.all_csv.write_text("code\n600001\n", encoding="utf-8")
        self.candidate_csv.write_text("code\n600001\n", encoding="utf-8")
        self.board_names = {"main_sh": "沪市主板", "main_sz": "深市主板"}
        self.main_boards = ("main_sh", "main_sz")

    def tearDown(self):
        self.tmp.cleanup()

    def test_close_csv_excludes_nested_list_fields_as_legacy(self):
        path = self.out / "close.csv"
        save_csv(path, [{"code": "600001", "types": ["A", "B"]}])
        content = path.read_text(encoding="utf-8-sig")
        self.assertIn("code", content)
        self.assertNotIn("types", content)
        self.assertNotIn("A/B", content)

    def _draft(self, candidates=None, boards=None):
        return build_email_draft(
            "2026-12-04", candidates or [], boards or {}, [],
            self.candidate_csv, self.all_csv, self.board_names,
            self.main_boards, self.out,
        )

    def test_email_keeps_intersection_wording_inline_chart_and_attachment_order(self):
        candidate = {
            "board": "main_sh", "full_code": "sh.600001", "code": "600001",
            "name": "测试股份", "types": ["A"], "signal_date": "2026-12-04",
            "close": 11.0, "limit_price": 11.0, "volume_ratio": 1.5,
            "ma5_deviation_pct": 2.0,
        }
        boards = {"main_sh": {"history": {"sh.600001": object()}}}
        env = {
            "SMTP_HOST": "smtp.invalid", "SMTP_PORT": "465",
            "SMTP_USER": "sender@example.com", "SMTP_PASSWORD": "not-used",
            "EMAIL_TO": "receiver@example.com",
        }
        with patch("ashare.reporting.daily_close.make_chart", return_value=self.png) as chart:
            draft = self._draft([candidate], boards)
        with patch.dict(os.environ, env, clear=True), patch(
            "ashare.notifications.daily_close.send_mime_message"
        ) as send:
            status = send_email(draft)
        self.assertEqual(status, "SMTP_ACCEPTED_INLINE_CHARTS:1")
        chart.assert_called_once()
        message = BytesParser(policy=policy.default).parsebytes(send.call_args.args[0].as_bytes())
        parts = message.get_payload()
        html = parts[0].get_payload()[0].get_payload()[1].get_content()
        self.assertIn("仅列交集", html)
        self.assertIn("600001 测试股份", html)
        self.assertEqual([part.get_filename() for part in parts[1:]], ["all.csv", "intersection.csv"])
        self.assertEqual(parts[0].get_payload()[1].get_filename(), "candidate.png")

    def test_failed_codes_csv_is_attached_when_present(self):
        failed_csv = self.out / "failed_codes.csv"
        failed_csv.write_text("code,status\n600002,FAIL\n", encoding="utf-8")
        draft = self._draft()
        self.assertTrue(any(item[0] == "failed_codes.csv" for item in draft["attachments"]))

    def test_empty_candidate_email_does_not_create_inline_images(self):
        env = {
            "SMTP_HOST": "smtp.invalid", "SMTP_PORT": "465",
            "SMTP_USER": "sender@example.com", "SMTP_PASSWORD": "not-used",
            "EMAIL_TO": "receiver@example.com",
        }
        draft = self._draft()
        with patch.dict(os.environ, env, clear=True), patch(
            "ashare.notifications.daily_close.send_mime_message"
        ) as send:
            status = send_email(draft)
        self.assertEqual(status, "SMTP_ACCEPTED_INLINE_CHARTS:0")
        send.assert_called_once()

    def test_missing_secrets_does_not_attempt_smtp(self):
        draft = self._draft()
        with patch.dict(os.environ, {}, clear=True), patch(
            "ashare.notifications.daily_close.send_mime_message"
        ) as send:
            status = send_email(draft)
        self.assertTrue(status.startswith("NOT_SENT_MISSING_SECRETS:"))
        send.assert_not_called()


if __name__ == "__main__":
    unittest.main()
