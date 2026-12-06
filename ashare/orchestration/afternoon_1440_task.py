#!/usr/bin/env python3
"""14:40 task orchestration: collect, analyze, enrich, report and notify."""
import json, os, time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
import pandas as pd
import matplotlib.pyplot as plt
from ashare.storage.paths import results_root
from ashare.analysis.data_access.daily_bars import load_daily_history_by_code
from ashare.config import load_strategy_params
from ashare.collectors.afternoon_1440 import collect_board
from ashare.analysis.afternoon_1440 import extract_intraday_features
from ashare.analysis.contracts import DataVersion, Intraday1440Input
from ashare.strategies.afternoon_1440 import evaluate_intraday_strategy
from ashare.analysis.market_context import analyze_market_context, attach_stock_context
from ashare.reporting.charts import draw_candlesticks_and_volume
from ashare.notifications.afternoon_1440 import send_email as send_afternoon_email
from ashare.reporting.afternoon_1440 import (
    save_screening_csvs as build_screening_csvs,
    write_reports as write_afternoon_reports,
)

OUT=results_root("four-board-afternoon-scan")
BJ=timezone(timedelta(hours=8))
P=load_strategy_params()
BOARDS={"main_sh":"沪市主板","main_sz":"深市主板","chinext":"创业板","star":"科创板"}
TARGET_TIME=os.getenv("TARGET_TIME","14:40")
DIAG_FIELDS=["board_name","code","name","bar_time","bar_open","bar_high","bar_low","bar_close","bar_volume",
 "session_open","session_high","session_low","session_close","today_cum_volume_to_1440","today_cum_volume_raw","intraday_volume_factor",
 "previous_day_full_volume","today_vs_previous_day_volume_multiple","previous_3day_avg_volume","yesterday_vs_previous_3day_avg_multiple","ma5","ma5_deviation_pct",
 "lower_shadow_ratio","upper_shadow_ratio","close_position","base_pass","pattern_A_pass","pattern_B_pass","final_candidate","first_failed_filter"]

def load_history(board):
    return load_daily_history_by_code(board)


def save_candidate_chart(stock, rec, trade_date, history):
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
        "close":rec["session_close"],"volume":rec["today_cum_volume_to_1440"],
    }])
    d=pd.concat([d[["date","open","high","low","close","volume"]],current],ignore_index=True)
    d=d.sort_values("date").drop_duplicates("date",keep="last").reset_index(drop=True)
    if len(d)<30:
        raise RuntimeError(f"Only {len(d)} persisted daily bars in three-month chart window")
    for window in (5,10,20,60):
        d[f"ma{window}"]=d["close"].rolling(window,min_periods=window).mean()
    folder=OUT/"charts"; folder.mkdir(parents=True,exist_ok=True)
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
    ax.axvline(len(d)-1,color="#555555",linestyle="--",linewidth=0.9,label="选股日")
    ax.set_title(f'{rec["code"]} {rec["name"]}｜近3个月日线｜选股日 {trade_date}｜形态 {"/".join(rec["types"])}')
    ax.set_ylabel("价格"); ax.grid(True,alpha=.18); ax.legend(loc="upper left",ncol=5,fontsize=8)
    volax.set_ylabel("成交量"); step=max(1,len(d)//9)
    volax.set_xticks(xs[::step]); volax.set_xticklabels([x.strftime("%m-%d") for x in d["date"].iloc[::step]],rotation=0)
    volax.grid(True,axis="y",alpha=.18)
    fig.tight_layout(); fig.savefig(path,dpi=145); plt.close(fig)
    return f"charts/{filename}"

def scan_board(board,trade_date):
    start=time.monotonic()
    collection=collect_board(board,trade_date,target_time=TARGET_TIME,max_workers=12)
    stocks=collection["stocks"]
    results=collection["results"]
    errors=collection["errors"]
    daily=load_history(board)
    valid=collection["valid_target_bars"]
    rows=[]; candidates=[]; all_stock_rows=[]
    raw=collection["raw_rows"]; parsed=collection["parsed_rows"]; bad=collection["bad_rows"]
    completed_codes=set()
    stage_names=["目标K线有效","阳线","收盘高于昨收","当日截至采集时间累计成交量/前一交易日全天成交量1.1–3.5倍","昨日成交量/此前3个交易日全天均量≤0.85","MA5乖离率0%–6%","上影线≤45%","收盘价高于当日最低价","A/B形态通过"]
    counts={k:0 for k in stage_names}; counts["股票池总数"]=len(stocks)
    reasons=defaultdict(int)
    for s,bars,_ in results:
        completed_codes.add(s["code"])
        prior_history=daily.get(s["sec_code"])
        request=Intraday1440Input(
            version=DataVersion(
                trade_date=trade_date, decision_time=TARGET_TIME,
                snapshot_version="1440", source="Tencent 5-minute bars + persisted daily bars",
                completeness_status="AVAILABLE" if prior_history is not None and not prior_history.empty else "MISSING",
                missing_sources=() if prior_history is not None and not prior_history.empty else ("prior_daily_history",),
            ),
            board=board, stock=s, intraday_bars=bars,
            prior_daily_bars=prior_history.to_dict("records") if prior_history is not None and not prior_history.empty else (),
        )
        features,data_status=extract_intraday_features(request)
        rec,reason=evaluate_intraday_strategy(features,P) if features is not None else (None,data_status)
        reasons[reason]+=1
        if rec:
            all_stock_rows.append({**rec,"screening_result":reason})
        else:
            all_stock_rows.append({"board":board,"board_name":BOARDS[board],"code":s["code"],"name":s["name"],
                "bar_time":trade_date+" "+TARGET_TIME,"data_status":reason,"strategy_status":"NOT_EVALUATED",
                "score_shape":None,"score_volume":None,"score_ma5":None,"score_candle":None,"score_price":None,
                "score_total":None,"final_candidate":False,"screening_result":reason,"first_failed_filter":reason})
        if rec:
            rows.append(rec)
            checks=[
              ("阳线",rec["session_close"]>rec["session_open"]),
              ("收盘高于昨收",rec["session_close"]>rec["yesterday_close"]),
              ("当日截至采集时间累计成交量/前一交易日全天成交量1.1–3.5倍",rec["today_vs_previous_day_volume_multiple"] is not None and P["today_vs_prevday_min"]<=rec["today_vs_previous_day_volume_multiple"]<=P["today_vs_prevday_max"]),
              ("昨日成交量/此前3个交易日全天均量≤0.85",rec["yesterday_vs_previous_3day_avg_multiple"] is not None and rec["yesterday_vs_previous_3day_avg_multiple"]<=P["yesterday_volume_ratio_max"]),
              ("MA5乖离率0%–6%",P["ma5_deviation_min"]<=rec["ma5_deviation_pct"]<=P["ma5_deviation_max"]),
              ("上影线≤45%",rec["upper_shadow_ratio"]<=P["upper_shadow_ratio_max"]),
              ("收盘价高于当日最低价",rec["session_close"]>rec["session_low"]),
              ("A/B形态通过",rec["final_candidate"])]
            alive=True
            for name,ok in checks:
                if alive and ok: counts[name]+=1
                else: alive=False
            if rec["final_candidate"]:
                try:
                    rec["chart_file"]=save_candidate_chart(s,rec,trade_date,daily.get(s["sec_code"]))
                except Exception as chart_error:
                    rec["chart_error"]=repr(chart_error)
                    rec["chart_file"]=""
                candidates.append(rec)
    # Keep API failures in the full-universe CSV; do not disguise them as strategy failures.
    for err in errors:
        code=err["code"]
        if code in completed_codes: continue
        stock=next((x for x in stocks if x["code"]==code),{})
        all_stock_rows.append({"board":board,"board_name":BOARDS[board],"code":code,"name":stock.get("name",""),
            "bar_time":trade_date+" "+TARGET_TIME,"data_status":"REQUEST_ERROR","strategy_status":"NOT_EVALUATED",
            "score_shape":None,"score_volume":None,"score_ma5":None,"score_candle":None,"score_price":None,
            "score_total":None,"final_candidate":False,"screening_result":"request_error","first_failed_filter":"request_error",
            "request_error":err["error"]})
        reasons["request_error"]+=1
    coverage=valid/max(len(stocks),1)
    # Coverage and missing-stock diagnostics do not gate the strategy candidates.
    status="DATA_AVAILABLE_WITH_WARNINGS" if errors or coverage<1.0 else "PASS"
    candidates.sort(key=lambda x:(-(x.get("score_total") or 0),
                                  -(x["today_vs_previous_day_volume_multiple"] or 0),x["code"]))
    ordered=[("股票池总数",len(stocks)),("目标K线有效",valid)]
    for k in stage_names[1:]:ordered.append((k,counts[k]))
    return {"board":board,"board_name":BOARDS[board],"universe_count":len(stocks),"valid_target_bars":valid,
      "coverage":round(coverage,4),"raw_5m_rows":raw,"parsed_5m_rows":parsed,"timestamp_parse_errors":bad,
      "request_errors":len(errors),"errors_sample":errors[:10],"collection_file":collection["collection_file"],"status":status,"candidate_count":len(candidates),
      "ab_candidate_count":sum(bool(c["pattern_A_pass"] or c["pattern_B_pass"]) for c in candidates),
      "limit_up_count":sum(bool(c["limit_up_at_target"]) for c in candidates),
      "ab_and_limit_up_overlap_count":sum(bool((c["pattern_A_pass"] or c["pattern_B_pass"]) and c["limit_up_at_target"]) for c in candidates),
      "reason_counts":dict(reasons),"filter_stages":[{"filter":k,"passed":v,"eliminated":(ordered[i-1][1]-v if i>1 else len(stocks)-v)} for i,(k,v) in enumerate(ordered)],
      "elapsed_seconds":round(time.monotonic()-start,1),"candidates":candidates,"validation_rows":rows,"all_stock_rows":all_stock_rows}

def save_screening_csvs(report):
    return build_screening_csvs(report, OUT)


def send_email(report, csv_paths):
    return send_afternoon_email(report, csv_paths, OUT)


def write_reports(report):
    return write_afternoon_reports(report, OUT)


def main():
    now=datetime.now(BJ); trade_date=os.getenv("TRADE_DATE",now.strftime("%Y-%m-%d"))
    market_context = analyze_market_context(trade_date, "1440")
    market_context_summary = {
        "status": market_context["status"],
        "snapshot_version": market_context["snapshot_version"],
        "summary": market_context["summary"],
        "missing_files": market_context.get("missing_files", []),
    }
    report={"trade_date":trade_date,"target_interval":"14:40-14:45","target_bar_end_time":TARGET_TIME,
      "market_context":market_context_summary,
      "data_source":"Tencent Finance native 5-minute K-line; daily history/universe from repository",
      "strategy_parameters":P,"boards":[]}
    for board in BOARDS:
        print(f"START {board}",flush=True)
        try: result=scan_board(board,trade_date)
        except Exception as e:
            result={"board":board,"board_name":BOARDS[board],"status":"FAILED","error":repr(e),
              "universe_count":0,"valid_target_bars":0,"coverage":0.0,"raw_5m_rows":0,"parsed_5m_rows":0,
              "timestamp_parse_errors":0,"request_errors":0,"candidate_count":0,"reason_counts":{},
              "filter_stages":[],"elapsed_seconds":0,"candidates":[],"validation_rows":[]}
        report["boards"].append(result)
        print(f"DONE {board}: status={result['status']} coverage={result['coverage']:.2%} candidates={result['candidate_count']}",flush=True)
    for board_result in report["boards"]:
        for row in board_result.get("all_stock_rows", []):
            attach_stock_context(row, market_context)
        for row in board_result.get("candidates", []):
            attach_stock_context(row, market_context)
    report["candidate_total"]=sum(x["candidate_count"] for x in report["boards"])
    report["overall_status"]="COMPLETED_WITH_DATA_WARNINGS" if (
        any(x["status"]!="PASS" for x in report["boards"]) or market_context["status"]!="PASS"
    ) else "PASS"
    report["ab_candidate_total"]=sum(x.get("ab_candidate_count",0) for x in report["boards"])
    report["limit_up_total"]=sum(x.get("limit_up_count",0) for x in report["boards"])
    report["overlap_total"]=sum(x.get("ab_and_limit_up_overlap_count",0) for x in report["boards"])
    report["selection_policy"]="仅A/B形态通过者进入正文推荐；14:40涨停只作为附加标签，不单独纳入候选；评分仅排序，不改变A/B硬条件；覆盖率只作诊断，缺失股票保留在全量CSV。"
    report["score_weights"]={"shape":30,"volume":25,"ma5_position":20,"candle_quality":15,"price_position":10}
    report["scoring_note"]="初始启发式排序分数，不是成功概率；权重与分项映射需通过历史回测校准。"
    report["csv_universe_rows"]=sum(len(b.get("all_stock_rows",[])) for b in report["boards"])
    csv_paths=save_screening_csvs(report)
    report["email_status"]="PENDING"; write_reports(report)
    if os.getenv("ASHARE_DISABLE_NOTIFICATIONS", "").lower() in {"1", "true", "yes"}:
        report["email_status"]="NOT_SENT_SIMULATION"
    else:
        try: report["email_status"]=send_email(report,csv_paths)
        except Exception as e: report["email_status"]="ERROR: "+repr(e)
    write_reports(report)
    print(json.dumps({k:v for k,v in report.items() if k!="boards"} | {"boards":[{k:v for k,v in b.items() if k!="validation_rows"} for b in report["boards"]]},ensure_ascii=False,indent=2),flush=True)
    print("CONSOLIDATED_EMAIL_STATUS="+report["email_status"],flush=True)
    if (not report["email_status"].startswith("SMTP_ACCEPTED")
            and os.getenv("ASHARE_DISABLE_NOTIFICATIONS", "").lower() not in {"1", "true", "yes"}):
        raise SystemExit("Scan report saved, but consolidated email was not accepted by SMTP")

if __name__=="__main__": main()
