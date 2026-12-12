#!/usr/bin/env python3
"""Intraday task orchestration over collection-defined cutoff metadata."""
import json, os, time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path
from ashare.storage.paths import results_root
from ashare.collectors.afternoon_1440 import load_universe
from ashare.analysis.data_access.daily_bars import load_daily_history_by_code
from ashare.config import load_strategy_params
from ashare.analysis.data_access.intraday_snapshots import (
    collection_manifest_path as build_collection_manifest_path,
    find_latest_intraday_collection_manifest,
    load_intraday_board_snapshot,
    load_intraday_collection_manifest,
)
from ashare.analysis.afternoon_1440 import extract_intraday_features
from ashare.analysis.contracts import DataVersion, Intraday1440Input
from ashare.strategies.engine import execute_strategy
from ashare.strategies.inputs import prepare_strategy_input
from ashare.strategies.outputs import to_report_payload
from ashare.analysis.market_context import analyze_market_context, attach_stock_context
from ashare.notifications.afternoon_1440 import send_email as send_afternoon_email
from ashare.reporting.lifecycle import finalize_report, archive_report, record_archive_status
from ashare.reporting.files import write_json_report
from ashare.orchestration.run_receipts import current_run_identity, verify_collection_receipt, verify_market_context_receipt
from ashare.reporting.afternoon_1440 import (
    save_screening_csvs as build_screening_csvs,
    write_reports as write_afternoon_reports,
    save_candidate_chart as build_candidate_chart,
    build_email_draft as build_afternoon_email_draft,
)

OUT=results_root("four-board-afternoon-scan")
BJ=timezone(timedelta(hours=8))
P=load_strategy_params()
BOARDS={"main_sh":"沪市主板","main_sz":"深市主板","chinext":"创业板","star":"科创板"}
BOARDS_ORDER=("main_sh","main_sz","chinext","star")
from ashare.orchestration.board_selection import BOARD_CODES, parse_board_selection, selection_label
from ashare.reporting.chart_selection import select_chart_candidates
def load_history(board):
    try:
        return load_daily_history_by_code(board)
    except Exception as exc:
        from ashare.storage.paths import data_root
        folder=data_root()/"boards"/board/"daily"
        files=sorted(folder.glob("*.csv")) if folder.is_dir() else []
        raise RuntimeError(f"{board}: failed to load persisted daily history from {folder}; csv_files={len(files)}; cause={exc!r}") from exc


def scan_board(board,trade_date):
    start=time.monotonic()
    collection_run_id=os.getenv('ASHARE_COLLECTION_RUN_ID') or os.getenv('ASHARE_RUN_ID') or os.getenv('GITHUB_RUN_ID')
    if not collection_run_id:
        raise RuntimeError('ASHARE_RUN_ID or GITHUB_RUN_ID is required; refusing live re-collection')
    collection_attempt=os.getenv("ASHARE_COLLECTION_RUN_ATTEMPT") or None
    collection=load_intraday_board_snapshot(board,trade_date,collection_run_id,run_attempt=collection_attempt)
    target_time=collection["target_time"]
    snapshot_version=collection["snapshot_version"]
    stocks=collection["stocks"]
    results=collection["results"]
    errors=collection["errors"]
    daily=load_history(board)
    valid=collection["valid_target_bars"]
    rows=[]; candidates=[]; all_stock_rows=[]; analysis_failures=[]
    raw=collection["raw_rows"]; parsed=collection["parsed_rows"]; bad=collection["bad_rows"]
    completed_codes=set()
    stage_names=["目标K线有效","阳线","收盘高于昨收","当日截至采集时间累计成交量/前一交易日全天成交量1.1–3.5倍","昨日成交量/此前3个交易日全天均量≤0.85","MA5乖离率0%–6%","上影线≤45%","收盘价高于当日最低价","A/B形态通过"]
    counts={k:0 for k in stage_names}; counts["股票池总数"]=len(stocks)
    reasons=defaultdict(int)
    for s,bars,parse_stats in results:
        analysis_reason = None
        counts_before = dict(counts)
        try:
            completed_codes.add(s["code"])
            prior_history=daily.get(s["sec_code"])
            request=Intraday1440Input(
                version=DataVersion(
                    trade_date=trade_date, decision_time=target_time,
                    snapshot_version=snapshot_version, source="Tencent 5-minute bars + persisted daily bars",
                    completeness_status="AVAILABLE" if prior_history is not None and len(prior_history) >= 5 else ("PARTIAL" if prior_history is not None and not prior_history.empty else "MISSING"),
                    missing_sources=() if prior_history is not None and len(prior_history) >= 5 else ("prior_daily_history_less_than_5",),
                ),
                board=board, stock=s, intraday_bars=bars,
                prior_daily_bars=prior_history.to_dict("records") if prior_history is not None and not prior_history.empty else (),
                session_summary=parse_stats.get("session_summary", {}),
            )
            features,data_status=extract_intraday_features(request)
            if features is not None and len(features.get("prior_five_daily_rows", [])) != 5:
                features, data_status = None, "insufficient_prior_daily_history"
            if features is not None:
                strategy_input = prepare_strategy_input(
                    "intraday_1440", features, trade_date=trade_date,
                    snapshot_version=request.version.snapshot_version,
                    data_status=request.version.completeness_status,
                )
                strategy_result = execute_strategy("intraday_1440", strategy_input, params=P)
                rec = to_report_payload(strategy_result)
                reason = strategy_result["reason"]
            else:
                rec,reason=None,data_status
            reasons[reason]+=1
            analysis_reason = reason
            if rec:
                all_stock_rows.append({**rec,"screening_result":reason})
            else:
                all_stock_rows.append({"board":board,"board_name":BOARDS[board],"code":s["code"],"name":s["name"],
                    "bar_time":trade_date+" "+target_time,"data_status":reason,"strategy_status":"NOT_EVALUATED",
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
                    # Rendering is deferred to the main thread; matplotlib is not
                    # invoked concurrently with the four board scans.
                    rec["_chart_history_key"]=s["sec_code"]
                    candidates.append(rec)

        except Exception as exc:
            code = s.get("code", "")
            if analysis_reason is not None and reasons[analysis_reason] > 0:
                reasons[analysis_reason] -= 1
            counts.update(counts_before)
            rows[:] = [row for row in rows if row.get("code") != code]
            candidates[:] = [candidate for candidate in candidates if candidate.get("code") != code]
            all_stock_rows[:] = [row for row in all_stock_rows if row.get("code") != code]
            failure={"code":code,"name":s.get("name",""),"board":board,
                "failure_stage":"analysis","error":repr(exc)[:240]}
            analysis_failures.append(failure)
            reasons["analysis_error"]+=1
            all_stock_rows.append({"board":board,"board_name":BOARDS[board],"code":s.get("code",""),
                "name":s.get("name",""),"bar_time":trade_date+" "+target_time,
                "data_status":"AVAILABLE","strategy_status":"FAIL","failure_stage":"analysis",
                "failure_reason":failure["error"],"score_total":None,"final_candidate":False,
                "screening_result":"analysis_error","first_failed_filter":"analysis_error"})
    # Every unresolved collection failure is a generic FAIL; do not infer stock status.
    for err in errors:
        code=err["code"]
        if code in completed_codes: continue
        stock=next((x for x in stocks if x["code"]==code),{})
        state="FAIL"
        reason="fail"
        all_stock_rows.append({"board":board,"board_name":BOARDS[board],"code":code,"name":stock.get("name",""),
            "bar_time":trade_date+" "+target_time,"data_status":state,"strategy_status":"NOT_EVALUATED",
            "failure_stage":"collection","failure_reason":err.get("error",""),
            "score_shape":None,"score_volume":None,"score_ma5":None,"score_candle":None,"score_price":None,
            "score_total":None,"final_candidate":False,"screening_result":reason,"first_failed_filter":reason,
            })
        reasons[reason]+=1
    coverage=valid/max(len(stocks),1)
    collection_fail_count=len(errors)
    analysis_fail_count=len(analysis_failures)
    if not stocks and collection_fail_count == 0 and analysis_fail_count == 0:
        collection_fail_count = 1
    failed_count=collection_fail_count+analysis_fail_count
    status="PASS" if len(stocks)>0 and valid==len(stocks) and failed_count==0 else ("PARTIAL" if valid>0 else "FAILED")
    candidates.sort(key=lambda x:(-(x.get("score_total") or 0),
                                  -(x["today_vs_previous_day_volume_multiple"] or 0),x["code"]))
    ordered=[("股票池总数",len(stocks)),("目标K线有效",valid)]
    for k in stage_names[1:]:ordered.append((k,counts[k]))
    return {"board":board,"board_name":BOARDS[board],"universe_count":len(stocks),"valid_target_bars":valid,
      "coverage":round(coverage,6),
      "missing_target_bar_count":collection.get("missing_target_bar_count",0),
      "request_error_count":collection.get("request_error_count",0),
      "raw_5m_rows":raw,"parsed_5m_rows":parsed,"timestamp_parse_errors":bad,
      "request_errors":collection.get("request_error_count",0),"collection_fail_count":collection_fail_count,
      "analysis_fail_count":analysis_fail_count,"failed_count":failed_count,
      "analysis_failures_sample":analysis_failures[:10],
      "errors_sample":errors[:10],"collection_file":collection["collection_file"],"status":status,"candidate_count":len(candidates),
      "ab_candidate_count":sum(bool(c["pattern_A_pass"] or c["pattern_B_pass"]) for c in candidates),
      "limit_up_count":sum(bool(c["limit_up_at_target"]) for c in candidates),
      "ab_and_limit_up_overlap_count":sum(bool((c["pattern_A_pass"] or c["pattern_B_pass"]) and c["limit_up_at_target"]) for c in candidates),
      "reason_counts":dict(reasons),"filter_stages":[{"filter":k,"passed":v,"eliminated":(ordered[i-1][1]-v if i>1 else len(stocks)-v)} for i,(k,v) in enumerate(ordered)],
      "strategy_evaluated_count":len(rows),"strategy_excluded_history_count":reasons.get("insufficient_prior_daily_history",0)+reasons.get("insufficient_daily_history",0),
      "elapsed_seconds":round(time.monotonic()-start,1),"collection_status":collection.get("status"),"collection_manifest_file":collection.get("collection_manifest_file"),"collection_run_id":collection.get("collection_run_id"),"collection_sha256":collection.get("collection_sha256"),"collected_at_bj":collection.get("collected_at_bj"),"candidates":candidates,"validation_rows":rows,"all_stock_rows":all_stock_rows,
      "_daily_history":daily}

def save_screening_csvs(report):
    return build_screening_csvs(report, OUT)


def build_email_draft(report, csv_paths):
    return build_afternoon_email_draft(report, csv_paths, OUT)

def send_email(draft):
    return send_afternoon_email(draft)


def write_reports(report):
    return write_afternoon_reports(report, OUT)


def _update_delivery_summary(summary, email_status, archive, completed_at_bj):
    """Record delivery outcomes without mutating the archived report snapshot."""
    summary.update({
        "execution_completed_at_bj": completed_at_bj,
        "email_status": email_status,
        "archive_status": archive.get("status", "FAILED"),
        "archive_path": archive.get("path"),
        "archive_commit_sha": archive.get("commit_sha"),
        "archive_receipt_commit_sha": archive.get("receipt_commit_sha"),
    })
    return summary


def main():
    now=datetime.now(BJ); trade_date=os.getenv("TRADE_DATE") or now.strftime("%Y-%m-%d")
    execution_started_at_bj=now.isoformat(timespec="seconds")
    run_id=os.getenv("ASHARE_RUN_ID") or os.getenv("GITHUB_RUN_ID")
    reuse_collection = os.getenv("ASHARE_REUSE_COLLECTION", "").strip().lower() in {"1", "true", "yes"}
    collection_run_id = os.getenv("ASHARE_COLLECTION_RUN_ID") or run_id
    collection_attempt = os.getenv("ASHARE_COLLECTION_RUN_ATTEMPT") or None
    if not run_id or not collection_run_id:
        raise RuntimeError("ASHARE_RUN_ID/GITHUB_RUN_ID is required")
    identity = current_run_identity()
    collection_manifest = {}
    collection_manifest_path = None
    if reuse_collection:
        if str(collection_run_id).upper() == "LATEST":
            requested_time = os.getenv("COLLECTION_TIME", "14:40").strip().split("-")[-1].strip()
            collection_manifest, collection_manifest_path = find_latest_intraday_collection_manifest(
                trade_date, requested_time, tuple(parse_board_selection(os.getenv("BOARD_SELECTION", "ALL")))
            )
            collection_run_id = str(collection_manifest["run_id"])
            collection_attempt = str(collection_manifest.get("run_attempt", "1"))
            os.environ["ASHARE_COLLECTION_RUN_ID"] = collection_run_id
            os.environ["ASHARE_COLLECTION_RUN_ATTEMPT"] = collection_attempt
        else:
            collection_manifest, collection_manifest_path = load_intraday_collection_manifest(
                trade_date, str(collection_run_id), run_attempt=collection_attempt
            )
        if collection_attempt and str(collection_manifest.get("run_attempt", "1")) != str(collection_attempt):
            raise ValueError("Selected collection run attempt does not match its manifest")
        intraday_collection_verification = "REUSED_VERIFIED"
        intraday_receipt = {"verification_status": intraday_collection_verification,
                            "status": collection_manifest.get("status"),
                            "receipt": {"details": {"snapshot_path": str(collection_manifest_path)}}}
    else:
        intraday_receipt = verify_collection_receipt("afternoon_1440", trade_date, "intraday_bars")
        intraday_collection_verification = intraday_receipt.get("verification_status", "MISSING_RECEIPT")
        if intraday_collection_verification == "VERIFIED":
            try:
                recorded_manifest_path = Path((intraday_receipt.get("receipt") or {}).get("details", {}).get("snapshot_path", ""))
                expected_manifest_path = build_collection_manifest_path(trade_date, str(collection_run_id))
                if not recorded_manifest_path or recorded_manifest_path.resolve() != expected_manifest_path.resolve():
                    raise ValueError("Receipt manifest path does not match the current run/attempt path")
                collection_manifest, collection_manifest_path = load_intraday_collection_manifest(trade_date, str(collection_run_id))
                manifest_attempt_matches = str(collection_manifest.get("run_attempt", "")) == identity["run_attempt"]
                manifest_commit_matches = str(collection_manifest.get("commit_sha") or collection_manifest.get("code_sha") or "") == identity["commit_sha"]
                if not manifest_attempt_matches or not manifest_commit_matches:
                    intraday_collection_verification = "RUN_ATTEMPT_OR_COMMIT_MISMATCH"
                    collection_manifest = {}
                    collection_manifest_path = None
            except Exception as manifest_error:
                intraday_collection_verification = "COLLECTION_MANIFEST_INVALID: " + repr(manifest_error)[:200]
                collection_manifest = {}
                collection_manifest_path = None
    intraday_collection_status = (
        intraday_receipt.get("status") if intraday_collection_verification in {"VERIFIED", "REUSED_VERIFIED"} else "FAIL"
    )
    selected_boards = tuple(collection_manifest.get("selected_boards") or parse_board_selection(os.getenv("BOARD_SELECTION", "ALL")))
    if not selected_boards or any(board not in BOARD_CODES for board in selected_boards):
        selected_boards = tuple(parse_board_selection("ALL"))
    target_time = str(collection_manifest.get("target_time") or os.getenv("COLLECTION_TIME", "14:40"))
    target_interval = str(collection_manifest.get("target_interval") or f"{target_time}-{target_time}")
    snapshot_version = str(collection_manifest.get("snapshot_version") or target_time.replace(":", ""))
    market_context_version = str(collection_manifest.get("market_context_version") or os.getenv("MARKET_CONTEXT_VERSION", "1440"))
    collect_market = os.getenv("COLLECT_MARKET", "false").strip().lower() in {"1", "true", "yes", "on"}
    market_receipt = (
        verify_market_context_receipt("afternoon_1440", trade_date, market_context_version)
        if collect_market else {"verification_status": "NOT_REQUESTED", "status": "NOT_REQUESTED"}
    )
    market_receipt_valid = collect_market and market_receipt.get("verification_status") == "VERIFIED"
    market_receipt_missing = collect_market and market_receipt.get("verification_status") == "MARKET_SNAPSHOT_MISSING"
    market_receipt_details = (market_receipt.get("receipt") or {}).get("details") or {}
    market_snapshot_time_bj = (
        market_receipt_details.get("market_snapshot_time_bj")
        or market_receipt_details.get("collected_at_bj")
        or collection_manifest.get("market_context_collected_at_bj")
        or ""
    )
    if market_receipt_valid:
        try:
            market_context = analyze_market_context(trade_date, market_context_version)
        except Exception as context_error:
            market_context = {"trade_date":trade_date,"snapshot_version":market_context_version,"status":"FAILED",
                "missing_files":[],"summary":{"status":"FAILED","error":repr(context_error)},"stock_context":{},"error":repr(context_error)}
    elif market_receipt_missing:
        market_context = {"trade_date":trade_date,"snapshot_version":market_context_version,"status":"MISSING",
            "missing_files":["live_sina_market_snapshot_unavailable_for_run_or_trade_date"],"summary":{"status":"MISSING",
            "collection_verification":market_receipt.get("verification_status"),
            "reason":"No verified live Sina snapshot exists for this run/date; live quotes are never attached to a different historical trade date"},"stock_context":{}}
    elif collect_market:
        market_context = {"trade_date":trade_date,"snapshot_version":market_context_version,"status":"FAIL",
            "missing_files":["current_run_market_receipt_invalid"],"summary":{"status":"FAIL",
            "collection_verification":market_receipt.get("verification_status")},"stock_context":{}}
    else:
        market_context = {"trade_date":trade_date,"snapshot_version":market_context_version,"status":"NOT_REQUESTED",
            "missing_files":[],"summary":{"status":"NOT_REQUESTED"},"stock_context":{}}
    market_collection_status = (
        "NOT_REQUESTED" if not collect_market
        else market_receipt.get("status") if (market_receipt_valid or market_receipt_missing) else "FAIL"
    )
    if collect_market and market_collection_status not in {"PASS", "MISSING"}:
        market_context["status"] = "FAIL"
        market_context["collection_verification"] = market_receipt.get("verification_status")
    market_context_summary = {
        "status": market_context["status"],
        "collection_status": market_collection_status,
        "snapshot_version": market_context["snapshot_version"],
        "snapshot_mode": market_receipt_details.get("snapshot_mode", "live_request_time" if market_context_version.startswith("live_") else ""),
        "collected_at_bj": market_snapshot_time_bj,
        "summary": market_context["summary"],
        "missing_files": market_context.get("missing_files", []),
        "error": market_context.get("error"),
    }
    report={"trade_date":trade_date,"decision_time":target_time,"target_interval":target_interval,"target_bar_end_time":target_time,
      "execution_started_at_bj":execution_started_at_bj,"collection_run_id":collection_run_id,"report_run_id":run_id,
      "run_attempt":identity["run_attempt"],"commit_sha":identity["commit_sha"],
      "intraday_collection_status":intraday_collection_status,
      "intraday_collection_verification":intraday_collection_verification,
      "intraday_collection_receipt":intraday_receipt,
      "market_collection_receipt":market_receipt,
      "market_context":market_context_summary,
      "market_collection_status":market_collection_status,
      "collection_selection":{"collect_market":collect_market,"collect_intraday":True,
          "board_selection":list(selected_boards),"target_interval":target_interval,
          "market_context_version":market_context_version,
          "market_context_snapshot_mode":market_context_summary.get("snapshot_mode"),
          "market_context_collected_at_bj":market_snapshot_time_bj},
      "data_source":("Sina live industry/concept market snapshot + Tencent Finance 5-minute stock bars + persisted daily history" if collect_market else "Tencent Finance 5-minute stock bars + persisted daily history and universe"),
      "strategy_parameters":P,"board_selection":collection_manifest.get("board_selection", selection_label(selected_boards)),
      "selected_boards":list(selected_boards),"unselected_boards":list(collection_manifest.get("unselected_boards") or []),"boards":[]}
    if intraday_collection_verification in {"VERIFIED", "REUSED_VERIFIED"}:
        with ThreadPoolExecutor(max_workers=len(selected_boards)) as pool:
            futures = {pool.submit(scan_board, board, trade_date): board for board in selected_boards}
            future_items = as_completed(futures)
    else:
        futures = {}
        future_items = ()
        for board in selected_boards:
            report["boards"].append({
                "board":board,"board_name":BOARDS[board],"status":"FAILED",
                "error":"current_run_collection_receipt_invalid: " + intraday_collection_verification,
                "failure_stage":"collection_receipt_verification","failed_count":1,
                "collection_fail_count":1,"analysis_fail_count":0,"universe_count":0,
                "valid_target_bars":0,"coverage":0.0,"raw_5m_rows":0,"parsed_5m_rows":0,
                "timestamp_parse_errors":0,"request_errors":1,"candidate_count":0,
                "ab_candidate_count":0,"limit_up_count":0,"ab_and_limit_up_overlap_count":0,
                "reason_counts":{"collection_receipt_fail":1},"filter_stages":[],
                "elapsed_seconds":0,"candidates":[],"validation_rows":[],
                "all_stock_rows":[],
            })
    for future in future_items:
        board = futures[future]
        try:
            result = future.result()
        except Exception as e:
            try:
                failed_snapshot = load_intraday_board_snapshot(board, trade_date, str(collection_run_id))
                valid_results = failed_snapshot["results"]
                collection_failures = failed_snapshot["failures"]
                all_rows = []
                for failure in collection_failures:
                    all_rows.append({"board":board,"board_name":BOARDS[board],"code":failure.get("code",""),
                        "name":failure.get("name",""),"data_status":"FAIL","strategy_status":"NOT_EVALUATED",
                        "failure_stage":"collection","failure_reason":failure.get("error",""),"final_candidate":False})
                for stock, _, _ in valid_results:
                    all_rows.append({"board":board,"board_name":BOARDS[board],"code":stock.get("code",""),
                        "name":stock.get("name",""),"data_status":"AVAILABLE","strategy_status":"FAIL",
                        "failure_stage":"analysis","failure_reason":repr(e)[:240],"final_candidate":False})
                universe_count = failed_snapshot["universe_count"]
                valid_count = failed_snapshot["valid_target_bars"]
                collection_fail_count = len(collection_failures)
                analysis_fail_count = len(valid_results)
                coverage = failed_snapshot["coverage"]
                failure_stage = "analysis"
            except Exception:
                manifest_board = next((item for item in collection_manifest.get("boards", []) if item.get("board") == board), {})
                universe_count = int(manifest_board.get("universe_count", 0))
                valid_count = int(manifest_board.get("valid_target_bars", 0))
                collection_fail_count = int(manifest_board.get("failed_count", manifest_board.get("request_errors", 0)))
                if valid_count == 0:
                    collection_fail_count = max(collection_fail_count, universe_count, 1)
                analysis_fail_count = 0
                coverage = float(manifest_board.get("coverage", 0.0))
                failure_stage = "collection"
                try:
                    fallback_stocks = load_universe(board)
                except Exception as universe_error:
                    fallback_stocks = []
                    universe_error_text = repr(universe_error)[:240]
                else:
                    universe_error_text = ""
                universe_count = len(fallback_stocks) or universe_count
                valid_count = 0
                coverage = 0.0
                collection_fail_count = max(universe_count, collection_fail_count, 1)
                analysis_fail_count = 0
                all_rows = [{
                    "board":board,"board_name":BOARDS[board],"code":stock.get("code",""),
                    "name":stock.get("name",""),"bar_time":trade_date+" "+target_time,
                    "data_status":"FAIL","strategy_status":"NOT_EVALUATED",
                    "failure_stage":"collection",
                    "failure_reason":"collection_snapshot_unavailable: "+repr(e)[:240]+
                        (("; universe_reload_failed: "+universe_error_text) if universe_error_text else ""),
                    "score_total":None,"final_candidate":False,
                    "screening_result":"collection_snapshot_unavailable",
                    "first_failed_filter":"collection_snapshot_unavailable",
                } for stock in fallback_stocks]
            result = {"board": board, "board_name": BOARDS[board], "status": "FAILED", "error": repr(e),
                "failure_stage":failure_stage,"failed_count":collection_fail_count+analysis_fail_count,
                "collection_fail_count":collection_fail_count,"analysis_fail_count":analysis_fail_count,
                "universe_count":universe_count,"valid_target_bars":valid_count,"coverage":coverage,
                "raw_5m_rows":0,"parsed_5m_rows":0,"timestamp_parse_errors":0,"request_errors":collection_fail_count,
                "candidate_count":0,"reason_counts":{},"filter_stages":[],"elapsed_seconds":0,
                "candidates":[],"validation_rows":[],"all_stock_rows":all_rows}
        report["boards"].append(result)
    report["boards"].sort(key=lambda item: BOARDS_ORDER.index(item["board"]) if item.get("board") in BOARDS_ORDER else 99)
    chart_selection = select_chart_candidates(report["boards"], selected_boards)
    report["chart_selection"] = chart_selection["summary"]
    for board_result in report["boards"]:
        board = board_result.get("board", "")
        daily_history = board_result.pop("_daily_history", {})
        for candidate in board_result.get("candidates", []):
            history_key = candidate.pop("_chart_history_key", candidate.get("code", ""))
            if not candidate.get("chart_selected"):
                candidate["chart_file"] = ""
                candidate["chart_status"] = "NOT_SELECTED_CAPACITY"
                continue
            try:
                candidate["chart_file"] = build_candidate_chart(
                    {"board": board, "code": candidate.get("code", ""), "name": candidate.get("name", "")},
                    candidate, trade_date, daily_history.get(history_key), OUT,
                )
                candidate["chart_status"] = "GENERATED"
                print(f"ACTION_LOG code={candidate.get('code','')} name={candidate.get('name','')} score={candidate.get('score_total','NA')}", flush=True)
            except Exception as chart_error:
                candidate["chart_error"] = repr(chart_error)
                candidate["chart_file"] = ""
                candidate["chart_status"] = "FAILED"
        for row in board_result.get("all_stock_rows", []):
            attach_stock_context(row, market_context)
        for row in board_result.get("candidates", []):
            attach_stock_context(row, market_context)
    generated_images = sum(1 for b in report["boards"] for c in b.get("candidates", []) if c.get("chart_file"))
    report["chart_selection"]["generated_image_count"] = generated_images
    report["candidate_total"]=sum(x["candidate_count"] for x in report["boards"])
    report["collection_manifest_file"]=next((b.get("collection_manifest_file") for b in report["boards"] if b.get("collection_manifest_file")),None)
    report["collection_completed_at_bj"]=next((b.get("collected_at_bj") for b in report["boards"] if b.get("collected_at_bj")),None)
    any_valid_board = any(int(item.get("valid_target_bars", 0)) > 0 for item in report["boards"])
    all_pass = bool(report["boards"]) and all(x["status"]=="PASS" for x in report["boards"])
    market_failed = collect_market and (market_collection_status != "PASS" or market_context.get("status") not in {"PASS", "AVAILABLE"})
    intraday_collection_failed = intraday_collection_status != "PASS"
    if all_pass and not market_failed and not intraday_collection_failed:
        report["overall_status"] = "PASS"
    elif any_valid_board:
        report["overall_status"] = "PARTIAL"
    else:
        report["overall_status"] = "FAILED_INCOMPLETE_INPUTS"
    report["data_quality_status"] = "FAIL" if market_failed or intraday_collection_failed or not all_pass else "PASS"
    report["failure_types"] = []
    if intraday_collection_failed:
        report["failure_types"].append({
            "type":"intraday_collection_run_verification",
            "status":intraday_collection_status,
            "verification":intraday_collection_verification,
        })
    if market_failed:
        market_summary = market_context_summary.get("summary", {})
        report["failure_types"].append({
            "type":"market_environment_and_sector_quotes",
            "status":market_context_summary.get("status", "FAIL"),
            "sector_daily_coverage":market_summary.get("sector_daily_coverage"),
            "industry_sector_daily_coverage":market_summary.get("industry_sector_daily_coverage"),
            "concept_sector_daily_coverage":market_summary.get("concept_sector_daily_coverage"),
            "membership_sector_coverage":market_summary.get("membership_sector_coverage"),
            "missing_files":market_context_summary.get("missing_files", []),
            "error":market_context_summary.get("error"),
        })
    report["collection_fail_count"] = sum(int(x.get("collection_fail_count", x.get("request_errors", 0))) for x in report["boards"])
    report["analysis_fail_count"] = sum(int(x.get("analysis_fail_count", 0)) for x in report["boards"])
    report["failed_total"] = report["collection_fail_count"] + report["analysis_fail_count"]
    report["ab_candidate_total"]=sum(x.get("ab_candidate_count",0) for x in report["boards"])
    report["limit_up_total"]=sum(x.get("limit_up_count",0) for x in report["boards"])
    report["overlap_total"]=sum(x.get("ab_and_limit_up_overlap_count",0) for x in report["boards"])
    report["selection_policy"]="仅A/B形态通过者进入正文推荐；目标时点涨停只作为附加标签，不单独纳入候选；评分仅排序，不改变A/B硬条件；覆盖率只作诊断，缺失股票保留在全量CSV。"
    report["score_weights"]={"shape":30,"volume":25,"ma5_position":20,"candle_quality":15,"price_position":10}
    report["scoring_note"]="初始启发式排序分数，不是成功概率；权重与分项映射需通过历史回测校准。"
    report["csv_universe_rows"]=sum(len(b.get("all_stock_rows",[])) for b in report["boards"])
    report["chart_policy"] = {**chart_selection["summary"], "score_threshold": None}
    csv_paths=save_screening_csvs(report)
    report["email_status"]="PENDING_QUALITY_GATE"
    report["archive_status"]="PENDING_QUALITY_GATE"
    write_reports(report)
    email_draft=build_email_draft(report,csv_paths)
    required_files=[
        "four_board_afternoon_report.json","four_board_afternoon_report.md",
        "全市场逐股筛选结果.csv","候选股票明细.csv","email_body.html","email_body.txt",
    ]
    quality=finalize_report("intraday",report,OUT,required_files)
    notifications_disabled=os.getenv("ASHARE_DISABLE_NOTIFICATIONS","").lower() in {"1","true","yes"}

    # Freeze one report snapshot, then dispatch two delivery channels in parallel.
    report["email_status"]="NOT_SENT_SIMULATION" if notifications_disabled else "DISPATCHED_IN_PARALLEL"
    report["archive_status"]="DISPATCHED_IN_PARALLEL"
    report["delivery_mode"]="parallel_email_and_github_archive"
    report["execution_completed_at_bj"]=datetime.now(BJ).isoformat(timespec="seconds")
    write_reports(report)
    summary={
        "trade_date":trade_date,"decision_time":target_time,
        "execution_started_at_bj":execution_started_at_bj,
        "execution_completed_at_bj":report["execution_completed_at_bj"],
        "collection_run_id":collection_run_id,"report_run_id":run_id,
        "collection_manifest_file":report.get("collection_manifest_file"),
        "collection_completed_at_bj":report.get("collection_completed_at_bj"),
        "market_context_status":(report.get("market_context") or {}).get("status"),
        "market_context_summary":(report.get("market_context") or {}).get("summary",{}),
        "overall_status":report["overall_status"],"candidate_total":report["candidate_total"],
        "board_selection":report["board_selection"],"collection_fail_count":report["collection_fail_count"],
        "analysis_fail_count":report["analysis_fail_count"],"failed_total":report["failed_total"],
        "email_status":report["email_status"],"archive_status":report["archive_status"],
        "report_quality_status":quality["status"],"quality_errors":quality.get("errors",[]),
        "boards":[{k:b.get(k) for k in ("board","board_name","status","error","universe_count","valid_target_bars","coverage","request_error_count","missing_target_bar_count","failed_count","collection_fail_count","analysis_fail_count","candidate_count","strategy_evaluated_count","strategy_excluded_history_count","collection_file","collection_manifest_file","collection_sha256","elapsed_seconds")} for b in report["boards"]],
    }
    write_json_report(OUT/"run_summary.json",summary)
    quality=finalize_report("intraday",report,OUT,required_files)

    email_status=report["email_status"]
    archive={"status":"BLOCKED_INPUT_OR_QUALITY_FAILED"}
    delivery_gate_pass = quality["status"] == "PASS" and report["overall_status"] in {"PASS", "PARTIAL"}
    if delivery_gate_pass:
        def deliver_email():
            if notifications_disabled:
                return "NOT_SENT_SIMULATION"
            try:
                return send_email(email_draft)
            except Exception as send_error:
                return "ERROR: "+repr(send_error)

        def deliver_archive():
            try:
                return archive_report("intraday",trade_date,str(run_id),OUT)
            except Exception as archive_error:
                return {"status":"FAILED","error":repr(archive_error)}

        with ThreadPoolExecutor(max_workers=2) as delivery_pool:
            email_future=delivery_pool.submit(deliver_email)
            archive_future=delivery_pool.submit(deliver_archive)
            email_status=email_future.result()
            archive=archive_future.result()
    else:
        email_status="BLOCKED_INPUT_OR_QUALITY_FAILED"
        record_archive_status(OUT,"BLOCKED_INPUT_OR_QUALITY_FAILED")

    # The report was frozen before the parallel delivery channels started.
    # Do not rewrite it after archive_report(): the remote archived copy must
    # remain byte-for-byte identical to the local report artifact.
    delivery_completed_at_bj=datetime.now(BJ).isoformat(timespec="seconds")
    # run_summary.json is part of the archive snapshot. Keep it immutable after
    # archive_report(); final delivery outcomes remain in the in-memory summary,
    # local Manifest/receipt and runner logs.
    _update_delivery_summary(summary, email_status, archive, delivery_completed_at_bj)
    final_quality=quality
    if archive.get("status"):
        record_archive_status(OUT,archive.get("status","FAILED"),archive.get("error"),archive)

    print("RUN_SUMMARY_FILE="+str(OUT/"run_summary.json"),flush=True)
    print(json.dumps(summary,ensure_ascii=False,indent=2),flush=True)
    print("CONSOLIDATED_EMAIL_STATUS="+email_status,flush=True)
    print("REPORT_QUALITY_STATUS="+final_quality["status"],flush=True)
    print("REPORT_ARCHIVE_STATUS="+archive.get("status","FAILED"),flush=True)
    if final_quality["status"]!="PASS" or report["overall_status"] not in {"PASS", "PARTIAL"}:
        raise SystemExit("Intraday delivery blocked: market context or report quality gate failed")
    if archive.get("status")!="ARCHIVED":
        print("ARCHIVE_PENDING_OR_FAILED: local report retained; archive can be retried independently.", flush=True)
    if not notifications_disabled and not email_status.startswith("SMTP_ACCEPTED"):
        raise SystemExit("GitHub archive completed, but email was not accepted by SMTP")

if __name__=="__main__": main()
