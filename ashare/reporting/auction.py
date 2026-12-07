"""Auction-analysis report artifact generation.

This module serializes supplied analysis/strategy outcomes and delegates
human-readable presentation to reporting templates. It never creates signals.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime
from zoneinfo import ZoneInfo
import os
from pathlib import Path
from typing import Any, Mapping, Sequence

from ashare.reporting.files import write_csv_rows, write_json_report
from ashare.reporting.templates.auction import render_auction_html


def _rules_status(records: Sequence[Mapping[str, Any]], recommendations: Sequence[Mapping[str, Any]]) -> str:
    if any(
        str(row.get("buy_decision", "")) in {
            "NOT_EVALUATED_RULES_UNCONFIRMED", "PENDING_RULES", "NOT_CONFIGURED"
        }
        or str(row.get("score_status", "")) == "NOT_CONFIGURED"
        or str(row.get("ab_pattern_strategy_status", "")) == "PENDING_RULES"
        or str(row.get("ordinary_limit_up_strategy_status", "")) == "PENDING_RULES"
        for row in records
    ):
        return "NOT_CONFIGURED"
    if recommendations:
        return "CONFIGURED_WITH_BUY_SIGNAL"
    return "CONFIGURED_NO_BUY_SIGNAL" if records else "UNKNOWN"


def build_auction_report(
    trade_date: str,
    rows: Sequence[Mapping[str, Any]],
    output_dir: Path,
    market_context: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Persist the full-pool audit CSV, JSON summary and rendered HTML body."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    records = [dict(row) for row in rows]
    gate_counts = Counter(str(row.get("auction_gate_status", "UNKNOWN")) for row in records)
    ab_counts = Counter(str(row.get("ab_pattern_strategy_status", "UNKNOWN")) for row in records)
    ordinary_counts = Counter(
        str(row.get("ordinary_limit_up_strategy_status", "UNKNOWN")) for row in records
    )
    rules_unconfigured = any(
        str(row.get("buy_decision", "")) in {
            "NOT_EVALUATED_RULES_UNCONFIRMED", "PENDING_RULES", "NOT_CONFIGURED"
        }
        or str(row.get("score_status", "")) == "NOT_CONFIGURED"
        or str(row.get("ab_pattern_strategy_status", "")) == "PENDING_RULES"
        or str(row.get("ordinary_limit_up_strategy_status", "")) == "PENDING_RULES"
        for row in records
    )
    recommendations = [
        row for row in records
        if str(row.get("buy_decision", "")) == "BUY" and not rules_unconfigured
    ]
    strategy_rules_status = _rules_status(records, recommendations)
    csv_path = output_dir / "auction_full_pool_analysis.csv"
    json_path = output_dir / "auction_analysis_report.json"
    body_path = output_dir / "auction_report_body.html"
    write_csv_rows(csv_path, records, exclude_nested=True)
    report = {
        "trade_date": trade_date,
        "pool_count": len(records),
        "auction_gate_counts": dict(gate_counts),
        "ab_pattern_strategy_counts": dict(ab_counts),
        "ordinary_limit_up_strategy_counts": dict(ordinary_counts),
        "recommendation_count": len(recommendations),
        "strategy_rules_status": strategy_rules_status,
        "recommendations": recommendations,
        "full_pool_csv": str(csv_path),
        "report_body": str(body_path),
        "notification_status": "NOT_SENT_TASK1_PAUSED",
        "market_context": dict(market_context or {"status": "MISSING"}),
    }
    write_json_report(json_path, report)
    body = render_auction_html(
        trade_date=trade_date,
        recommendations=recommendations,
        market_context=report["market_context"],
        strategy_rules_status=strategy_rules_status,
        pool_count=len(records),
    )
    body_path.write_text(body, encoding="utf-8")
    report["json_report"] = str(json_path)
    build_auction_email_draft(report)
    from ashare.reporting.lifecycle import finalize_report, archive_report, record_archive_status
    quality = finalize_report("auction", report, output_dir, [
        "auction_full_pool_analysis.csv", "auction_analysis_report.json",
        "auction_report_body.html", "email_body.html", "email_body.txt",
    ])
    report["report_quality"] = quality
    run_id = os.getenv("ASHARE_RUN_ID") or f"local-{trade_date}-{datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%H%M%S")}"
    try:
        report["archive_status"] = archive_report("auction", trade_date, run_id, output_dir)["status"]
    except Exception as archive_error:
        record_archive_status(output_dir, "FAILED", repr(archive_error))
        report["archive_status"] = "FAILED"
    return report

def build_auction_email_draft(report):
    """Create the 09:26 email draft; Notifications handles transport only."""
    from pathlib import Path
    from ashare.reporting.lifecycle import save_email_draft
    body_path = Path(report["report_body"])
    csv_path = Path(report["full_pool_csv"])
    date = str(report.get("trade_date", ""))
    market_status = report.get("market_context", {}).get("status", "MISSING")
    plain = (
        f"09:25竞价分析｜{date}\n"
        f"股票池：{report.get('pool_count', 0)}只；买入推荐：{report.get('recommendation_count', 0)}只。\n"
        f"市场环境数据状态：{market_status}。\n全量逐股分析见CSV附件。"
    )
    draft = {"subject": f"A股09:25竞价分析｜{date}", "plain_text": plain,
        "html_text": body_path.read_text(encoding="utf-8"),
        "attachments": [(csv_path.name, csv_path.read_bytes(), "csv")]}
    return save_email_draft(draft, body_path.parent)
