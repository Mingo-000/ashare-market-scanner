"""09:45 opening-collection report artifacts and email draft."""
from __future__ import annotations
import html,json
from pathlib import Path
from ashare.reporting.files import write_csv_rows
from ashare.reporting.lifecycle import save_email_draft
from ashare.reporting.templates.common import render_email_document

def build_opening_collection_report(manifest:dict,output_dir:Path,*,analysis_rows:list[dict]|None=None,market_context:dict|None=None,data_quality_status:str="UNASSESSED",failure_types:list[dict]|None=None,strategy_status:str="NOT_CONFIGURED",collection_selection:dict|None=None,overall_status:str|None=None)->tuple[dict,dict]:
    root=Path(output_dir); root.mkdir(parents=True,exist_ok=True); include_analysis=analysis_rows is not None; analysis_rows=list(analysis_rows or [])
    analysis_csv=root/"opening_0945_analysis.csv" if include_analysis else None
    if include_analysis:
        if analysis_rows: write_csv_rows(analysis_csv,analysis_rows,exclude_nested=True)
        else: analysis_csv.write_text("trade_date,signal_date,board,code,name,opening_price,opening_gap_pct,first_bar_return_pct,three_bar_return_pct,three_bar_high_pct,three_bar_low_pct,three_bar_range_pct,three_bar_volume,volume_vs_previous_day_pct,close_direction,prior_history_status,data_status,strategy_status,strategy_candidate\n",encoding="utf-8")
    market=dict(market_context or {"status":"NOT_REQUESTED","collection_status":"NOT_REQUESTED"}); failures=list(failure_types or [])
    report={"trade_date":manifest["trade_date"],"signal_date":manifest["signal_date"],"decision_time":"09:45","overall_status":overall_status or ("PASS" if int(manifest["failed_stock_count"])==0 else "PARTIAL"),"pool_count":int(manifest["pool_count"]),"complete_stock_count":int(manifest["complete_stock_count"]),"failed_stock_count":int(manifest["failed_stock_count"]),"expected_bars_per_stock":3,"saved_bar_count":int(manifest["saved_bar_count"]),"expected_intervals":manifest.get("expected_intervals",[]),"source":"Tencent m5","data_output_dir":manifest.get("output_dir"),"analysis_count":len(analysis_rows),"analysis_csv":str(analysis_csv) if analysis_csv else None,"strategy_status":strategy_status,"strategy_candidate_count":sum(bool(r.get("strategy_candidate")) for r in analysis_rows),"market_context":market,"market_collection_status":market.get("collection_status",market.get("status","NOT_REQUESTED")),"data_quality_status":data_quality_status,"failure_types":failures,"collection_selection":dict(collection_selection or {}),"email_status":"PENDING","archive_status":"PENDING"}
    (root/"opening_collection_report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    lines=["# 09:45 股票池开盘阶段分析报告","",f"- 交易日：{report['trade_date']}",f"- 股票池信号日：{report['signal_date']}",f"- 状态：{report['overall_status']}",f"- 股票池：{report['pool_count']}",f"- 完整股票：{report['complete_stock_count']}",f"- FAIL股票：{report['failed_stock_count']}",f"- 保存K线：{report['saved_bar_count']}（每只完整股票3根）",f"- 分析股票：{report['analysis_count']}",f"- 策略状态：{report['strategy_status']}（候选 {report['strategy_candidate_count']}）",f"- 数据质量：{report['data_quality_status']}",f"- 市场采集：{report['market_collection_status']}",f"- 时间区间：{', '.join(report['expected_intervals'])}","- 数据源：Tencent m5","",*[f"- 失败：{x.get('type')}｜状态 {x.get('status')}｜覆盖 {x.get('covered_count','-')}/{x.get('expected_count','-')}" for x in failures],"完整K线、分析特征和失败代码见CSV附件。"]
    (root/"report.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    plain=f"09:45股票池开盘分析｜{report['trade_date']}\n状态：{report['overall_status']}；数据质量：{report['data_quality_status']}\n信号日：{report['signal_date']}\n股票池：{report['pool_count']}只；完整：{report['complete_stock_count']}只；FAIL：{report['failed_stock_count']}只；保存K线：{report['saved_bar_count']}根；分析：{report['analysis_count']}只。\n策略状态：{report['strategy_status']}；候选：{report['strategy_candidate_count']}只。\n市场采集：{report['market_collection_status']}。\n"+"\n".join(f"数据失败：{x.get('type')}｜{x.get('status')}｜{x.get('missing_sources',x.get('missing_files',[]))}" for x in failures)+"\n完整K线、分析特征和失败代码CSV见附件。"
    intervals="、".join(report["expected_intervals"])
    table_style="width:100%;border-collapse:separate;border-spacing:0;border:1px solid #dbe4ee;border-radius:7px;overflow:hidden;margin:6px 0 12px;font-size:11px;line-height:1.35"
    head_style="padding:6px 7px;background:#294766;color:#fff;font-weight:600;text-align:left"
    cell_style="padding:6px 7px;border-bottom:1px solid #e5ebf2;color:#263445"
    collection_html=(f"<table style='{table_style}'><thead><tr><th style='{head_style}'>采集项目</th><th style='{head_style};text-align:right'>结果</th></tr></thead><tbody>"
      +f"<tr><td style='{cell_style}'>信号日</td><td style='{cell_style};text-align:right'>{html.escape(str(report['signal_date']))}</td></tr>"
      +f"<tr><td style='{cell_style}'>采集区间</td><td style='{cell_style};text-align:right'>{html.escape(intervals)}</td></tr>"
      +f"<tr><td style='{cell_style}'>数据源</td><td style='{cell_style};text-align:right'>Tencent m5</td></tr>"
      +f"<tr><td style='{cell_style}'>完整股票 / 股票池</td><td style='{cell_style};text-align:right'>{report['complete_stock_count']} / {report['pool_count']}</td></tr>"
      +f"<tr><td style='{cell_style}'>保存K线</td><td style='{cell_style};text-align:right'>{report['saved_bar_count']}（每股3根）</td></tr></tbody></table>")
    strategy_html=(f"<table style='{table_style}'><thead><tr><th style='{head_style}'>分析与策略</th><th style='{head_style};text-align:right'>结果</th></tr></thead><tbody>"
      +f"<tr><td style='{cell_style}'>策略状态</td><td style='{cell_style};text-align:right'>{html.escape(str(report['strategy_status']))}</td></tr>"
      +f"<tr><td style='{cell_style}'>策略候选</td><td style='{cell_style};text-align:right'>{report['strategy_candidate_count']}只</td></tr>"
      +f"<tr><td style='{cell_style}'>完成分析</td><td style='{cell_style};text-align:right'>{report['analysis_count']}只</td></tr></tbody></table>"
      +"<p style='margin:4px 0 8px;color:#64748b;font-size:12px'>当前策略规则尚待确认，因此不生成股票评分或买入名单；逐股开盘特征保留在分析CSV附件。</p>")
    anomaly=[{"type":x.get("type","采集异常"),"status":x.get("status","UNKNOWN"),"detail":f"覆盖 {x.get('covered_count','-')}/{x.get('expected_count','-')}；缺失 {x.get('missing_sources',x.get('missing_files','—'))}"} for x in failures]
    if report["market_collection_status"] not in ("PASS","SUCCESS","NOT_REQUESTED"): anomaly.append({"type":"市场行情","status":report["market_collection_status"],"detail":"市场环境数据未通过，未使用旧快照补齐。"})
    body=render_email_document(title="09:45 股票池开盘阶段分析",trade_date=report["trade_date"],status=report["overall_status"],data_quality=report["data_quality_status"],overview_rows=[("股票池信号日",report["signal_date"]),("股票池",f"{report['pool_count']}只"),("完整 / FAIL",f"{report['complete_stock_count']} / {report['failed_stock_count']}"),("保存K线",f"{report['saved_bar_count']}根（每股3根）"),("分析股票 / 策略候选",f"{report['analysis_count']} / {report['strategy_candidate_count']}只"),("市场采集",report["market_collection_status"])],sections=[("采集情况",collection_html),("分析与策略",strategy_html)],failures=anomaly,footer="完整K线、分析特征和失败代码见CSV附件。",subtitle="决策时点 09:45｜数据源 Tencent m5")
    attachments=[("opening_bars.csv",(root/"opening_bars.csv").read_bytes(),"csv"),("failed_codes.csv",(root/"failed_codes.csv").read_bytes(),"csv")]
    if analysis_csv is not None: attachments.append(("opening_0945_analysis.csv",analysis_csv.read_bytes(),"csv"))
    draft={"subject":f"A股09:45股票池开盘阶段分析｜{report['trade_date']}｜{report['overall_status']}","plain_text":plain,"html_text":body,"attachments":attachments}
    return report,save_email_draft(draft,root)
