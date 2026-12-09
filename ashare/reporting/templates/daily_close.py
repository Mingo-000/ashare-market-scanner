"""15:30 email presentation template; candidate qualification is supplied upstream."""
from __future__ import annotations
from html import escape
from pathlib import Path
from typing import Any, Mapping, Sequence

def render_email(date: str, candidates: Sequence[Mapping[str, Any]], boards: Mapping[str, Any],
                 board_names: Mapping[str, str], main_boards: Sequence[str], out_dir: Path,
                 candidate_csv: Path, all_csv: Path, market_context: Mapping[str, Any] | None = None,
                 chart_builder=None) -> dict[str, Any]:
    market = market_context or {}
    summary = market.get("summary", {})
    industry, concept = summary.get("industry", {}), summary.get("concept", {})
    context = (f"市场环境数据：{market.get('collection_status', market.get('status', 'MISSING'))}；"
        f"行业涨幅均值 {industry.get('average_change_pct')}%、上涨比例 {industry.get('positive_change_ratio')}、"
        f"量能变化 {industry.get('average_volume_change_pct')}%、正流入比例 {industry.get('positive_main_flow_ratio')}；"
        f"概念涨幅均值 {concept.get('average_change_pct')}%、上涨比例 {concept.get('positive_change_ratio')}、"
        f"量能变化 {concept.get('average_volume_change_pct')}%、正流入比例 {concept.get('positive_main_flow_ratio')}。")
    data_status = market.get("data_quality_status", "UNASSESSED")
    selection = market.get("collection_selection", {})
    selected_boards = selection.get("board_selection", [])
    board_aliases = {"main_sh": "SH", "main_sz": "SZ", "chinext": "CY", "star": "STAR"}
    selected_board_text = ",".join(board_aliases.get(item, item) for item in selected_boards)
    selection_text = (
        f"采集范围：市场数据={'是' if selection.get('collect_market') else '否'}；"
        f"个股日线={'是' if selection.get('collect_daily') else '否'}；"
        f"板块={selected_board_text if selected_board_text else '未选择'}。"
    )
    coverage = market.get("daily_bar_coverage", {})
    coverage_text = (
        f"日线覆盖：{coverage.get('covered_stocks', 0)}/{coverage.get('expected_stocks', 0)}"
        + (f"（{coverage.get('coverage_ratio'):.2%}）" if isinstance(coverage.get("coverage_ratio"), (int, float)) else "")
    )
    failures = market.get("failure_types", [])
    failure_lines = [
        f"失败类型：{item.get('type')}｜板块：{item.get('board', '-')}"
        f"｜状态：{item.get('status')}｜覆盖：{item.get('covered_stocks', item.get('covered_sectors', '-'))}/{item.get('expected_stocks', item.get('expected_sectors', '-'))}"
        + (f"｜比例：{item.get('coverage_ratio'):.2%}" if isinstance(item.get("coverage_ratio"), (int, float)) else "")
        + (f"｜行业覆盖：{item.get('industry_sector_daily_coverage'):.2%}" if isinstance(item.get("industry_sector_daily_coverage"), (int, float)) else "")
        + (f"｜概念覆盖：{item.get('concept_sector_daily_coverage'):.2%}" if isinstance(item.get("concept_sector_daily_coverage"), (int, float)) else "")
        + (f"｜成分覆盖：{item.get('membership_sector_coverage'):.2%}" if isinstance(item.get("membership_sector_coverage"), (int, float)) else "")
        for item in failures
    ]
    plain = [f"日期：{date}", f"数据质量状态：{data_status}", selection_text, coverage_text,
        f"沪深主板同时符合A/B形态且收盘涨停：{len(candidates)}只",
        "筛选口径为AB形态（A或B）与收盘涨停的交集；非并集。", context,
        *failure_lines]
    html = [f"<html><body><h2>A股收盘筛选｜{escape(str(date))}</h2>",
        f"<p><b>数据质量状态：{escape(str(data_status))}</b>｜{escape(selection_text)}｜{escape(coverage_text)}</p>",
        f"<p>沪深主板同时符合A/B形态（A或B）且收盘涨停：<b>{len(candidates)}只</b>。仅列交集，不列AB或涨停单独命中者。</p>",
        f"<p>{escape(context)}</p>"]
    if failures:
        html.append("<h3>采集失败明细</h3><ul>")
        for item in failures:
            ratio_text = (
                f"｜比例 {item.get('coverage_ratio'):.2%}"
                if isinstance(item.get("coverage_ratio"), (int, float))
                else "｜比例 NA"
            )
            sector_coverage = (
                f"｜行业 {item.get('industry_sector_daily_coverage'):.2%}"
                if isinstance(item.get("industry_sector_daily_coverage"), (int, float)) else ""
            )
            concept_coverage = (
                f"｜概念 {item.get('concept_sector_daily_coverage'):.2%}"
                if isinstance(item.get("concept_sector_daily_coverage"), (int, float)) else ""
            )
            membership_coverage = (
                f"｜成分 {item.get('membership_sector_coverage'):.2%}"
                if isinstance(item.get("membership_sector_coverage"), (int, float)) else ""
            )
            html.append("<li>" + escape(
                f"{item.get('type')}｜{item.get('board', '-')}"
                f"｜状态 {item.get('status')}｜覆盖 {item.get('covered_stocks', item.get('covered_sectors', '-'))}/{item.get('expected_stocks', item.get('expected_sectors', '-'))}"
                + ratio_text + sector_coverage + concept_coverage + membership_coverage + f"｜缺失 {item.get('missing_stocks', '-')}"
            ) + "</li>")
        html.append("</ul>")
    images = []
    for board in main_boards:
        group = [x for x in candidates if x["board"] == board]
        html.append(f"<h3>{escape(str(board_names[board]))}｜{len(group)}只</h3>")
        for rec in group:
            history = boards.get(board, {}).get("history", {}).get(rec.get("full_code"))
            chart = Path(out_dir) / f"close_{board}_{rec['code']}.png"
            if not chart.is_file() and history is not None and chart_builder:
                chart = Path(chart_builder(rec, history))
            cid = f"c-{board}-{rec['code']}"
            html.append(f"<h4>{escape(str(rec['code']))} {escape(str(rec['name']))}｜{escape(' / '.join(rec['types']))}</h4>")
            html.append(f"<p>收盘 {rec['close']:.2f}｜涨停价 {rec['limit_price']:.2f}｜量比 {rec['volume_ratio']:.2f}｜MA5乖离 {rec['ma5_deviation_pct']:.2f}%</p>")
            if chart.is_file():
                html.append(f'<img src="cid:{cid}" style="max-width:100%;height:auto">')
                images.append((cid, chart.name, chart.read_bytes(), "png"))
            else:
                html.append("<p>日线图未生成。</p>")
    if not candidates: html.append("<p>今日无股票同时满足交集条件。</p>")
    html.append("<p>附件：沪深主板全市场逐股筛选结果.csv、交集候选股票.csv。</p></body></html>")
    return {"subject": f"A股收盘筛选｜沪深主板AB形态∩涨停｜{date}",
        "plain_text": "\n".join(plain), "html_text": "\n".join(html), "inline_images": images,
        "attachments": [(Path(all_csv).name, Path(all_csv).read_bytes(), "csv"),
                        (Path(candidate_csv).name, Path(candidate_csv).read_bytes(), "csv")]}

def render_markdown(report: Mapping[str, Any]) -> str:
    selection = report.get("collection_selection", {})
    board_aliases = {"main_sh": "SH", "main_sz": "SZ", "chinext": "CY", "star": "STAR"}
    selected_board_text = ",".join(
        board_aliases.get(item, item) for item in selection.get("board_selection", [])
    ) or "未选择"
    selection_line = (
        f"- 采集范围：市场数据={'是' if selection.get('collect_market') else '否'}；"
        f"个股日线={'是' if selection.get('collect_daily') else '否'}；板块={selected_board_text}"
    )
    lines = [f"# A股收盘筛选｜{report.get('trade_date', 'UNKNOWN')}", "",
        f"- 数据质量状态：{report.get('data_quality_status', 'UNASSESSED')}",
        selection_line,
        f"- 沪深主板AB形态与收盘涨停交集：{report.get('candidate_count', 0)}只",
        f"- 次日竞价涨停池：{report.get('limit_up_pool_count', 0)}只",
        f"- 市场环境状态：{report.get('market_context', {}).get('collection_status', report.get('market_context', {}).get('status', 'MISSING'))}",
        f"- 日线覆盖：{report.get('daily_bar_coverage', {}).get('covered_stocks', 0)}/{report.get('daily_bar_coverage', {}).get('expected_stocks', 0)}"
        + (f"（{report.get('daily_bar_coverage', {}).get('coverage_ratio'):.2%}）" if isinstance(report.get('daily_bar_coverage', {}).get('coverage_ratio'), (int, float)) else ""),
        "", "## 采集失败明细", ""]
    for failure in report.get("failure_types", []):
        covered=failure.get("covered_stocks", failure.get("covered_sectors", "-"))
        expected=failure.get("expected_stocks", failure.get("expected_sectors", "-"))
        ratio=failure.get("coverage_ratio")
        ratio_text=f"｜比例 {ratio:.2%}" if isinstance(ratio,(int,float)) else ""
        industry_ratio = failure.get("industry_sector_daily_coverage")
        concept_ratio = failure.get("concept_sector_daily_coverage")
        membership_ratio = failure.get("membership_sector_coverage")
        detail = (
            (f"｜行业 {industry_ratio:.2%}" if isinstance(industry_ratio, (int, float)) else "")
            + (f"｜概念 {concept_ratio:.2%}" if isinstance(concept_ratio, (int, float)) else "")
            + (f"｜成分 {membership_ratio:.2%}" if isinstance(membership_ratio, (int, float)) else "")
        )
        lines.append(f"- {failure.get('type')}｜{failure.get('board', '-')}｜{failure.get('status')}｜覆盖 {covered}/{expected}{ratio_text}{detail}")
    lines.extend(["", "## 候选股票（仅A/B形态与收盘涨停交集）", ""])
    for r in report.get("candidates", []):
        lines.append(f"- {r.get('board')} {r.get('code')} {r.get('name')}｜{' / '.join(r.get('types', []))}｜收盘 {r.get('close', 'NA')}｜涨停价 {r.get('limit_price', 'NA')}｜量比 {r.get('volume_ratio', 'NA')}｜MA5乖离 {r.get('ma5_deviation_pct', 'NA')}%")
    lines.extend(["", "## 口径说明",
        "- 邮件候选严格为沪深主板既有A/B（A或B）与收盘涨停的交集，不是并集。",
        "- close_candidates.csv保留交集候选；limit_up_candidates.csv保留全部收盘涨停股供次日09:25竞价分析。",
        "- 本报告不改变策略筛选、评分或交易规则。"])
    return "\n".join(lines) + "\n"
