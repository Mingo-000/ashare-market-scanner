"""Auction-analysis report artifact generation.

This module serializes supplied analysis/strategy outcomes and delegates
human-readable presentation to reporting templates. It never creates signals.
"""
from __future__ import annotations

from collections import Counter
import csv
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
        "market_collection_status": (market_context or {}).get("collection_status", "FAIL"),
        "data_quality_status": (market_context or {}).get("data_quality_status", "UNASSESSED"),
        "failure_types": list((market_context or {}).get("failure_types", [])),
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
    email_draft = build_auction_email_draft(report)
    from ashare.reporting.lifecycle import finalize_report
    quality = finalize_report("auction", report, output_dir, [
        "auction_full_pool_analysis.csv", "竞价推荐名单.csv", "auction_analysis_report.json",
        "auction_report_body.html", "email_body.html", "email_body.txt",
    ])
    report["report_quality"] = quality
    report["archive_status"] = "PENDING_NOTIFICATION_AND_ARCHIVE"
    report["email_draft"] = email_draft
    return report

def build_auction_email_draft(report):
    """Create the 09:26 email draft; Notifications handles transport only."""
    from pathlib import Path
    from ashare.reporting.lifecycle import save_email_draft
    body_path = Path(report["report_body"])
    csv_path = Path(report["full_pool_csv"])
    date = str(report.get("trade_date", ""))
    market_context = report.get("market_context", {})
    market_status = market_context.get("collection_status", market_context.get("status", "MISSING"))
    market_enabled = bool(market_context.get("collection_selection", {}).get("collect_market", False))
    failure_lines = [
        f"数据失败：{item.get('type')}｜状态 {item.get('status')}｜行业覆盖 {item.get('industry_sector_daily_coverage')}｜概念覆盖 {item.get('concept_sector_daily_coverage')}｜成分覆盖 {item.get('membership_sector_coverage')}｜缺失 {item.get('missing_sources', item.get('missing_files', []))}"
        for item in report.get("failure_types", [])
    ] if market_enabled else []
    plain = (
        f"09:25竞价分析｜{date}\n"
        f"股票池：{report.get('pool_count', 0)}只；买入推荐：{report.get('recommendation_count', 0)}只。\n"
        f"数据质量：{report.get('data_quality_status', 'UNASSESSED')}。\n"
        + (f"市场采集状态：{market_status}。\n" if market_enabled else "")
        + "\n".join(failure_lines) + "\n全量逐股分析见CSV附件。"
    )
    if report.get("recommendations"):
        labels={"main_sh":"沪市主板","main_sz":"深市主板","chinext":"创业板","star":"科创板"}
        aliases={"SH":"main_sh","SZ":"main_sz","CY":"chinext","STAR":"star","沪市主板":"main_sh","深市主板":"main_sz","创业板":"chinext","科创板":"star"}
        for board in ("main_sh","main_sz","chinext","star"):
            group=[r for r in report["recommendations"] if aliases.get(str(r.get("board","main_sh")),str(r.get("board","main_sh")))==board]
            if group:
                plain += "\n" + labels[board] + "：" + "、".join(
                    f"{r.get('name','')}（评分 {r.get('auction_score','—')}）" for r in group
                )
    board_order=("main_sh","main_sz","chinext","star")
    board_labels={"main_sh":"沪市主板","main_sz":"深市主板","chinext":"创业板","star":"科创板"}
    aliases={"SH":"main_sh","SZ":"main_sz","CY":"chinext","STAR":"star","沪市主板":"main_sh","深市主板":"main_sz","创业板":"chinext","科创板":"star"}
    grouped={b:[] for b in board_order}
    for rec in report.get("recommendations",[]):
        raw=str(rec.get("board","main_sh"))
        grouped.setdefault(aliases.get(raw,raw),[]).append(rec)
    list_csv=body_path.parent/"竞价推荐名单.csv"
    with list_csv.open("w",encoding="utf-8-sig",newline="") as handle:
        writer=csv.writer(handle)
        writer.writerow([board_labels[b] for b in board_order])
        for idx in range(max((len(grouped.get(b,[])) for b in board_order),default=0)):
            writer.writerow([
                f"{grouped[b][idx].get('name','')}（{grouped[b][idx].get('auction_score','—')}）" if idx<len(grouped.get(b,[])) else ""
                for b in board_order
            ])
    draft = {"subject": f"A股09:25竞价分析｜{date}", "plain_text": plain,
        "html_text": body_path.read_text(encoding="utf-8"),
        "attachments": [(csv_path.name, csv_path.read_bytes(), "csv"),(list_csv.name,list_csv.read_bytes(),"csv")]}
    return save_email_draft(draft, body_path.parent)
