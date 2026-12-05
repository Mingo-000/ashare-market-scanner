"""Auction-analysis report artifact generation.

This module writes the full-pool audit CSV, JSON summary and a human-readable
report body. It deliberately does not send email or create buy recommendations.
"""
from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from ashare.reporting.files import write_csv_rows, write_json_report


def build_auction_report(
    trade_date: str,
    rows: Sequence[Mapping[str, Any]],
    output_dir: Path,
    market_context: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Persist all pool outcomes and a report body without sending notifications."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    records = [dict(row) for row in rows]
    gate_counts = Counter(str(row.get("auction_gate_status", "UNKNOWN")) for row in records)
    ab_counts = Counter(str(row.get("ab_pattern_strategy_status", "UNKNOWN")) for row in records)
    ordinary_counts = Counter(
        str(row.get("ordinary_limit_up_strategy_status", "UNKNOWN")) for row in records
    )
    recommendations = [
        row for row in records if str(row.get("buy_decision", "")) == "BUY"
    ]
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
        "strategy_rules_status": (
            "CONFIGURED" if recommendations else "NOT_CONFIGURED_OR_NO_BUY_SIGNAL"
        ),
        "recommendations": recommendations,
        "full_pool_csv": str(csv_path),
        "report_body": str(body_path),
        "notification_status": "NOT_SENT_TASK1_PAUSED",
        "market_context": dict(market_context or {"status": "MISSING"}),
    }
    write_json_report(json_path, report)
    market_context_summary = report["market_context"].get("summary", {})
    industry_context = market_context_summary.get("industry", {})
    concept_context = market_context_summary.get("concept", {})
    context_line = (
        f"市场环境：{report['market_context'].get('status', 'MISSING')}；"
        f"行业涨幅均值 {industry_context.get('average_change_pct')}%、上涨比例 {industry_context.get('positive_change_ratio')}、"
        f"量能变化 {industry_context.get('average_volume_change_pct')}%、正流入比例 {industry_context.get('positive_main_flow_ratio')}；"
        f"概念涨幅均值 {concept_context.get('average_change_pct')}%、上涨比例 {concept_context.get('positive_change_ratio')}、"
        f"量能变化 {concept_context.get('average_volume_change_pct')}%、正流入比例 {concept_context.get('positive_main_flow_ratio')}。"
    )
    if recommendations:
        items = "".join(
            "<li>{code} {name}｜竞价涨幅 {change}%｜评分 {score}</li>".format(
                code=row.get("code", ""),
                name=row.get("name", ""),
                change=row.get("auction_change_pct", ""),
                score=row.get("auction_score", ""),
            )
            for row in recommendations
        )
        body = (
            f"<html><body><h2>09:25竞价分析｜{trade_date}</h2>"
            f"<p>通过策略买入条件：{len(recommendations)}只</p><ul>{items}</ul>"
            f"<p>{context_line}</p>"
            "<p>全量股票及未通过原因见附件CSV。</p></body></html>"
        )
    else:
        body = (
            f"<html><body><h2>09:25竞价分析｜{trade_date}</h2>"
            "<p>本次没有生成可执行买入推荐。</p>"
            "<p>当前竞价策略的专属买入条件、风险条件和评分规则尚未配置并验收；"
            "仅通过3%竞价涨幅门槛不代表买入信号。</p>"
            f"<p>{context_line}</p>"
            "<p>全池股票、数据状态、策略状态及未通过原因均保留在附件CSV。</p>"
            "</body></html>"
        )
    body_path.write_text(body, encoding="utf-8")
    report["json_report"] = str(json_path)
    return report
