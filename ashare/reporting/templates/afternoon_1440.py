"""Mobile-first 14:40 email presentation; presentation only, no strategy logic."""
from __future__ import annotations

from html import escape
import csv
from io import BytesIO, StringIO
from pathlib import Path
from typing import Any, Mapping, Sequence

from PIL import Image, ImageDraw, ImageFont

from ashare.reporting.templates.common import _cell_style, _table_style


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


def _display(value: Any, suffix: str = "", digits: int = 2) -> str:
    if value is None or value == "":
        return "—"
    try:
        number = float(value)
        return f"{number:.{digits}f}{suffix}"
    except (TypeError, ValueError):
        return f"{value}{suffix}"


def _ratio(value: Any) -> str:
    if value is None or value == "":
        return "—"
    try:
        number = float(value)
        if 0 <= number <= 1:
            number *= 100
        return f"{number:.1f}%"
    except (TypeError, ValueError):
        return "—"


def _cjk_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Prefer an installed CJK font so generated email images render Chinese labels."""
    for candidate in (
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    ):
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            continue
    raise RuntimeError(
        "No CJK font found. Install fonts-noto-cjk (preferred) or fonts-wqy-zenhei."
    )


def _status_zh(value: Any) -> str:
    status = str(value or "UNKNOWN").upper()
    return {"PASS": "通过", "SUCCESS": "成功", "PARTIAL": "部分完成",
            "FAIL": "失败", "FAILED": "失败", "MISSING": "缺失",
            "UNKNOWN": "未知", "NOT_COLLECTED": "未采集"}.get(status, str(value or "未知"))


def _anomaly_type_zh(value: Any) -> str:
    raw = str(value or "未分类")
    return {
        "SINA_MARKET_CONTEXT": "新浪市场环境",
        "MARKET_CONTEXT": "市场环境",
        "MARKET CONTEXT": "市场环境",
        "INDUSTRY_SECTOR_DAILY": "行业日行情",
        "CONCEPT_SECTOR_DAILY": "概念日行情",
        "SECTOR_MEMBERSHIP": "板块成分数据",
    }.get(raw.upper(), raw)


def _summary_image(report: Mapping[str, Any], *, failures: int, chart_count: int) -> bytes:
    """Chinese KPI strip; textual HTML/plain-text remains the accessible fallback."""
    width, height = 680, 150
    image = Image.new("RGB", (width, height), "#f1f5f9")
    draw = ImageDraw.Draw(image)
    title_font, value_font, label_font = _cjk_font(15), _cjk_font(27), _cjk_font(11)

    boards = report.get("boards", [])
    passed_boards = sum(1 for board in boards if str(board.get("status", "")).upper() == "PASS")
    status = str(report.get("overall_status", "UNKNOWN")).upper()
    market = report.get("market_context", {}) or {}
    market_status = str(market.get("collection_status", market.get("status", "MISSING"))).upper()
    draw.text((18, 12), f"14:40 午后筛选｜{_status_zh(status)}", fill="#263445", font=title_font)

    tiles = [
        ("板块通过", f"{passed_boards}/{len(boards)}"),
        ("候选股票", str(report.get("candidate_total", 0))),
        ("失败数量", str(failures)),
        ("图表 / 市场", f"{chart_count} / {_status_zh(market_status)}"),
    ]
    tile_width = 156
    for index, (label, value) in enumerate(tiles):
        x = 16 + index * 166
        draw.rounded_rectangle((x, 48, x + tile_width, 132), radius=10, fill="#ffffff", outline="#d9e0e7", width=1)
        draw.text((x + 12, 59), label, fill="#687789", font=label_font)
        draw.text((x + 12, 82), value[:13], fill="#172b4d", font=value_font)
    output = BytesIO()
    image.save(output, format="PNG", optimize=True)
    return output.getvalue()


def _anomaly_image(report: Mapping[str, Any]) -> bytes:
    """Render data-quality exceptions as a compact, email-safe image."""
    items = list(report.get("failure_types", []) or [])
    market = report.get("market_context", {}) or {}
    market_status = str(market.get("collection_status", market.get("status", "MISSING"))).upper()
    if market_status not in ("PASS", "SUCCESS") and not any(
        "MARKET" in str(item.get("type", "")).upper() or "SINA" in str(item.get("type", "")).upper()
        for item in items
    ):
        items.insert(0, {
            "type": "市场环境",
            "status": market_status,
            "industry_sector_daily_coverage": market.get("industry_sector_daily_coverage", "—"),
            "concept_sector_daily_coverage": market.get("concept_sector_daily_coverage", "—"),
            "membership_sector_coverage": market.get("membership_sector_coverage", "—"),
            "missing_files": market.get("missing_files", []),
        })
    width = 680
    row_height = 34
    height = 82 + max(1, len(items)) * row_height
    image = Image.new("RGB", (width, height), "#f7f8fa")
    draw = ImageDraw.Draw(image)
    title_font, header_font, body_font = _cjk_font(15), _cjk_font(10), _cjk_font(11)

    draw.text((14, 10), "数据异常明细", fill="#263445", font=title_font)
    columns = [
        ("异常项目", 14, 145),
        ("状态", 164, 76),
        ("行业覆盖", 246, 76),
        ("概念覆盖", 328, 76),
        ("成分覆盖", 410, 92),
        ("缺失文件", 508, 158),
    ]
    header_y = 39
    draw.rounded_rectangle((10, header_y - 4, width - 10, header_y + 18), radius=5, fill="#294766")
    for label, x, _ in columns:
        draw.text((x, header_y), label, fill="#ffffff", font=header_font)

    if not items:
        draw.text((14, 65), "No data anomalies detected.", fill="#526173", font=body_font)
    else:
        for index, item in enumerate(items):
            y = 65 + index * row_height
            if index % 2 == 0:
                draw.rectangle((10, y - 5, width - 10, y + 25), fill="#ffffff")
            missing = item.get("missing_files", [])
            if isinstance(missing, (list, tuple, set)):
                missing_text = ", ".join(str(value) for value in missing) or "—"
            else:
                missing_text = str(missing) if missing else "—"
            values = [
                _anomaly_type_zh(item.get("type", "未分类")),
                _status_zh(item.get("status", "UNKNOWN")),
                str(item.get("industry_sector_daily_coverage", "—")),
                str(item.get("concept_sector_daily_coverage", "—")),
                str(item.get("membership_sector_coverage", "—")),
                missing_text,
            ]
            for value, (_, x, max_width) in zip(values, columns):
                text_value = value
                while text_value and draw.textbbox((0, 0), text_value, font=body_font)[2] > max_width:
                    text_value = text_value[:-2] + "…" if len(text_value) > 2 else text_value[:-1]
                draw.text((x, y), text_value, fill="#263445", font=body_font)

    output = BytesIO()
    image.save(output, format="PNG", optimize=True)
    return output.getvalue()


def render_email(report: Mapping[str, Any], out_dir: Path, csv_paths: Sequence[Path]) -> dict[str, Any]:
    date = str(report["trade_date"])
    decision_time = str(report.get("decision_time") or "采集截止")
    total = report.get("candidate_total", 0)
    limit_total = report.get("limit_up_total", 0)
    market = report.get("market_context", {}) or {}
    summary = market.get("summary", {}) or {}
    industry = summary.get("industry", {}) or {}
    concept = summary.get("concept", {}) or {}
    data_quality_status = report.get("data_quality_status", "UNASSESSED")
    collection_selection = report.get("collection_selection", {}) or {}
    failures = int(report.get("failed_total", 0) or 0)
    collection_failures = int(report.get("collection_fail_count", 0) or 0)
    analysis_failures = int(report.get("analysis_fail_count", 0) or 0)
    chart_count = int((report.get("chart_selection") or {}).get(
        "generated_image_count",
        sum(1 for board in report.get("boards", []) for candidate in board.get("candidates", [])
            if candidate.get("chart_file")),
    ))
    market_status = market.get("collection_status", market.get("status", "MISSING"))
    market_snapshot_time = market.get("collected_at_bj") or collection_selection.get("market_context_collected_at_bj") or "未记录"
    board_rows = []
    for board in report.get("boards", []):
        board_rows.append({
            "name": board.get("board_name", board.get("board", "未知板块")),
            "coverage": board.get("coverage"),
            "candidates": board.get("candidate_count", 0),
            "fail": board.get("failed_count", 0),
            "status": board.get("status", "UNKNOWN"),
        })

    # Only chart files that exist in this run feed both the name list and chart section.
    chart_candidates = []
    seen_chart_codes = set()
    for board in report.get("boards", []):
        board_code = str(board.get("board", "")).strip()
        board_name = str(board.get("board_name", board_code or "未知板块")).strip()
        for candidate in board.get("candidates", []):
            chart = candidate.get("chart_file")
            chart_path = Path(out_dir) / chart if chart else None
            if not chart_path or not chart_path.is_file():
                continue
            code = str(candidate.get("code", "")).strip()
            name = str(candidate.get("name", "")).strip()
            identity = (board_code, code or name)
            if not identity[1] or identity in seen_chart_codes:
                continue
            seen_chart_codes.add(identity)
            chart_candidates.append({
                "board": board_code, "board_name": board_name,
                "code": code, "name": name,
                "score_total": candidate.get("score_total", "NA"),
                "chart_path": chart_path,
            })

    selection_text = (
        f"市场数据={'是' if collection_selection.get('collect_market') else '否'}；"
        f"日内数据={'是' if collection_selection.get('collect_intraday') else '否'}；"
        f"板块={report.get('board_selection', 'ALL')}；"
        f"个股5分钟K线收盘时点={report.get('target_interval', decision_time)}；"
        f"市场实时行情采集时间={market_snapshot_time}；"
        f"市场快照={collection_selection.get('market_context_version', '未记录')}"
    )
    plain = [
        f"A股时点筛选｜{date} {decision_time}",
        f"总体状态：{report.get('overall_status', 'UNKNOWN')}；数据质量：{data_quality_status}",
        f"候选 {total}只（其中时点涨停 {limit_total}只）；FAIL {failures}（采集 {collection_failures}，分析 {analysis_failures}）；图表 {chart_count}张。",
        f"市场环境：{market_status}；{selection_text}",
        "板块采集情况：",
        *[f"- {row['name']}：{row['status']}；覆盖率 {_ratio(row['coverage'])}；候选 {row['candidates']}；FAIL {row['fail']}" for row in board_rows],
        "市场行情摘要：",
        f"- 行业：平均涨跌 {_display(industry.get('average_change_pct'), '%')}；上涨比例 {_ratio(industry.get('positive_change_ratio'))}；平均量能变化 {_display(industry.get('average_volume_change_pct'), '%')}；覆盖 {industry.get('sector_count', '—')}个。",
        f"- 概念：平均涨跌 {_display(concept.get('average_change_pct'), '%')}；上涨比例 {_ratio(concept.get('positive_change_ratio'))}；平均量能变化 {_display(concept.get('average_volume_change_pct'), '%')}；覆盖 {concept.get('sector_count', '—')}个。",
        "候选仅限A/B形态通过者；涨停只作为附加标签，不单独纳入候选。",
        "评分仅用于候选排序，不代表成功概率；全市场逐股CSV保留在报告归档中，邮件仅附候选股票明细CSV。",
        "日线图截至选股日，包含OHLC、成交量及MA5/MA10/MA20/MA60。",
    ]
    plain.append(f"图表股票名单（仅含实际附图，{len(chart_candidates)}只）：")
    for board in report.get("boards", []):
        board_code = str(board.get("board", "")).strip()
        board_name = str(board.get("board_name", board_code or "未知板块")).strip()
        names = [f"{item['name']} {item['score_total']}分"
                 for item in chart_candidates if item["board"] == board_code]
        if names:
            plain.append(f"- {board_name}：" + "；".join(names))
    if market_status not in ("PASS", "SUCCESS"):
        plain.append(f"注意：市场环境数据状态为 {market_status}，本邮件不以旧快照补齐。")
    for label, section in (("行业涨幅靠前", industry), ("概念涨幅靠前", concept)):
        leaders = section.get("top_gainers", []) or []
        if leaders:
            plain.append(label + "：" + "；".join(
                f"{item.get('sector_name', item.get('sector_code', '未命名'))} {_display(item.get('value'), '%')}"
                for item in leaders[:5]
            ))
    failure_types = report.get("failure_types", []) or []
    if failure_types:
        for item in failure_types:
            plain.append(
                f"数据异常：{item.get('type')}｜{item.get('status')}｜"
                f"行业覆盖 {item.get('industry_sector_daily_coverage', '—')}｜"
                f"概念覆盖 {item.get('concept_sector_daily_coverage', '—')}｜"
                f"成分覆盖 {item.get('membership_sector_coverage', '—')}｜"
                f"缺失 {item.get('missing_files', [])}"
            )
    else:
        plain.append("数据异常：本次未发现数据异常。")

    html = [
        "<html><body style='margin:0;padding:12px;font-family:-apple-system,BlinkMacSystemFont,Arial,sans-serif;font-size:14px;line-height:1.5;color:#263445;background:#ffffff'>",
        f"<h2 style='font-size:20px;margin:0 0 4px'>A股时点筛选｜{escape(date)} {escape(decision_time)}</h2>",
        f"<p style='margin:0 0 10px;color:#64748b'>总体状态：<b>{escape(str(report.get('overall_status', 'UNKNOWN')))}</b>　数据质量：<b>{escape(str(data_quality_status))}</b></p>",
        "<img src='cid:overview-1440' alt='运行概况：板块通过数、候选数、失败数、图表数和市场状态' style='display:block;width:100%;max-width:680px;height:auto;margin:8px 0 12px'>",
        f"<p style='margin:0 0 12px'>{escape(selection_text)}<br>候选 <b>{total}只</b>（时点涨停 {limit_total}只）；FAIL <b>{failures}</b>（采集 {collection_failures}，分析 {analysis_failures}）；图表 {chart_count}张。</p>",
        "<h3 style='font-size:15px;margin:13px 0 5px;color:#294766;border-left:3px solid #4b83b5;padding-left:8px'>一、采集情况</h3>",
        f"<table style='{_table_style(compact=True)}'><thead><tr><th style='{_cell_style(header=True, compact=True)}'>板块</th><th style='{_cell_style(header=True, right=True, compact=True)}'>覆盖率</th><th style='{_cell_style(header=True, right=True, compact=True)}'>候选</th><th style='{_cell_style(header=True, right=True, compact=True)}'>失败</th></tr></thead><tbody>",
    ]
    for index, row in enumerate(board_rows):
        shade = index % 2 == 0
        html.append(
            f"<tr><td style='{_cell_style(compact=True, shade=shade)}'><b>{escape(str(row['name']))}</b><br><span style='color:#64748b;font-size:10px'>{escape(_status_zh(row['status']))}</span></td>"
            f"<td style='{_cell_style(right=True, compact=True, shade=shade)}'>{_ratio(row['coverage'])}</td>"
            f"<td style='{_cell_style(right=True, compact=True, shade=shade)}'>{row['candidates']}</td>"
            f"<td style='{_cell_style(right=True, compact=True, shade=shade)}'><span style='color:{'#b42318' if row['fail'] else '#16804a'};font-weight:600'>{row['fail']}</span></td></tr>"
        )
    html.append("</tbody></table>")

    html.extend([
        "<h3 style='font-size:15px;margin:14px 0 5px;color:#294766;border-left:3px solid #4b83b5;padding-left:8px'>二、市场行情</h3>",
        f"<p style='margin:0 0 6px'>市场环境状态：<b>{escape(str(market_status))}</b>。新浪实时行情采集时间：{escape(str(market_snapshot_time))}；个股5分钟K线收盘时点：{escape(str(report.get('target_interval', decision_time)))}。</p>",
        f"<table style='{_table_style()}'><thead><tr><th style='{_cell_style(header=True)}'>类别</th><th style='{_cell_style(header=True, right=True)}'>平均涨跌</th><th style='{_cell_style(header=True, right=True)}'>上涨比例</th><th style='{_cell_style(header=True, right=True)}'>平均量能</th></tr></thead><tbody>",
    ])
    for label, section in (("行业", industry), ("概念", concept)):
        html.append(
            f"<tr><td style='{_cell_style()}'>{label}<br><span style='font-size:11px;color:#718096'>覆盖 {section.get('sector_count', '—')}个</span></td>"
            f"<td style='{_cell_style(right=True)}'>{_display(section.get('average_change_pct'), '%')}</td>"
            f"<td style='{_cell_style(right=True)}'>{_ratio(section.get('positive_change_ratio'))}</td>"
            f"<td style='{_cell_style(right=True)}'>{_display(section.get('average_volume_change_pct'), '%')}</td></tr>"
        )
    html.append("</tbody></table>")
    if market_status not in ("PASS", "SUCCESS"):
        html.append(
            f"<p style='padding:8px;background:#fff7ed;color:#9a3412;border-radius:6px;margin:8px 0'>"
            f"市场环境数据当前为 {escape(str(market_status))}；未使用旧快照补齐，相关指标按实际可用数据展示。</p>"
        )

    for label, section in (("行业涨幅靠前", industry), ("概念涨幅靠前", concept)):
        leaders = section.get("top_gainers", []) or []
        if leaders:
            html.append(f"<h4 style='font-size:14px;margin:12px 0 4px'>{label}</h4>")
            html.append(f"<table style='{_table_style()}'><tbody>")
            for item in leaders[:5]:
                name = item.get("sector_name") or item.get("sector_code") or "未命名"
                html.append(
                    f"<tr><td style='{_cell_style()}'>{escape(str(name))}</td>"
                    f"<td style='{_cell_style(right=True)}'>{_display(item.get('value'), '%')}</td></tr>"
                )
            html.append("</tbody></table>")

    html.append(
        "<p style='margin:12px 0;color:#64748b;font-size:12px'>候选仅限A/B形态通过者；涨停只作为附加标签，不单独纳入候选。"
        "评分仅用于排序，不代表成功概率。全市场逐股筛选结果保留在现有报告归档中；邮件仅附候选股票明细CSV。</p>"
    )
    html.append("<h3 style='font-size:15px;margin:14px 0 5px;color:#294766;border-left:3px solid #4b83b5;padding-left:8px'>三、数据异常</h3>")
    html.append(
        "<img src='cid:anomalies-1440' alt='数据异常摘要' "
        "style='display:block;width:100%;max-width:680px;height:auto;margin:6px 0 12px'>"
    )

    inline_images = [
        ("overview-1440", "1440-overview.png", _summary_image(
            report, failures=failures, chart_count=chart_count
        ), "png"),
        ("anomalies-1440", "1440-data-anomalies.png", _anomaly_image(report), "png"),
    ]
    html.append(
        f"<h3 style='font-size:15px;margin:14px 0 5px;color:#294766;border-left:3px solid #4b83b5;padding-left:8px'>"
        f"四、图表股票名单（{len(chart_candidates)}只）</h3>"
    )
    board_groups = [
        (str(board.get("board", "")).strip(),
         str(board.get("board_name", board.get("board", "未知板块"))).strip())
        for board in report.get("boards", [])
    ]
    grouped_charts = {
        code: [item for item in chart_candidates if item["board"] == code]
        for code, _ in board_groups
    }
    if chart_candidates:
        html.append(f"<table style='{_table_style(compact=True)}'><thead><tr>")
        for _, board_name in board_groups:
            html.append(
                f"<th colspan='2' style='{_cell_style(header=True, compact=True)};text-align:center'>"
                f"{escape(board_name)}</th>"
            )
        html.append("</tr><tr>")
        for _ in board_groups:
            html.append(
                f"<th style='{_cell_style(header=True, compact=True)}'>股票名称</th>"
                f"<th style='{_cell_style(header=True, compact=True, right=True)}'>评分</th>"
            )
        html.append("</tr></thead><tbody>")
        row_count = max((len(items) for items in grouped_charts.values()), default=0)
        for row_index in range(row_count):
            shade = row_index % 2 == 0
            html.append("<tr>")
            for board_code, _ in board_groups:
                items = grouped_charts.get(board_code, [])
                if row_index < len(items):
                    item = items[row_index]
                    html.append(
                        f"<td style='{_cell_style(compact=True, shade=shade)}'>{escape(item['name'])}</td>"
                        f"<td style='{_cell_style(compact=True, right=True, shade=shade)}'><b>{escape(str(item['score_total']))}</b></td>"
                    )
                else:
                    html.append(
                        f"<td style='{_cell_style(compact=True, shade=shade)}'>—</td>"
                        f"<td style='{_cell_style(compact=True, right=True, shade=shade)}'>—</td>"
                    )
            html.append("</tr>")
        html.append("</tbody></table>")
    else:
        html.append("<p style='color:#718096'>本次没有实际生成并附带的个股图表。</p>")
    html.append(
        "<h3 style='font-size:15px;margin:14px 0 5px;color:#294766;border-left:3px solid #4b83b5;padding-left:8px'>"
        "五、个股图表</h3>"
    )

    for board_code, board_name in board_groups:
        board_candidates = grouped_charts.get(board_code, [])
        if not board_candidates:
            continue
        html.append(f"<h3 style='font-size:16px;margin:18px 0 6px'>{escape(board_name)}</h3>")
        for candidate in board_candidates:
            code, name = candidate["code"], candidate["name"]
            html.append(
                f"<h4 style='font-size:14px;margin:12px 0 4px'>"
                f"{escape(name)}｜评分 {escape(str(candidate['score_total']))}/100</h4>"
            )
            chart_path = candidate["chart_path"]
            cid = f"daily-{board_code}-{code}"
            html.append(
                f"<img src='cid:{cid}' alt='{escape(code)} {escape(name)} 三个月日线图' "
                "style='display:block;width:100%;max-width:820px;height:auto;margin:8px 0 20px'>"
            )
            inline_images.append((cid, chart_path.name, _optimize_inline_chart(chart_path.read_bytes()), "png"))
    html.append(
        "<p style='margin:18px 0 0;padding-top:10px;border-top:1px solid #e6eaf0;color:#718096;font-size:12px'>"
        "邮件附件：候选股票名单.csv。FAIL股票保留在全市场CSV，不进入策略筛选。</p></body></html>"
    )
    # Compact four-column CSV attachment: one board per column, stock name + score only.
    attachment_stream = StringIO(newline="")
    attachment_writer = csv.writer(attachment_stream, lineterminator="\n")
    attachment_writer.writerow([
        str(board.get("board_name", board.get("board", "未知板块")))
        for board in report.get("boards", [])
    ])
    board_candidates = [
        list(board.get("candidates", []))
        for board in report.get("boards", [])
    ]
    attachment_row_count = max((len(items) for items in board_candidates), default=0)
    for row_index in range(attachment_row_count):
        row = []
        for items in board_candidates:
            if row_index < len(items):
                item = items[row_index]
                row.append(f"{item.get('name', '')} {item.get('score_total', 'NA')}分")
            else:
                row.append("")
        attachment_writer.writerow(row)
    compact_attachment = attachment_stream.getvalue().encode("utf-8-sig")
    return {
        "subject": f"A股时点筛选｜三个月日线图｜{date}",
        "plain_text": "\n".join(plain),
        "html_text": "\n".join(html),
        "inline_images": inline_images,
        "attachments": [("候选股票名单.csv", compact_attachment, "csv")],
    }
