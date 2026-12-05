import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ashare.notifications.auction import notify_auction_report


class AuctionNotificationTests(unittest.TestCase):
    def test_paused_task_never_sends_even_when_smtp_environment_is_present(self):
        with patch("ashare.notifications.auction.send_mime_message") as send:
            status = notify_auction_report({}, enabled=False)
        self.assertEqual(status, "NOT_SENT_TASK1_PAUSED")
        send.assert_not_called()

    def test_enabled_notification_sends_report_and_csv_attachment(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            body = root / "body.html"
            csv = root / "pool.csv"
            body.write_text("<html><body>report</body></html>", encoding="utf-8")
            csv.write_text("code,name\n600001,test\n", encoding="utf-8")
            report = {
                "trade_date": "2026-12-05",
                "report_body": str(body),
                "full_pool_csv": str(csv),
                "pool_count": 1,
                "recommendation_count": 0,
                "market_context": {"status": "PASS"},
            }
            env = {
                "SMTP_HOST": "smtp.example.test", "SMTP_PORT": "465",
                "SMTP_USER": "sender@example.test", "SMTP_PASSWORD": "secret",
                "EMAIL_TO": "receiver@example.test",
            }
            with patch.dict(os.environ, env), patch(
                "ashare.notifications.auction.send_mime_message"
            ) as send:
                status = notify_auction_report(report, enabled=True)
        self.assertEqual(status, "SMTP_ACCEPTED_AUCTION_REPORT")
        send.assert_called_once()
        message = send.call_args.args[0]
        self.assertIn("A股09:25竞价分析", message["Subject"])


if __name__ == "__main__":
    unittest.main()
