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
    context = (f"市场环境数据：{market.get('status', 'MISSING')}；"
        f"行业涨幅均值 {industry.get('average_change_pct')}%、上涨比例 {industry.get('positive_change_ratio')}、"
        f"量能变化 {industry.get('average_volume_change_pct')}%、正流入比例 {industry.get('positive_main_flow_ratio')}；"
        f"概念涨幅均值 {concept.get('average_change_pct')}%、上涨比例 {concept.get('positive_change_ratio')}、"
        f"量能变化 {concept.get('average_volume_change_pct')}%、正流入比例 {concept.get('positive_main_flow_ratio')}。")
    failed_total = sum(int(item.get("failed_count", 0) or 0) for item in boards.values())
    valid_total = sum(int(item.get("valid_target_bars", 0) or 0) for item in boards.values())
    plain = [f"日期：{date}", f"实际处理板块中符合A/B形态且收盘涨停：{len(candidates)}只",
        f"本次处理板块有效目标日线：{valid_total}只；失败：{failed_total}只。",
        "筛选口径为AB形态（A或B）与收盘涨停的交集；非并集。", context]
    html = [f"<html><body><h2>A股收盘筛选｜{escape(str(date))}</h2>",
        f"<p>本次处理板块中符合A/B形态（A或B）且收盘涨停：<b>{len(candidates)}只</b>。仅列交集，不列AB或涨停单独命中者。</p>",
        f"<p>本次处理板块有效目标日线：{valid_total}只；失败：<b>{failed_total}只</b>。失败代码见附件。</p>",
        f"<p>{escape(context)}</p>"]
    images = []
    report_boards = [board for board in boards if board in board_names]
    for board in report_boards:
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
    html.append("<p>附件：本次处理板块全市场逐股筛选结果.csv、交集候选股票.csv。</p></body></html>")
    return {"subject": f"A股收盘筛选｜实际处理板块AB形态∩涨停｜{date}",
        "plain_text": "\n".join(plain), "html_text": "\n".join(html), "inline_images": images,
        "attachments": [(Path(all_csv).name, Path(all_csv).read_bytes(), "csv"),
                        (Path(candidate_csv).name, Path(candidate_csv).read_bytes(), "csv")]}

def render_markdown(report: Mapping[str, Any]) -> str:
    lines = [f"# A股收盘筛选｜{report.get('trade_date', 'UNKNOWN')}", "",
        f"- 总体状态：{report.get('overall_status', 'UNKNOWN')}",
        f"- 实际处理板块AB形态与收盘涨停交集：{report.get('candidate_count', 0)}只",
        f"- 次日竞价涨停池：{report.get('limit_up_pool_count', 0)}只",
        f"- 失败股票：{report.get('failed_count', 0)}只（明细见 failed_codes.csv）",
        f"- 市场环境状态：{report.get('market_context', {}).get('status', 'MISSING')}", "",
        "## 本次处理板块数据状态", ""]
    for board, item in report.get("board_status", {}).items():
        lines.append(
            f"- {board}：{item.get('status')}；有效目标日线 {item.get('valid_target_bars', 0)}；"
            f"失败 {item.get('failed_count', 0)}"
        )
    lines.extend(["", "## 候选股票（仅A/B形态与对应板块收盘涨停交集）", ""])
    for r in report.get("candidates", []):
        lines.append(f"- {r.get('board')} {r.get('code')} {r.get('name')}｜{' / '.join(r.get('types', []))}｜收盘 {r.get('close', 'NA')}｜涨停价 {r.get('limit_price', 'NA')}｜量比 {r.get('volume_ratio', 'NA')}｜MA5乖离 {r.get('ma5_deviation_pct', 'NA')}%")
    lines.extend(["", "## 口径说明",
        "- 策略按本次实际处理板块分别执行；各板块使用对应涨停幅度，候选为A/B形态（A或B）与收盘涨停的交集。",
        "- close_candidates.csv保留交集候选；limit_up_candidates.csv保留全部收盘涨停股供次日09:25竞价分析。",
        "- 本报告不改变策略筛选、评分或交易规则。"])
    return "\n".join(lines) + "\n"
