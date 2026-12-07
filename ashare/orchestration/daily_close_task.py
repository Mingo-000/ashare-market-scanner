#!/usr/bin/env python3
"""15:30 task orchestration over collector, analysis, reporting and notification layers."""
import json, os
from datetime import datetime, timedelta, timezone
from pathlib import Path
import pandas as pd
from ashare.storage.paths import results_root
from ashare.analysis.data_access.daily_bars import load_board_daily_bars, load_board_universe
from ashare.config import load_strategy_params
from ashare.reporting.files import write_json_report
from ashare.reporting.lifecycle import finalize_report, archive_report, record_archive_status
from ashare.notifications.daily_close import send_email as send_close_email
from ashare.reporting.daily_close import (
    make_chart as build_close_chart,
    save_csv as write_close_csv,
    build_email_draft as build_close_email_draft,
    write_report_markdown,
)
from ashare.analysis.daily_close import analyze_daily_close
from ashare.analysis.contracts import DataVersion, DailyCloseInput
from ashare.strategies.engine import execute_strategy
from ashare.strategies.inputs import prepare_strategy_input
from ashare.strategies.outputs import to_report_payload
from ashare.analysis.market_context import analyze_market_context, attach_stock_context

OUT=results_root("four-board-daily-close")
BJ=timezone(timedelta(hours=8))
P=load_strategy_params()
BOARDS={"main_sh":"沪市主板","main_sz":"深市主板","chinext":"创业板","star":"科创板"}
MAIN=("main_sh","main_sz")

def load_board(board):
    universe=load_board_universe(board)
    daily=load_board_daily_bars(board)
    return universe,{str(k):g.reset_index(drop=True) for k,g in daily.groupby('code')}

def make_chart(rec, history):
    return build_close_chart(rec, history, OUT)


def save_csv(path, rows):
    return write_close_csv(path, rows)


def build_email_draft(date, candidates, boards, all_rows, candidate_csv, all_csv, market_context=None):
    return build_close_email_draft(
        date, candidates, boards, all_rows, candidate_csv, all_csv,
        BOARDS, MAIN, OUT, market_context=market_context,
    )

def send_email(draft):
    return send_close_email(draft)


def main():
    date=os.getenv("TRADE_DATE",datetime.now(BJ).strftime("%Y-%m-%d"))
    # Collection is executed by the five independent collection jobs.
    # This task consumes the already persisted 15:30 snapshots and daily bars.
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
                    code=str(s["code"])
                    stock=s.to_dict()
                    history=histories.get(code)
                    request=DailyCloseInput(
                        version=DataVersion(
                            trade_date=date, decision_time="15:30",
                            snapshot_version="1530", source="persisted four-board daily bars",
                            completeness_status="AVAILABLE" if history is not None and not history.empty else "MISSING",
                            missing_sources=() if history is not None and not history.empty else ("daily_history",),
                        ),
                        board=board, stock=stock,
                        daily_bars_through_decision=history.to_dict("records") if history is not None and not history.empty else (),
                    )
                    features,data_status=analyze_daily_close(request,board_names=BOARDS)
                    if features is not None:
                        strategy_input = prepare_strategy_input(
                            "daily_close", features, trade_date=date,
                            snapshot_version=request.version.snapshot_version,
                            data_status=request.version.completeness_status,
                        )
                        strategy_result = execute_strategy("daily_close", strategy_input, params=P)
                        rec = to_report_payload(strategy_result)
                        reason = strategy_result["reason"]
                    else:
                        rec,reason=None,data_status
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
      "collection_policy":"Five independent collection jobs completed before this analysis task.",
      "email_status":"PENDING","strategy_parameters":P,"candidates":[{k:v for k,v in c.items() if k!="full_code"} for c in candidates]}
    write_json_report(OUT/"four_board_daily_close_report.json",report)
    write_report_markdown(report, OUT)
    email_draft = build_email_draft(date,candidates,board_data,all_rows,candidate_csv,all_csv,market_context_summary)
    if os.getenv("ASHARE_DISABLE_NOTIFICATIONS", "").lower() in {"1", "true", "yes"}:
        report["email_status"]="NOT_SENT_SIMULATION"
    else:
        try: report["email_status"]=send_email(email_draft)
        except Exception as e: report["email_status"]="ERROR:"+repr(e)
    write_json_report(OUT/"four_board_daily_close_report.json",report)
    write_report_markdown(report, OUT)
    print(json.dumps({k:v for k,v in report.items() if k!="candidates"}|{"candidates":report["candidates"]},ensure_ascii=False,indent=2),flush=True)
    quality = finalize_report("daily_close", report, OUT, [
        "four_board_daily_close_report.json", "report.md",
        "沪深主板AB与收盘涨停交集.csv", "沪深主板全市场逐股筛选结果.csv",
        "close_candidates.csv", "limit_up_candidates.csv", "email_body.html", "email_body.txt",
    ])
    print("REPORT_QUALITY_STATUS=" + quality["status"], flush=True)
    run_id = os.getenv("ASHARE_RUN_ID") or ("local-" + date + "-" + datetime.now(BJ).strftime("%H%M%S"))
    try:
        archive = archive_report("daily_close", date, run_id, OUT)
    except Exception as archive_error:
        record_archive_status(OUT, "FAILED", repr(archive_error))
        archive = {"status": "FAILED", "error": repr(archive_error)}
    print("REPORT_ARCHIVE_STATUS=" + archive["status"], flush=True)
    if (not report["email_status"].startswith("SMTP_ACCEPTED")
            and os.getenv("ASHARE_DISABLE_NOTIFICATIONS", "").lower() not in {"1", "true", "yes"}):
        raise SystemExit("Email not accepted: "+report["email_status"])

if __name__=="__main__": main()
