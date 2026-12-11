"""15:30 email presentation using the shared 14:40 layout; qualification remains upstream."""
from html import escape
import csv
from pathlib import Path
from typing import Any, Mapping, Sequence
from ashare.reporting.templates.common import render_email_document

def _ratio(v:Any)->str:
    if v is None or v=="": return "—"
    try:
        n=float(v); n=n*100 if 0<=n<=1 else n
        return f"{n:.1f}%"
    except (TypeError,ValueError): return "—"

def render_email(date:str,candidates:Sequence[Mapping[str,Any]],boards:Mapping[str,Any],board_names:Mapping[str,str],main_boards:Sequence[str],out_dir:Path,candidate_csv:Path,all_csv:Path,market_context:Mapping[str,Any]|None=None,chart_builder=None)->dict[str,Any]:
    market=market_context or {}; s=market.get("summary",{}); industry=s.get("industry",{}); concept=s.get("concept",{})
    ms=market.get("collection_status",market.get("status","MISSING")); ds=market.get("data_quality_status","UNASSESSED"); sel=market.get("collection_selection",{})
    market_enabled=bool(sel.get("collect_market",False))
    aliases={"main_sh":"SH","main_sz":"SZ","chinext":"CY","star":"STAR"}; board_text=",".join(aliases.get(x,x) for x in sel.get("board_selection",[])) or "未选择"
    selection=f"个股日线={'是' if sel.get('collect_daily') else '否'}；板块={board_text}"
    cov=market.get("daily_bar_coverage",{}); coverage=f"{cov.get('covered_stocks',0)}/{cov.get('expected_stocks',0)}"+(f"（{cov.get('coverage_ratio'):.2%}）" if isinstance(cov.get("coverage_ratio"),(int,float)) else "")
    failures=[]
    for x in (market.get("failure_types",[]) or []) if market_enabled else []:
        r=x.get("coverage_ratio"); failures.append({"type":f"{x.get('type','采集异常')}｜{x.get('board','-')}","status":x.get("status","UNKNOWN"),"detail":f"覆盖 {x.get('covered_stocks',x.get('covered_sectors','-'))}/{x.get('expected_stocks',x.get('expected_sectors','-'))}"+(f"；比例 {r:.2%}" if isinstance(r,(int,float)) else "")+f"；缺失 {x.get('missing_stocks',x.get('missing_files','—'))}"})
    market_html=("<table style='width:100%;border-collapse:collapse;font-size:12px'><tr><th align='left'>类别</th><th align='right'>平均涨跌</th><th align='right'>上涨比例</th><th align='right'>平均量能</th><th align='right'>正流入比例</th></tr>"
      f"<tr><td>行业（{industry.get('sector_count','—')}个）</td><td align='right'>{escape(str(industry.get('average_change_pct','—')))}%</td><td align='right'>{escape(str(industry.get('positive_change_ratio','—')))}</td><td align='right'>{escape(str(industry.get('average_volume_change_pct','—')))}%</td><td align='right'>{escape(str(industry.get('positive_main_flow_ratio','—')))}</td></tr>"
      f"<tr><td>概念（{concept.get('sector_count','—')}个）</td><td align='right'>{escape(str(concept.get('average_change_pct','—')))}%</td><td align='right'>{escape(str(concept.get('positive_change_ratio','—')))}</td><td align='right'>{escape(str(concept.get('average_volume_change_pct','—')))}%</td><td align='right'>{escape(str(concept.get('positive_main_flow_ratio','—')))}</td></tr></table><p>市场环境：{escape(str(ms))}；{escape(selection)}；日线覆盖 {escape(coverage)}。</p>")
    images=[]; rows=[]; charted=[]
    for board in main_boards:
        group=[x for x in candidates if x["board"]==board]; rows.append(f"<h4 style='font-size:14px;margin:12px 0 5px'>{escape(str(board_names.get(board,board)))}｜{len(group)}只</h4>")
        if not group: rows.append("<p style='color:#718096'>无交集候选。</p>")
        for rec in group:
            history=boards.get(board,{}).get("history",{}).get(rec.get("full_code")); chart=Path(out_dir)/f"close_{board}_{rec['code']}.png"
            if not chart.is_file() and history is not None and chart_builder: chart=Path(chart_builder(rec,history))
            cid=f"c-{board}-{rec['code']}"
            rows.append(f"<p><b>{escape(str(rec['code']))} {escape(str(rec['name']))}</b>｜{escape(' / '.join(rec.get('types',[])))}<br>收盘 {rec.get('close','NA')}｜涨停价 {rec.get('limit_price','NA')}｜量比 {rec.get('volume_ratio','NA')}｜MA5乖离 {rec.get('ma5_deviation_pct','NA')}%</p>")
            if chart.is_file():
                rows.append(f'<img src="cid:{cid}" style="display:block;max-width:100%;height:auto;margin:6px 0 16px">')
                images.append((cid,chart.name,chart.read_bytes(),"png"))
                charted.append({**dict(rec),"_chart_path":chart})
            else: rows.append("<p style='color:#9a3412;font-size:12px'>日线图未生成。</p>")
    if not candidates: rows.append("<p>今日无股票同时满足交集条件。</p>")

    board_order=("main_sh","main_sz","chinext","star")
    board_labels={"main_sh":"沪市主板","main_sz":"深市主板","chinext":"创业板","star":"科创板"}
    grouped={b:[] for b in board_order}
    for rec in charted: grouped.setdefault(str(rec.get("board","main_sh")),[]).append(rec)
    matrix_head="".join(f"<th colspan='2' style='padding:6px;background:#294766;color:#fff;text-align:center'>{board_labels.get(b,b)}</th>" for b in board_order)
    matrix_sub="".join("<th style='padding:5px;background:#eaf0f6;text-align:left'>股票名称</th><th style='padding:5px;background:#eaf0f6;text-align:right'>评分</th>" for _ in board_order)
    matrix_rows=[]
    for idx in range(max((len(grouped.get(b,[])) for b in board_order),default=0)):
        cells=[]
        for board in board_order:
            group=grouped.get(board,[])
            rec=group[idx] if idx<len(group) else None
            cells.append(f"<td style='padding:5px;border-bottom:1px solid #e5ebf2;white-space:nowrap'>{escape(str(rec.get('name','')))}</td>" if rec else "<td></td>")
            cells.append(f"<td style='padding:5px;border-bottom:1px solid #e5ebf2;text-align:right'>{escape(str(rec.get('score_total','—')))}</td>" if rec else "<td></td>")
        matrix_rows.append("<tr>"+"".join(cells)+"</tr>")
    chart_table=(f"<table style='width:100%;border-collapse:collapse;font-size:11px;line-height:1.3'><thead><tr>{matrix_head}</tr><tr>{matrix_sub}</tr></thead><tbody>{''.join(matrix_rows)}</tbody></table>" if charted else "<p>本次没有成功生成的个股日线图。</p>")
    list_csv=Path(out_dir)/"图表股票名单.csv"
    with list_csv.open("w",encoding="utf-8-sig",newline="") as handle:
        writer=csv.writer(handle)
        writer.writerow([board_labels[b] for b in board_order])
        for idx in range(max((len(grouped.get(b,[])) for b in board_order),default=0)):
            writer.writerow([
                f"{grouped[b][idx].get('name','')}（{grouped[b][idx].get('score_total','—')}）" if idx<len(grouped.get(b,[])) else ""
                for b in board_order
            ])
    overview=[("采集范围",f"个股日线={'是' if sel.get('collect_daily') else '否'}；板块={board_text}"),("日线覆盖",coverage),("沪深主板AB形态与收盘涨停交集",f"{len(candidates)}只"),("实际附图股票",f"{len(charted)}只"),("邮件候选口径","仅列交集：A/B形态（A或B）与收盘涨停的交集；非并集")]
    sections=([("市场行情",market_html)] if market_enabled else [])+[("图表股票名单",chart_table),("交集候选与日K图","".join(rows))]
    body=render_email_document(title="A股收盘筛选",trade_date=str(date),status=str(ms) if market_enabled else "PASS",data_quality=str(ds),overview_rows=overview,sections=sections,failures=failures,footer="附件：图表股票名单.csv（四板块四列，仅实际附图股票名称与评分）、沪深主板全市场逐股筛选结果.csv、交集候选股票.csv。全市场结果与候选交集分别保留。")
    plain_lines=[
        f"A股收盘筛选｜{date}", f"数据质量状态：{ds}", selection, f"日线覆盖：{coverage}",
        f"沪深主板同时符合A/B形态且收盘涨停：{len(candidates)}只",
        "筛选口径为AB形态（A或B）与收盘涨停的交集；非并集。"
    ]
    if market_enabled:
        plain_lines.extend([
            f"市场环境数据：{ms}",
            f"行业涨跌均值：{industry.get('average_change_pct','—')}%；上涨比例：{industry.get('positive_change_ratio','—')}；量能变化：{industry.get('average_volume_change_pct','—')}%；正流入比例：{industry.get('positive_main_flow_ratio','—')}%。",
            f"概念涨跌均值：{concept.get('average_change_pct','—')}%；上涨比例：{concept.get('positive_change_ratio','—')}；量能变化：{concept.get('average_volume_change_pct','—')}%；正流入比例：{concept.get('positive_main_flow_ratio','—')}%。"
        ])
        plain_lines.extend([f"数据失败：{x.get('type')}｜{x.get('board','-')}｜{x.get('status')}｜覆盖 {x.get('covered_stocks',x.get('covered_sectors','-'))}/{x.get('expected_stocks',x.get('expected_sectors','-'))}｜行业 {x.get('industry_sector_daily_coverage','—')}｜概念 {x.get('concept_sector_daily_coverage','—')}｜成分 {x.get('membership_sector_coverage','—')}｜缺失 {x.get('missing_stocks',x.get('missing_files','—'))}" for x in market.get('failure_types',[]) or []])
    plain_lines.append(f"数据异常：{len(failures)}项。" if failures else "数据异常：本次未发现数据异常。")
    plain_lines.append(f"实际附图股票：{len(charted)}只")
    for board in board_order:
        names=[f"{x.get('name','')}（评分 {x.get('score_total','—')}）" for x in grouped.get(board,[])]
        if names: plain_lines.append(f"{board_labels[board]}：{'、'.join(names)}")
    plain="\n".join(plain_lines)
    return {"subject":f"A股收盘筛选｜沪深主板AB形态∩涨停｜{date}","plain_text":plain,"html_text":body,"inline_images":images,"attachments":[(Path(all_csv).name,Path(all_csv).read_bytes(),"csv"),(Path(candidate_csv).name,Path(candidate_csv).read_bytes(),"csv"),(list_csv.name,list_csv.read_bytes(),"csv")]}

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
