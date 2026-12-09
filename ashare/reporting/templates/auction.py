"""HTML template for the 09:25 auction report.

The template renders only supplied analysis/strategy outcomes. It never
infers eligibility, applies price-change gates, or creates recommendations.
"""
from __future__ import annotations

from html import escape
from typing import Any, Mapping, Sequence


def _market_context_line(market_context: Mapping[str, Any]) -> str:
    summary = market_context.get("summary", {})
    industry = summary.get("industry", {})
    concept = summary.get("concept", {})
    return (
        "市场环境：{status}；行业涨幅均值 {industry_avg}%，上涨比例 {industry_positive}，"
        "量能变化 {industry_volume}%；概念涨幅均值 {concept_avg}%，上涨比例 "
        "{concept_positive}，量能变化 {concept_volume}%。"
    ).format(
        status=escape(str(market_context.get("collection_status", market_context.get("status", "MISSING")))),
        industry_avg=escape(str(industry.get("average_change_pct", "NA"))),
        industry_positive=escape(str(industry.get("positive_change_ratio", "NA"))),
        industry_volume=escape(str(industry.get("average_volume_change_pct", "NA"))),
        concept_avg=escape(str(concept.get("average_change_pct", "NA"))),
        concept_positive=escape(str(concept.get("positive_change_ratio", "NA"))),
        concept_volume=escape(str(concept.get("average_volume_change_pct", "NA"))),
    )


def render_auction_html(
    trade_date: str,
    recommendations: Sequence[Mapping[str, Any]],
    market_context: Mapping[str, Any],
    strategy_rules_status: str,
    pool_count: int,
) -> str:
    """Render an auction report without adding strategy rules."""
    date_text = escape(str(trade_date))
    context_line = _market_context_line(market_context)
    data_quality = escape(str(market_context.get("data_quality_status", "UNASSESSED")))
    if recommendations:
        items = "".join(
            "<li>{code} {name}｜竞价涨幅 {change}%｜评分 {score}</li>".format(
                code=escape(str(row.get("code", ""))),
                name=escape(str(row.get("name", ""))),
                change=escape(str(row.get("auction_change_pct", "NA"))),
                score=escape(str(row.get("auction_score", "NA"))),
            )
            for row in recommendations
        )
        summary = (
            f"<p>策略输出的可执行买入信号：{len(recommendations)}只</p>"
            f"<ul>{items}</ul>"
        )
    elif strategy_rules_status == "NOT_CONFIGURED":
        summary = (
            "<p>本次未生成可执行买入推荐。</p>"
            "<p>竞价策略的专属买入条件、风险条件和评分规则尚未配置并验收。"
            "竞价涨幅作为连续特征保留，不设置固定涨幅门槛；"
            "报告不会自行推导买入信号。</p>"
        )
    else:
        summary = "<p>本次没有符合已配置策略条件的买入信号。</p>"
    failures = market_context.get("failure_types", [])
    failure_html = ""
    if failures:
        failure_items = "".join(
            "<li>" + escape(
                f"{item.get('type')}｜状态 {item.get('status')}｜"
                f"缺失 {item.get('missing_sources', item.get('missing_files', []))}"
            ) + "</li>"
            for item in failures
        )
        failure_html = f"<h3>数据质量失败明细</h3><ul>{failure_items}</ul>"
    return (
        f"<html><body><h2>09:25竞价分析｜{date_text}</h2>"
        f"<p>分析股票池：{int(pool_count)}只；数据质量：<b>{data_quality}</b></p>"
        f"{summary}<p>{context_line}</p>{failure_html}"
        "<p>全池股票、数据状态、策略状态及未通过原因均保留在附件CSV。</p>"
        "</body></html>"
    )
