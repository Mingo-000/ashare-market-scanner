"""Intraday report artifact generation; collection provenance is rendered as metadata."""

from ashare.reporting.files import write_csv_rows, write_json_report
from ashare.reporting.templates.afternoon_1440 import render_email as render_afternoon_email
from ashare.reporting.lifecycle import save_email_draft


def save_screening_csvs(report, out_dir):
    all_path=out_dir/"全市场逐股筛选结果.csv"
    candidate_path=out_dir/"候选股票名单.csv"
    all_rows=[r for b in report["boards"] for r in b.get("all_stock_rows",[])]
    candidate_rows=[
        {"board": b.get("board_name", b.get("board", "")),
         "code": c.get("code", ""), "name": c.get("name", ""),
         "score": c.get("score_total", "")}
        for b in report["boards"] for c in b.get("candidates", [])
        if c.get("final_candidate")
    ]
    write_csv_rows(
        all_path, all_rows, exclude_nested=True, list_delimiter=";",
        empty_rows=[{"message":"No screening rows"}],
    )
    write_csv_rows(
        candidate_path, candidate_rows, exclude_nested=True, list_delimiter=";",
        empty_rows=[{"board": "", "code": "", "name": "", "score": ""}],
    )
    report["csv_attachments"]={"all_market":{"file":all_path.name,"rows":len(all_rows)},
                               "candidates":{"file":candidate_path.name,"rows":len(candidate_rows)}}
    return [all_path,candidate_path]

def write_reports(report, out_dir):
    clean={k:v for k,v in report.items()}
    for b in clean["boards"]: b.pop("validation_rows",None)
    write_json_report(out_dir/"four_board_afternoon_report.json",clean)
    decision_time=str(report.get("decision_time") or "采集截止")
    md=[f"# A股四大板块时点筛选 {report['trade_date']} {decision_time}","",
        f"- 候选总数：{report['candidate_total']}",
        f"- 总体状态：{report['overall_status']}",
        f"- 数据质量：{report.get('data_quality_status', 'UNASSESSED')}",
        f"- 市场数据：{report.get('market_context', {}).get('collection_status', report.get('market_context', {}).get('status', 'MISSING'))}",
        f"- 采集范围：市场数据={'是' if report.get('collection_selection', {}).get('collect_market') else '否'}；日内数据={'是' if report.get('collection_selection', {}).get('collect_intraday') else '否'}；板块={report.get('board_selection', 'ALL')}；时间={report.get('target_interval', decision_time)}；市场版本={report.get('collection_selection', {}).get('market_context_version', '1440')}",
        f"- 邮件状态：{report.get('email_status','PENDING')}",""]
    for b in report["boards"]:
        md += [f"## {b['board_name']}","|过滤步骤|通过|本步淘汰|","|---|---:|---:|"]
        md += [f"|{x['filter']}|{x['passed']}|{x['eliminated']}|" for x in b["filter_stages"]]
        md += [f"- 覆盖率：{b['coverage']:.2%}；状态：{b['status']}；候选：{b['candidate_count']}",
                 f"- FAIL：{b.get('failed_count', 0)}（采集 {b.get('collection_fail_count', b.get('request_errors', 0))}；分析 {b.get('analysis_fail_count', 0)}）",
                 f"- 策略有效评估：{b.get('strategy_evaluated_count', 0)}；历史日线不足5日未评估：{b.get('strategy_excluded_history_count', 0)}",""]
        for c in b.get("candidates",[]):
            md += [f"### {c['code']} {c['name']}（{'/'.join(c['types'])}）",
              f"- {decision_time}价格：{c['session_close']:.2f}；MA5：{c['ma5']:.2f}；乖离率：{c['ma5_deviation_pct']:.2f}%",
              f"- 当日截至{decision_time}累计量/昨全天：{c['today_vs_previous_day_volume_multiple'] if c['today_vs_previous_day_volume_multiple'] is not None else 'NA'}；昨量/此前3日均量：{c['yesterday_vs_previous_3day_avg_multiple'] if c['yesterday_vs_previous_3day_avg_multiple'] is not None else 'NA'}",
              f"- 下影线：{c['lower_shadow_ratio']:.1%}；上影线：{c['upper_shadow_ratio']:.1%}；收盘位置：{c['close_position']:.1%}",
              f"- 初始评分：{c.get('score_total','NA')}/100（形态{c.get('score_shape','NA')}、成交量{c.get('score_volume','NA')}、MA5{c.get('score_ma5','NA')}、K线{c.get('score_candle','NA')}、价格{c.get('score_price','NA')}）",
              f"- 形态解读：{c['pattern']}",
              ("- 日线图已生成" if c.get('chart_file') else ("- 未入选图片容量配额" if c.get("chart_status") == "NOT_SELECTED_CAPACITY" else "- 日线图生成失败")),""]
    if report.get("failure_types"):
        md += ["## 数据质量失败明细"]
        for failure in report["failure_types"]:
            md.append(
                f"- {failure.get('type')}｜状态 {failure.get('status')}"
                f"｜行业覆盖 {failure.get('industry_sector_daily_coverage')}"
                f"｜概念覆盖 {failure.get('concept_sector_daily_coverage')}"
                f"｜成分覆盖 {failure.get('membership_sector_coverage')}"
                f"｜缺失 {failure.get('missing_files', [])}"
            )
        md.append("")
    md += ["## 运行与选股口径",f"- 板块选择：{report.get('board_selection', 'ALL')}",
        f"- 总体FAIL：{report.get('failed_total', 0)}（采集 {report.get('collection_fail_count', 0)}；分析 {report.get('analysis_fail_count', 0)}）",
        f"- 图片：{report.get('chart_selection', {}).get('selected_candidate_count', 0)}/{report.get('chart_selection', {}).get('selected_capacity', 40)}，最多40张，无评分门槛",
        "- 仅A/B形态通过者进入候选；目标时点涨停只作为附加标签，不单独纳入候选。","- 初始100分排序：形态30、成交量25、MA5位置20、K线质量15、价格位置10；不改变A/B硬条件。","- 覆盖率仅作质量诊断；FAIL股票保留在全市场CSV但不进入分析和候选。",f"- 当日截至{decision_time}累计成交量/前一交易日全天成交量：1.1–3.5倍","- 昨日成交量/此前3个交易日全天均量：≤0.85","- MA5乖离率：0%–6%","- 下影线比例不设比例门槛，仅要求目标时点价格高于当日最低价","- 上影线比例：≤45%","- CSV：四板块逐股截至目标时点的OHLCV及衍生指标。"]
    (out_dir/"four_board_afternoon_report.md").write_text("\n".join(md)+"\n",encoding="utf-8")



# Chart rendering belongs to reporting, never orchestration or analysis.
import pandas as pd
import matplotlib.pyplot as plt
from ashare.reporting.charts import draw_candlesticks_and_volume


def save_candidate_chart(stock, rec, trade_date, history, out_dir):
    if history is None or history.empty:
        raise RuntimeError("No persisted daily history available for candidate chart")
    d=history.copy()
    d["date"]=pd.to_datetime(d["date"],errors="coerce")
    d=d[d["date"] < pd.Timestamp(trade_date)].copy()
    cutoff=pd.Timestamp(trade_date)-pd.DateOffset(months=3)
    d=d[d["date"] >= cutoff].copy()
    current=pd.DataFrame([{
        "date":pd.Timestamp(trade_date),"open":rec["session_open"],
        "high":rec["session_high"],"low":rec["session_low"],
        "close":rec["session_close"],"volume":rec["today_cum_volume_to_cutoff"],
    }])
    d=pd.concat([d[["date","open","high","low","close","volume"]],current],ignore_index=True)
    d=d.sort_values("date").drop_duplicates("date",keep="last").reset_index(drop=True)
    if len(d)<30:
        raise RuntimeError(f"Only {len(d)} persisted daily bars in three-month chart window")
    for window in (5,10,20,60):
        d[f"ma{window}"]=d["close"].rolling(window,min_periods=window).mean()
    folder=out_dir/"charts"; folder.mkdir(parents=True,exist_ok=True)
    filename=f'{stock["board"]}_{stock["code"]}_daily_3m.png'; path=folder/filename
    fig,(ax,volax)=plt.subplots(2,1,figsize=(13,8),sharex=True,gridspec_kw={"height_ratios":[3,1]})
    xs=draw_candlesticks_and_volume(
        ax,volax,d.itertuples(index=False),
        up_color="#e60000",down_color="#00a32a",
        candle_width=0.64,volume_width=0.64,
        wick_linewidth=0.9,body_linewidth=0.9,volume_linewidth=0.9,
    )
    for n in (5,10,20,60):
        ax.plot(xs,d[f"ma{n}"],linewidth=0.9,label=f"MA{n}")
    ax.axvline(len(d)-1,color="#555555",linestyle="--",linewidth=0.9,label="Signal date")
    ax.set_title(f'{stock["code"]} | 3-month daily | signal {trade_date} | pattern {"/".join(rec["types"])}')
    ax.set_ylabel("Price"); ax.grid(True,alpha=.18); ax.legend(loc="upper left",ncol=5,fontsize=8)
    volax.set_ylabel("Volume"); step=max(1,len(d)//9)
    volax.set_xticks(xs[::step]); volax.set_xticklabels([x.strftime("%m-%d") for x in d["date"].iloc[::step]],rotation=0)
    volax.grid(True,axis="y",alpha=.18)
    fig.tight_layout(); fig.savefig(path,dpi=145); plt.close(fig)
    return f"charts/{filename}"


def build_email_draft(report, csv_paths, out_dir):
    return save_email_draft(render_afternoon_email(report, out_dir, csv_paths), out_dir)
