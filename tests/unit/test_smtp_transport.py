import unittest
from email.mime.text import MIMEText
from unittest.mock import MagicMock, patch

from ashare.notifications.smtp import send_mime_message


class SMTPTransportTests(unittest.TestCase):
    def setUp(self):
        self.message = MIMEText("offline test", "plain", "utf-8")
        self.recipients = ["a@example.com", "b@example.com"]

    @patch("ashare.notifications.smtp.ssl.create_default_context")
    @patch("ashare.notifications.smtp.smtplib.SMTP_SSL")
    @patch("ashare.notifications.smtp.smtplib.SMTP")
    def test_port_465_uses_implicit_tls(self, smtp_plain, smtp_ssl, make_context):
        client = MagicMock()
        client.esmtp_features = {}
        smtp_ssl.return_value.__enter__.return_value = client

        send_mime_message(
            self.message, host="smtp.example.com", port=465, username="sender@example.com",
            password="secret", recipients=self.recipients,
        )

        smtp_ssl.assert_called_once_with(
            "smtp.example.com", 465, context=make_context.return_value, timeout=120
        )
        smtp_plain.assert_not_called()
        client.login.assert_called_once_with("sender@example.com", "secret")
        client.sendmail.assert_called_once_with(
            "sender@example.com", self.recipients, self.message.as_bytes()
        )
        client.ehlo.assert_called_once_with()
        client.starttls.assert_not_called()

    @patch("ashare.notifications.smtp.ssl.create_default_context")
    @patch("ashare.notifications.smtp.smtplib.SMTP")
    def test_other_ports_use_starttls(self, smtp_plain, make_context):
        client = MagicMock()
        client.esmtp_features = {}
        smtp_plain.return_value.__enter__.return_value = client

        send_mime_message(
            self.message, host="smtp.example.com", port=587, username="sender@example.com",
            password="secret", recipients=self.recipients,
        )

        smtp_plain.assert_called_once_with("smtp.example.com", 587, timeout=120)
        self.assertEqual(client.ehlo.call_count, 3)
        client.starttls.assert_called_once_with(context=make_context.return_value)
        client.login.assert_called_once_with("sender@example.com", "secret")
        client.sendmail.assert_called_once_with(
            "sender@example.com", self.recipients, self.message.as_bytes()
        )


if __name__ == "__main__":
    unittest.main()
