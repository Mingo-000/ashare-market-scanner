#!/usr/bin/env python3
"""15:30 task orchestration over collector, analysis, reporting and notification layers."""
import json, os
from datetime import datetime, timedelta, timezone
import pandas as pd
from ashare.storage.paths import data_root, results_root, universe_data_root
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
from ashare.orchestration.board_selection import parse_board_selection
from ashare.orchestration.run_receipts import current_run_identity, verify_collection_receipt, verify_market_context_receipt

OUT=results_root("four-board-daily-close")
BJ=timezone(timedelta(hours=8))
P=load_strategy_params()
BOARDS={"main_sh":"沪市主板","main_sz":"深市主板","chinext":"创业板","star":"科创板"}
MAIN=("main_sh","main_sz")

def load_board(board, trade_date):
    """Load whatever valid rows exist; missing symbols are a reportable partial state."""
    universe=load_board_universe(board)
    daily=load_board_daily_bars(board, end_date=trade_date)
    if universe.empty:
        raise RuntimeError(f"{board}: stock universe is empty")
    if daily.empty:
        raise RuntimeError(f"{board}: no persisted daily bars through {trade_date}")
    daily = daily.copy()
    daily["date"] = pd.to_datetime(daily["date"], errors="coerce")
    daily = daily[daily["date"].notna() & (daily["date"] <= pd.Timestamp(trade_date))]
    grouped = {str(k):g.sort_values("date").reset_index(drop=True) for k,g in daily.groupby("code")}
    expected_codes = set(universe["code"].astype(str).str.strip())
    missing_codes = sorted(expected_codes - set(grouped))
    stale_codes = sorted(
        code for code in expected_codes.intersection(grouped)
        if grouped[code]["date"].max().strftime("%Y-%m-%d") != trade_date
    )
    return universe,grouped,{"missing_codes":missing_codes,"stale_codes":stale_codes,
        "covered_stocks":len(expected_codes)-len(missing_codes)-len(stale_codes),
        "expected_stocks":len(expected_codes),
        "coverage_ratio":round((len(expected_codes)-len(missing_codes)-len(stale_codes))/max(len(expected_codes),1),6)}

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
    raw_trade_date = os.getenv("TRADE_DATE", "").strip()
    if raw_trade_date:
        date = raw_trade_date
    else:
        manifest_path = universe_data_root() / "universe" / "current_manifest.json"
        if not manifest_path.is_file():
            raise RuntimeError("TRADE_DATE is unset and current universe manifest is unavailable")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        date = str(manifest.get("as_of_date") or "")
        if not date:
            raise RuntimeError("Current universe manifest has no as_of_date")
    identity = current_run_identity()
    run_id = identity["run_id"]
    run_attempt = identity["run_attempt"]
    collect_market=os.getenv("COLLECT_MARKET","false").strip().lower() in {"1","true","yes","on"}
    collect_daily=os.getenv("COLLECT_DAILY","true").strip().lower() in {"1","true","yes","on"}
    selected_boards=list(parse_board_selection(os.getenv("BOARD_SELECTION","ALL")))
    suspension_exclusions_path = universe_data_root() / "universe" / "suspension_exclusions.json"
    suspension_exclusions = (
        json.loads(suspension_exclusions_path.read_text(encoding="utf-8"))
        if suspension_exclusions_path.is_file()
        else {"trade_date": date, "excluded_count": 0, "excluded_by_board": {}}
    )

    market_receipt = (
        verify_market_context_receipt("daily_close", date, "1530")
        if collect_market else {"verification_status": "NOT_REQUESTED", "status": "NOT_REQUESTED"}
    )
    market_receipt_valid = collect_market and market_receipt.get("verification_status") == "VERIFIED"
    if market_receipt_valid:
        try:
            market_context = analyze_market_context(date, "1530")
            market_status = str(market_context.get("status", "MISSING"))
        except Exception as exc:
            market_context={"trade_date":date,"snapshot_version":"1530","status":"FAILED",
                "missing_files":[],"summary":{"status":"FAILED","error":repr(exc)},"stock_context":{}}
            market_status="FAILED"
    elif collect_market:
        market_context={"trade_date":date,"snapshot_version":"1530","status":"FAIL",
            "missing_files":["current_run_market_receipt_invalid"],"summary":{"status":"FAIL",
            "collection_verification":market_receipt.get("verification_status")},"stock_context":{}}
        market_status="FAIL"
    else:
        market_context={"trade_date":date,"snapshot_version":"1530","status":"NOT_REQUESTED",
            "missing_files":[],"summary":{"status":"NOT_REQUESTED"},"stock_context":{}}
        market_status="NOT_REQUESTED"

    market_collection_status = (
        "NOT_REQUESTED" if not collect_market
        else (market_receipt.get("status") if market_receipt_valid else "FAIL")
    )
    if collect_market and market_collection_status != "PASS":
        market_status = "FAIL"
        market_context["status"] = "FAIL"
        market_context["collection_verification"] = market_receipt.get("verification_status")
    market_context_summary = {
        "status": market_status,
        "collection_status": market_collection_status,
        "snapshot_version": market_context.get("snapshot_version"),
        "summary": market_context.get("summary", {}),
        "missing_files": market_context.get("missing_files", []),
    }

    all_rows=[]; candidates=[]; limit_up_rows=[]; board_data={}
    for board in BOARDS:
        if not collect_daily or board not in selected_boards:
            board_data[board]={"status":"NOT_REQUESTED","universe":0,"history_count":0,
                "expected_stocks":0,"covered_stocks":0,"coverage":None}
            continue
        print("VERIFY_COLLECTION",board,flush=True)
        board_receipt = verify_collection_receipt("daily_close", date, "daily_bars_" + board)
        receipt_details = (board_receipt.get("receipt") or {}).get("details") or {}
        expected_snapshot = data_root() / "boards" / board / "daily" / (date + ".csv")
        expected_report = results_root("board-daily-collection") / (board + "_tencent_report.json")
        receipt_paths_match = (
            str(receipt_details.get("snapshot_path") or "") == str(expected_snapshot)
            and str(receipt_details.get("report_path") or "") == str(expected_report)
        )
        receipt_valid = board_receipt.get("verification_status") == "VERIFIED" and receipt_paths_match
        if board_receipt.get("verification_status") == "VERIFIED" and not receipt_paths_match:
            board_receipt = {**board_receipt, "verification_status": "DAILY_SNAPSHOT_PATH_MISMATCH", "status": "FAIL"}
        collection_status = board_receipt.get("status") if receipt_valid else "FAIL"
        if not receipt_valid:
            try:
                expected_universe = load_board_universe(board)
                expected_count = len(expected_universe)
            except Exception:
                expected_count = 0
            board_data[board]={"universe":expected_count,"history":{},
                "history_count":0,"status":"FAIL","collection_status":"FAIL",
                "collection_verification":board_receipt.get("verification_status"),
                "expected_stocks":expected_count,"covered_stocks":0,
                "coverage":0.0,"missing_stock_count":expected_count,
                "missing_codes":[],"stale_codes":[]}
            print("BOARD_COLLECTION_FAIL",board,board_receipt.get("verification_status"),flush=True)
            continue
        try:
            universe,histories,coverage=load_board(board,date)
            board_status="OK" if not coverage["missing_codes"] and not coverage["stale_codes"] else "PARTIAL"
            board_data[board]={"universe":len(universe),"history":histories,
                "history_count":len(histories),"status":board_status,
                "collection_status":collection_status,
                "collection_verification":board_receipt.get("verification_status"),**coverage}
            if board_status=="PARTIAL":
                print("BOARD_PARTIAL",board,
                    "missing",len(coverage["missing_codes"]),
                    "stale",len(coverage["stale_codes"]),flush=True)
            # Existing formal strategy eligibility remains limited to SH/SZ main boards.
            if board in MAIN:
                for _,s in universe.iterrows():
                    code=str(s["code"])
                    stock=s.to_dict()
                    history=histories.get(code)
                    request=DailyCloseInput(
                        version=DataVersion(
                            trade_date=date, decision_time="15:30",
                            snapshot_version="1530", source="persisted four-board daily bars",
                            completeness_status="AVAILABLE" if history is not None and not history.empty
                                and history["date"].max().strftime("%Y-%m-%d")==date else "MISSING",
                            missing_sources=() if history is not None and not history.empty
                                and history["date"].max().strftime("%Y-%m-%d")==date else ("daily_history",),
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
                    row={"board":board,"board_name":BOARDS[board],"code":code.split(".")[-1],
                        "name":s["name"],"screening_result":reason}
                    if rec:
                        row.update(rec); rec["full_code"]=code
                        limit_up_rows.append(rec)
                        if rec["pattern_A"] or rec["pattern_B"]: candidates.append(rec)
                    all_rows.append(row)
        except Exception as exc:
            try:
                expected_count=len(load_board_universe(board))
            except Exception:
                expected_count=0
            board_data[board]={"universe":expected_count,"history":{},"history_count":0,
                "status":"FAILED","error":repr(exc),"expected_stocks":expected_count,
                "covered_stocks":0,"coverage_ratio":0.0,
                "missing_codes":[],"stale_codes":[]}
            print("BOARD_FAILED",board,repr(exc),flush=True)

    for row in all_rows:
        attach_stock_context(row, market_context)
    for row in candidates:
        attach_stock_context(row, market_context)
    for row in limit_up_rows:
        attach_stock_context(row, market_context)

    candidate_csv=OUT/"沪深主板AB与收盘涨停交集.csv"
    all_csv=OUT/"沪深主板全市场逐股筛选结果.csv"
    save_csv(candidate_csv,candidates); save_csv(all_csv,all_rows)
    save_csv(OUT/"close_candidates.csv",candidates)
    save_csv(OUT/"limit_up_candidates.csv",limit_up_rows)

    selected_board_status={k:v for k,v in board_data.items() if v.get("status")!="NOT_REQUESTED"}
    failed_boards={k:v for k,v in selected_board_status.items() if v.get("status")!="OK"}
    market_failed=collect_market and (market_collection_status != "PASS" or market_status not in {"AVAILABLE","PASS"})
    board_expected=sum(int(v.get("expected_stocks",0) or 0) for v in selected_board_status.values())
    board_covered=sum(int(v.get("covered_stocks",0) or 0) for v in selected_board_status.values())
    board_coverage=round(board_covered/board_expected,6) if board_expected else None
    failure_types=[]
    if market_failed:
        market_failure_start=len(failure_types)
        market_summary=market_context_summary.get("summary",{})
        member_coverage=market_summary.get("membership_sector_coverage")
        missing_text=" ".join(str(item).lower() for item in market_context_summary.get("missing_files",[]))
        quote_missing="sector_daily:" in missing_text
        members_missing=any(token in missing_text for token in ("sector_master:","members:"))
        sector_failures_added=0
        for sector_type in ("industry","concept"):
            expected_sectors=int(market_summary.get(f"{sector_type}_expected_sector_count",0) or 0)
            covered_sectors=int(market_summary.get(f"{sector_type}_collected_sector_count",0) or 0)
            coverage=market_summary.get(f"{sector_type}_sector_daily_coverage")
            if expected_sectors and (quote_missing or not isinstance(coverage,(int,float)) or coverage < 1.0):
                failure_types.append({"type":f"{sector_type}_sector_quotes","status":"FAIL",
                    "coverage_ratio":coverage,"expected_sectors":expected_sectors,
                    "covered_sectors":covered_sectors,
                    "missing_files":market_context_summary.get("missing_files",[])})
                sector_failures_added+=1
        if quote_missing and sector_failures_added==0:
            failure_types.append({"type":"industry_concept_sector_quotes","status":"FAIL",
                "coverage_ratio":None,"expected_sectors":0,"covered_sectors":0,
                "missing_files":market_context_summary.get("missing_files",[])})
        if (members_missing
            or (market_summary.get("membership_snapshot_status") and market_summary.get("membership_snapshot_status") != "PASS")
            or (isinstance(member_coverage,(int,float)) and member_coverage < 1.0)):
            expected_membership=int(market_summary.get("sector_count",0) or 0)
            failure_types.append({"type":"industry_concept_constituents","status":"FAIL",
                "coverage_ratio":member_coverage,"expected_sectors":expected_membership,
                "covered_sectors":round(expected_membership*member_coverage) if isinstance(member_coverage,(int,float)) else 0,
                "missing_files":market_context_summary.get("missing_files",[])})
        if len(failure_types)==market_failure_start:
            failure_types.append({"type":"market_environment","status":market_status,
                "coverage_ratio":None,"missing_files":market_context_summary.get("missing_files",[])})
    for board,item in selected_board_status.items():
        if item.get("collection_status") != "PASS":
            failure_types.append({"type":"daily_bars_collection","board":board,
                "status":item.get("collection_status","FAIL"),
                "verification":item.get("collection_verification")})
    for board,item in failed_boards.items():
        failure_types.append({"type":"daily_bars","board":board,"status":item.get("status"),
            "expected_stocks":item.get("expected_stocks",0),"covered_stocks":item.get("covered_stocks",0),
            "coverage_ratio":item.get("coverage_ratio",0.0),
            "missing_stocks":max(int(item.get("expected_stocks",0) or 0)-int(item.get("covered_stocks",0) or 0),0),"stale_stocks":len(item.get("stale_codes",[])),
            "error":item.get("error")})
    data_status="FAIL" if failure_types else ("NOT_REQUESTED" if not collect_market and not collect_daily else "PASS")
    report={"trade_date":date,"run_id":run_id,"run_attempt":run_attempt,
      "commit_sha":identity["commit_sha"],
      "collection_receipts":{"market_context":market_receipt,
          "daily_bars":{k:v.get("collection_verification") for k,v in board_data.items()}},
      "suspension_exclusions":suspension_exclusions,
      "data_quality_status":data_status,"failure_types":failure_types,
      "collection_selection":{"collect_market":collect_market,"collect_daily":collect_daily,
          "board_selection":selected_boards if collect_daily else []},
      "selection_policy":"沪深主板；(A OR B) AND 收盘涨停；仅交集邮件候选；另存全部收盘涨停股供次日09:26竞价分析；不设置日常覆盖率门槛",
      "candidate_count":len(candidates),"limit_up_pool_count":len(limit_up_rows),
      "main_board_universe_rows":len(all_rows),
      "daily_bar_coverage":{"expected_stocks":board_expected,"covered_stocks":board_covered,
          "coverage_ratio":board_coverage},
      "board_status":{k:{x:y for x,y in v.items() if x not in ("history","missing_codes","stale_codes")}
          | {"missing_stock_count":max(int(v.get("expected_stocks",0) or 0)-int(v.get("covered_stocks",0) or 0),0),
             "stale_stock_count":len(v.get("stale_codes",[]))}
          for k,v in board_data.items()},
      "market_context":{**market_context_summary,"collection_verification":market_receipt},
      "collection_policy":"Analysis follows the explicitly selected collection scope; failed market or board data is reported and does not block analysis of available daily bars.",
      "email_status":"PENDING_QUALITY_GATE","archive_status":"PENDING_QUALITY_GATE",
      "strategy_parameters":P,
      "candidates":[{k:v for k,v in c.items() if k!="full_code"} for c in candidates]}
    OUT.mkdir(parents=True,exist_ok=True)
    write_json_report(OUT/"four_board_daily_close_report.json",report)
    write_report_markdown(report, OUT)
    email_context={**market_context_summary,"data_quality_status":data_status,
        "failure_types":failure_types,"daily_bar_coverage":report["daily_bar_coverage"],
        "collection_selection":report["collection_selection"],"board_status":report["board_status"]}
    email_draft=build_email_draft(date,candidates,board_data,all_rows,candidate_csv,all_csv,email_context)
    quality=finalize_report("daily_close",report,OUT,[
        "four_board_daily_close_report.json","report.md",
        "沪深主板AB与收盘涨停交集.csv","沪深主板全市场逐股筛选结果.csv",
        "close_candidates.csv","limit_up_candidates.csv","email_body.html","email_body.txt",
    ])
    report["report_quality_status"]=quality["status"]
    notifications_disabled=os.getenv("ASHARE_DISABLE_NOTIFICATIONS","").lower() in {"1","true","yes"}
    if quality["status"]!="PASS":
        report["email_status"]="BLOCKED_REPORT_ARTIFACT_QUALITY_FAILED"
        report["archive_status"]="BLOCKED_REPORT_ARTIFACT_QUALITY_FAILED"
        record_archive_status(OUT,"BLOCKED_REPORT_ARTIFACT_QUALITY_FAILED")
    else:
        if notifications_disabled:
            report["email_status"]="NOT_SENT_SIMULATION"
        else:
            try:
                report["email_status"]=send_email(email_draft)
            except Exception as exc:
                report["email_status"]="ERROR:"+repr(exc)
        manifest_path=OUT/"manifest.json"
        if manifest_path.is_file():
            manifest=json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest["notification_status"]=report["email_status"]
            manifest["data_quality_status"]=data_status
            write_json_report(manifest_path,manifest)
        archive_disabled=os.getenv("ASHARE_DISABLE_ARCHIVE","").lower() in {"1","true","yes"}
        if archive_disabled:
            report["archive_status"]="NOT_ARCHIVED_SIMULATION"
            record_archive_status(OUT,"NOT_ARCHIVED_SIMULATION")
        else:
            try:
                archive=archive_report("daily_close",date,run_id,OUT)
                report["archive_status"]=archive["status"]
            except Exception as archive_error:
                record_archive_status(OUT,"FAILED",repr(archive_error))
                report["archive_status"]="FAILED"
    write_json_report(OUT/"four_board_daily_close_report.json",report)
    write_report_markdown(report,OUT)
    print(json.dumps({k:v for k,v in report.items() if k!="candidates"}|{
        "candidates":report["candidates"]},ensure_ascii=False,indent=2),flush=True)
    if quality["status"]!="PASS":
        raise SystemExit("Report artifact quality gate failed; local report retained.")
    if not notifications_disabled and not report["email_status"].startswith("SMTP_ACCEPTED"):
        raise SystemExit("Email not accepted: "+report["email_status"])
    if report["archive_status"]!="ARCHIVED":
        print("ARCHIVE_PENDING_OR_FAILED: local report retained; archive can be retried independently.",flush=True)

if __name__=="__main__": main()
