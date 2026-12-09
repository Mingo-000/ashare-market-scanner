"""Intraday email presentation template; no strategy or candidate qualification."""
from __future__ import annotations
from html import escape
from io import BytesIO

from PIL import Image
from pathlib import Path
from typing import Any, Mapping, Sequence

def _optimize_inline_chart(payload: bytes, *, max_width: int = 1400, colors: int = 128) -> bytes:
    """Reduce inline email chart size while preserving the original archived PNG."""
    with Image.open(BytesIO(payload)) as source:
        image = source.convert("RGB")
        if image.width > max_width:
            height = max(1, round(image.height * max_width / image.width))
            image = image.resize((max_width, height), Image.Resampling.LANCZOS)
        image = image.quantize(colors=colors, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE)
        output = BytesIO()
        image.save(output, format="PNG", optimize=True)
        return output.getvalue()


def render_email(report: Mapping[str, Any], out_dir: Path, csv_paths: Sequence[Path]) -> dict[str, Any]:
    date = str(report["trade_date"])
    decision_time = str(report.get("decision_time") or "采集截止")
    total = report["candidate_total"]
    limit_total = report.get("limit_up_total", 0)
    market = report.get("market_context", {})
    summary = market.get("summary", {})
    industry, concept = summary.get("industry", {}), summary.get("concept", {})
    market_text = (f"市场环境数据：{market.get('collection_status', market.get('status', 'MISSING'))}；"
        f"行业涨幅均值 {industry.get('average_change_pct')}%；上涨比例 {industry.get('positive_change_ratio')}；"
        f"量能变化 {industry.get('average_volume_change_pct')}%；正流入比例 {industry.get('positive_main_flow_ratio')}；"
        f"概念涨幅均值 {concept.get('average_change_pct')}%；上涨比例 {concept.get('positive_change_ratio')}；"
        f"量能变化 {concept.get('average_volume_change_pct')}%；正流入比例 {concept.get('positive_main_flow_ratio')}。")
    data_quality_status = report.get("data_quality_status", "UNASSESSED")
    collection_selection = report.get("collection_selection", {})
    selection_text = (
        f"市场数据={'是' if collection_selection.get('collect_market') else '否'}；"
        f"日内数据={'是' if collection_selection.get('collect_intraday') else '否'}；"
        f"板块={report.get('board_selection', 'ALL')}；时间={report.get('target_interval', decision_time)}；市场版本={collection_selection.get('market_context_version', '1440')}"
    )
    failures = int(report.get("failed_total", 0))
    collection_failures = int(report.get("collection_fail_count", 0))
    analysis_failures = int(report.get("analysis_fail_count", 0))
    chart_count = int((report.get("chart_selection") or {}).get("generated_image_count",
        sum(1 for b in report.get("boards", []) for c in b.get("candidates", []) if c.get("chart_file"))))
    board_fail_lines = [f"{b.get('board_name', b.get('board'))} FAIL {b.get('failed_count', 0)}（采集 {b.get('collection_fail_count', b.get('request_errors', 0))}；分析 {b.get('analysis_fail_count', 0)}）" for b in report.get("boards", [])]
    plain = [f"A股时点筛选日期：{date} {decision_time}", f"总体状态：{report.get('overall_status')}；数据质量：{data_quality_status}", selection_text,
        f"AB形态候选：{total}只；其中{decision_time}时点涨停：{limit_total}只。",
        f"FAIL：{failures}（采集 {collection_failures}；分析 {analysis_failures}）；图片 {chart_count}张（容量上限40，无评分门槛）。",
        *board_fail_lines,
        *[f"数据失败：{item.get('type')}｜状态 {item.get('status')}｜行业覆盖 {item.get('industry_sector_daily_coverage')}｜概念覆盖 {item.get('concept_sector_daily_coverage')}｜成分覆盖 {item.get('membership_sector_coverage')}｜缺失 {item.get('missing_files', [])}" for item in report.get("failure_types", [])],
        market_text, "候选仅限A/B形态通过的股票；涨停只作为附加标签，不单独纳入候选。",
        "初始100分评分仅用于候选排序，不代表成功概率；权重：形态30、成交量25、MA5位置20、K线质量15、价格位置10。",
        "全市场逐股筛选CSV保留在现有报告归档中；邮件仅附候选股票明细CSV。",
        "日线图截至选股日，包含OHLC、成交量及MA5/MA10/MA20/MA60。"]
    html = ["<html><body style='font-family:-apple-system,BlinkMacSystemFont,Arial,sans-serif;font-size:14px;line-height:1.5'>",
        f"<h2>A股时点筛选｜{escape(date)} {escape(decision_time)}</h2>",
        f"<p>总体状态：<b>{escape(str(report.get('overall_status')))}</b>；数据质量：<b>{escape(str(data_quality_status))}</b></p>",
        f"<p>{escape(selection_text)}</p>",
        f"<p>AB形态候选：<b>{total}只</b>；其中{escape(decision_time)}时点涨停：{limit_total}只。涨停只作为附加标签，不单独纳入候选。</p>",
        f"<p>FAIL：{failures}（采集 {collection_failures}；分析 {analysis_failures}）；图片 {chart_count}张（最多40张，无评分门槛）。</p>",
        f"<p>{escape(market_text)}</p>",
        "<p>全市场逐股筛选结果保留在现有报告归档中；邮件仅附候选股票明细CSV。</p>",
        "<p>图表为日K线（OHLC），含成交量、MA5/MA10/MA20/MA60；最右侧虚线为选股日，图表不包含选股日之后的数据。</p>"]
    if report.get("failure_types"):
        html.append("<h3>数据质量失败明细</h3><ul>")
        for item in report["failure_types"]:
            html.append("<li>" + escape(
                f"{item.get('type')}｜状态 {item.get('status')}"
                f"｜行业覆盖 {item.get('industry_sector_daily_coverage', 'NA')}"
                f"｜概念覆盖 {item.get('concept_sector_daily_coverage', 'NA')}"
                f"｜成分覆盖 {item.get('membership_sector_coverage', 'NA')}"
                f"｜缺失 {item.get('missing_files', [])}"
            ) + "</li>")
        html.append("</ul>")
    inline_images = []
    for board in report["boards"]:
        html.append(f"<h3>{escape(str(board['board_name']))}｜合并{board['candidate_count']}只（AB {board.get('ab_candidate_count', 0)}；涨停 {board.get('limit_up_count', 0)}）｜FAIL {board.get('failed_count', 0)}（采集 {board.get('collection_fail_count', board.get('request_errors', 0))}；分析 {board.get('analysis_fail_count', 0)}）</h3>")
        if not board.get("candidates"):
            html.append("<p>无候选股。</p>")
            continue
        for c in board["candidates"]:
            code, name = str(c["code"]), str(c["name"])
            html.append(f"<h4>{escape(code)} {escape(name)}｜{escape('/'.join(c['types']))}｜评分 {c.get('score_total', 'NA')}/100</h4>")
            html.append(f"<p>形态 {c.get('score_shape', 'NA')}/30｜成交量 {c.get('score_volume', 'NA')}/25｜MA5位置 {c.get('score_ma5', 'NA')}/20｜K线质量 {c.get('score_candle', 'NA')}/15｜价格位置 {c.get('score_price', 'NA')}/10</p>")
            score = c.get("score_total")
            chart = c.get("chart_file")
            path = Path(out_dir) / chart if chart else None
            if path and path.is_file():
                cid = f"daily-{board['board']}-{code}"
                html.append(f"<img src='cid:{cid}' alt='{escape(code)} {escape(name)} 三个月日线图' style='display:block;width:100%;max-width:820px;height:auto;margin:8px 0 22px'>")
                inline_images.append((cid, path.name, _optimize_inline_chart(path.read_bytes()), "png"))
            elif c.get("chart_status") == "NOT_SELECTED_CAPACITY":
                html.append("<p>未入选图片容量配额，候选资格和明细不受影响。</p>")
            else:
                html.append(f"<p>日线图生成失败：{escape(str(c.get('chart_error', '未生成图表')))}</p>")
    html.append("<p>邮件附件：候选股票明细.csv。FAIL股票保留在全市场CSV，不进入策略筛选。</p></body></html>")
    email_csv_paths = [Path(p) for p in csv_paths if Path(p).name == "候选股票明细.csv"]
    return {"subject": f"A股时点筛选｜三个月日线图｜{date}", "plain_text": "\n".join(plain),
        "html_text": "\n".join(html), "inline_images": inline_images,
        "attachments": [(p.name, p.read_bytes(), "csv") for p in email_csv_paths]}
