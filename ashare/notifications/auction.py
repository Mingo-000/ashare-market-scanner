"""Auction report notification dispatch.

The task-1 orchestrator keeps this disabled while task 1 is paused. The sender
is implemented and testable, but no message is sent unless a caller explicitly
passes enabled=True after the task has been approved.
"""
from __future__ import annotations

import os
from pathlib import Path

from ashare.reporting.mime import build_related_message
from ashare.reporting.smtp import send_mime_message


def notify_auction_report(report: dict, *, enabled: bool = False) -> str:
    if not enabled:
        return "NOT_SENT_TASK1_PAUSED"

    required = ("SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD", "EMAIL_TO")
    missing = [name for name in required if not os.getenv(name)]
    if missing:
        return "NOT_SENT_MISSING_SECRETS:" + ",".join(missing)

    body_path = Path(report["report_body"])
    csv_path = Path(report["full_pool_csv"])
    if not body_path.is_file() or not csv_path.is_file():
        return "NOT_SENT_REPORT_ARTIFACT_MISSING"

    body = body_path.read_text(encoding="utf-8")
    recipients = [value.strip() for value in os.environ["EMAIL_TO"].split(",") if value.strip()]
    if not recipients:
        return "NOT_SENT_NO_RECIPIENTS"
    date = str(report.get("trade_date", ""))
    market = report.get("market_context", {})
    market_status = market.get("status", "MISSING")
    plain = (
        f"09:25竞价分析｜{date}\n"
        f"股票池：{report.get('pool_count', 0)}只；"
        f"买入推荐：{report.get('recommendation_count', 0)}只。\n"
        f"市场环境数据状态：{market_status}。\n"
        "全量逐股分析见CSV附件。"
    )
    message = build_related_message(
        subject=f"A股09:25竞价分析｜{date}",
        sender=os.environ["SMTP_USER"],
        recipients=recipients,
        plain_text=plain,
        html_text=body,
        attachments=[(csv_path.name, csv_path.read_bytes(), "csv")],
    )
    send_mime_message(
        message,
        host=os.environ["SMTP_HOST"],
        port=int(os.environ["SMTP_PORT"]),
        username=os.environ["SMTP_USER"],
        password=os.environ["SMTP_PASSWORD"],
        recipients=recipients,
        timeout=25,
    )
    return "SMTP_ACCEPTED_AUCTION_REPORT"


__all__ = ["notify_auction_report"]
