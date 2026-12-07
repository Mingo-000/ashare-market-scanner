import unittest
from email import policy
from email.parser import BytesParser

from ashare.notifications.mime import build_related_message


class ReportingMimeTests(unittest.TestCase):
    def test_builds_legacy_mixed_related_alternative_tree(self):
        png = bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010802000000")
        message = build_related_message(
            subject="测试报告",
            sender="sender@example.com",
            recipients=["one@example.com", "two@example.com"],
            plain_text="纯文本正文",
            html_text="<html><body>HTML正文<img src='cid:chart-1'></body></html>",
            inline_images=[
                ("chart-1", "chart.png", png, None),
                ("chart-2", "chart-2.png", png, "png"),
            ],
            attachments=[
                ("all.csv", b"code\\n600001\\n", "csv"),
                ("summary.json", b"{}" , "json"),
            ],
        )

        parsed = BytesParser(policy=policy.default).parsebytes(message.as_bytes())
        self.assertEqual(parsed.get_content_type(), "multipart/mixed")
        self.assertEqual(parsed["Subject"], "测试报告")
        self.assertEqual(parsed["From"], "sender@example.com")
        self.assertEqual(parsed["To"], "one@example.com, two@example.com")

        parts = parsed.get_payload()
        self.assertEqual([part.get_content_type() for part in parts], [
            "multipart/related", "application/csv", "application/json"
        ])
        related = parts[0]
        nested = related.get_payload()
        self.assertEqual(nested[0].get_content_type(), "multipart/alternative")
        alternatives = nested[0].get_payload()
        self.assertEqual([part.get_content_type() for part in alternatives], [
            "text/plain", "text/html"
        ])
        self.assertEqual(alternatives[0].get_content(), "纯文本正文")
        self.assertIn("cid:chart-1", alternatives[1].get_content())

        images = nested[1:]
        self.assertEqual(len(images), 2)
        self.assertEqual(images[0]["Content-ID"], "<chart-1>")
        self.assertEqual(images[1]["Content-ID"], "<chart-2>")
        self.assertEqual(images[0].get_content_disposition(), "inline")
        self.assertEqual(images[1].get_content_disposition(), "inline")
        self.assertEqual(images[0].get_filename(), "chart.png")
        self.assertEqual(images[1].get_filename(), "chart-2.png")

        self.assertEqual(parts[1].get_content_disposition(), "attachment")
        self.assertEqual(parts[1].get_filename(), "all.csv")
        self.assertEqual(parts[2].get_content_disposition(), "attachment")
        self.assertEqual(parts[2].get_filename(), "summary.json")


if __name__ == "__main__":
    unittest.main()
