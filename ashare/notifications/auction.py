"""09:26 auction notification transport; report wording belongs to Reporting."""
from __future__ import annotations
import os
from ashare.notifications.mime import build_related_message
from ashare.notifications.smtp import send_mime_message

def notify_auction_report(draft: dict, *, enabled: bool = False) -> str:
    if not enabled: return "NOT_SENT_TASK1_PAUSED"
    required = ("SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD", "EMAIL_TO")
    missing = [name for name in required if not os.getenv(name)]
    if missing: return "NOT_SENT_MISSING_SECRETS:" + ",".join(missing)
    recipients = [value.strip() for value in os.environ["EMAIL_TO"].split(",") if value.strip()]
    if not recipients: return "NOT_SENT_NO_RECIPIENTS"
    message = build_related_message(subject=draft["subject"], sender=os.environ["SMTP_USER"],
        recipients=recipients, plain_text=draft["plain_text"], html_text=draft["html_text"],
        attachments=draft.get("attachments", ()))
    send_mime_message(message, host=os.environ["SMTP_HOST"], port=int(os.environ["SMTP_PORT"]),
        username=os.environ["SMTP_USER"], password=os.environ["SMTP_PASSWORD"],
        recipients=recipients, timeout=25)
    return "SMTP_ACCEPTED_AUCTION_REPORT"
__all__ = ["notify_auction_report"]
