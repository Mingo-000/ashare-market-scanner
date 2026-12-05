#!/usr/bin/env python3
"""15:30 task orchestration over collector, analysis, reporting and notification layers."""
import json, os
from datetime import datetime, timedelta, timezone
from pathlib import Path
import pandas as pd
from ashare.storage.paths import data_root, universe_path, results_root
from ashare.collectors.market_context import MarketContextCollector
from ashare.config import load_strategy_params
from ashare.reporting.files import write_json_report
from ashare.notifications.daily_close import send_email as send_close_email
from ashare.reporting.daily_close import (
    make_chart as build_close_chart,
    save_csv as write_close_csv,
)
from ashare.analysis.daily_close import evaluate_daily_close
from ashare.analysis.market_context import analyze_market_context, attach_stock_context

OUT=results_root("four-board-daily-close")
BJ=timezone(timedelta(hours=8))
P=load_strategy_params()
BOARDS={"main_sh":"沪市主板","main_sz":"深市主板","chinext":"创业板","star":"科创板"}
MAIN=("main_sh","main_sz")

def load_board(board):
    base=data_root()/"boards"/board
    u=pd.read_csv(universe_path(board),dtype=str,encoding="utf-8-sig").fillna("")
    u=u[u.board.eq(board)].drop_duplicates("code")
    files=sorted((base/"daily").glob("*.csv"))
    if not files: raise RuntimeError(f"{board}: no daily data")
    d=pd.concat([pd.read_csv(x,dtype={"code":str},encoding="utf-8-sig") for x in files],ignore_index=True)
    d["date"]=pd.to_datetime(d["date"],errors="coerce")
    for c in ("open","high","low","close","volume"): d[c]=pd.to_numeric(d[c],errors="coerce")
    d=d.dropna(subset=["date","open","high","low","close","volume"])
    d=d.sort_values(["code","date"]).drop_duplicates(["code","date"],keep="last")
    return u,{str(k):g.reset_index(drop=True) for k,g in d.groupby("code")}

def make_chart(rec, history):
    return build_close_chart(rec, history, OUT)


def save_csv(path, rows):
    return write_close_csv(path, rows)


def send_email(date, candidates, boards, all_rows, candidate_csv, all_csv, market_context=None):
    return send_close_email(
        date, candidates, boards, all_rows, candidate_csv, all_csv,
        BOARDS, MAIN, OUT, market_context=market_context,
    )


def main():
    date=os.getenv("TRADE_DATE",datetime.now(BJ).strftime("%Y-%m-%d"))
    market_collection = MarketContextCollector().collect_snapshot("1530", trade_date=date)
    from ashare.collectors.daily import main as collect_daily_board
    history_days=int(os.getenv("HISTORY_DAYS","1"))
    daily_collection={}
    for board in BOARDS:
        print("COLLECT",board,flush=True)
        daily_collection[board]=collect_daily_board(
            board, as_of_date=date, history_days=history_days
        )
    if os.getenv("ASHARE_SIMULATION_MODE", "").lower() in {"1", "true", "yes"}:
        simulation_report={
            "trade_date":date,
            "mode":"COLLECTION_ONLY_SIMULATION",
            "market_context_collection":market_collection,
            "daily_collection":{
                board:{key:value for key,value in result.items()
                       if key not in ("errors_sample","invalid_examples")}
                for board,result in daily_collection.items()
            },
            "notification_status":"NOT_SENT_SIMULATION",
        }
        write_json_report(OUT/"daily_collection_simulation_report.json",simulation_report)
        print(json.dumps(simulation_report,ensure_ascii=False,indent=2),flush=True)
        return
    market_context = analyze_market_context(date, "1530")
    market_context_summary = {
        "status": market_context["status"],
        "snapshot_version": market_context["snapshot_version"],
        "summary": market_context["summary"],
        "missing_files": market_context.get("missing_files", []),
    }
    all_rows=[]; candidates=[]; limit_up_rows=[]; board_data={}
    for board in BOARDS:
        print("LOAD",board,flush=True)
        try:
            universe,histories=load_board(board)
            board_data[board]={"universe":len(universe),"history":histories,"status":"OK"}
            if board in MAIN:
                for _,s in universe.iterrows():
                    code=str(s["code"]); rec,reason=evaluate_daily_close(board,s.to_dict(),histories.get(code),date,P,BOARDS)
                    row={"board":board,"board_name":BOARDS[board],"code":code.split(".")[-1],"name":s["name"],"screening_result":reason}
                    if rec:
                        row.update(rec); rec["full_code"]=code
                        limit_up_rows.append(rec)
                        if rec["pattern_A"] or rec["pattern_B"]: candidates.append(rec)
                    all_rows.append(row)
        except Exception as e:
            board_data[board]={"universe":0,"history":{},"status":"FAILED","error":repr(e)}
            print("BOARD_FAILED",board,repr(e),flush=True)
    for row in all_rows:
        attach_stock_context(row, market_context)
    for row in candidates:
        attach_stock_context(row, market_context)
    for row in limit_up_rows:
        attach_stock_context(row, market_context)
    # Candidate table is strictly the intersection; no four-board candidates leak into email.
    candidate_csv=OUT/"沪深主板AB与收盘涨停交集.csv"
    all_csv=OUT/"沪深主板全市场逐股筛选结果.csv"
    save_csv(candidate_csv,candidates); save_csv(all_csv,all_rows)
    # Keep the compact candidate file for the next trading day's 09:25 auction workflow.
    save_csv(OUT/"close_candidates.csv",candidates)
    save_csv(OUT/"limit_up_candidates.csv",limit_up_rows)
    report={"trade_date":date,"selection_policy":"沪深主板；(A OR B) AND 收盘涨停；仅交集邮件候选；另存全部收盘涨停股供次日09:25竞价分析；不设置日常覆盖率门槛",
      "candidate_count":len(candidates),"limit_up_pool_count":len(limit_up_rows),"main_board_universe_rows":len(all_rows),
      "board_status":{k:{x:y for x,y in v.items() if x!="history"} for k,v in board_data.items()},
      "market_context":market_context_summary,
      "daily_collection":{board:{"verdict":result.get("verdict"),"valid_rows":result.get("valid_rows"),"persisted_valid_rows":result.get("persisted_valid_rows")} for board,result in daily_collection.items()},
      "email_status":"PENDING","candidates":[{k:v for k,v in c.items() if k!="full_code"} for c in candidates]}
    write_json_report(OUT/"four_board_daily_close_report.json",report)
    if os.getenv("ASHARE_DISABLE_NOTIFICATIONS", "").lower() in {"1", "true", "yes"}:
        report["email_status"]="NOT_SENT_SIMULATION"
    else:
        try: report["email_status"]=send_email(date,candidates,board_data,all_rows,candidate_csv,all_csv,market_context_summary)
        except Exception as e: report["email_status"]="ERROR:"+repr(e)
    write_json_report(OUT/"four_board_daily_close_report.json",report)
    print(json.dumps({k:v for k,v in report.items() if k!="candidates"}|{"candidates":report["candidates"]},ensure_ascii=False,indent=2),flush=True)
    if (not report["email_status"].startswith("SMTP_ACCEPTED")
            and os.getenv("ASHARE_DISABLE_NOTIFICATIONS", "").lower() not in {"1", "true", "yes"}):
        raise SystemExit("Email not accepted: "+report["email_status"])

if __name__=="__main__": main()
