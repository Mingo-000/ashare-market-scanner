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
BOARD_ALIASES={"SH":"main_sh","SZ":"main_sz","CY":"chinext","STAR":"star"}

def selected_boards():
    raw=os.getenv("BOARD_SELECTION", "ALL").strip()
    if not raw or raw.upper()=="ALL":
        return tuple(BOARDS)
    selected=[]
    for item in raw.split(","):
        key=item.strip()
        board=BOARD_ALIASES.get(key.upper(), key)
        if board not in BOARDS:
            raise ValueError(f"Unsupported BOARD_SELECTION item: {key}")
        if board not in selected:
            selected.append(board)
    if not selected:
        raise ValueError("BOARD_SELECTION selected no boards")
    return tuple(selected)

def load_board(board, trade_date):
    """Load a board without turning missing symbols into a board-wide exception."""
    universe = load_board_universe(board)
    daily = load_board_daily_bars(board, end_date=trade_date)
    grouped = {}
    if not daily.empty:
        grouped = {
            str(code): group.sort_values("date").reset_index(drop=True)
            for code, group in daily.groupby("code")
        }
    return universe, grouped


def make_chart(rec, history):
    return build_close_chart(rec, history, OUT)


def save_csv(path, rows):
    return write_close_csv(path, rows)


def build_email_draft(date, candidates, boards, all_rows, candidate_csv, all_csv, market_context=None):
    return build_close_email_draft(
        date, candidates, boards, all_rows, candidate_csv, all_csv,
        BOARDS, tuple(BOARDS), OUT, market_context=market_context,
    )


def send_email(draft):
    return send_close_email(draft)


def _has_exact_trade_date(history, trade_date):
    if history is None or history.empty or "date" not in history:
        return False
    latest = pd.to_datetime(history["date"], errors="coerce").max()
    return pd.notna(latest) and latest.strftime("%Y-%m-%d") == trade_date


def _append_failure(rows, board, stock, reason, stage="collection"):
    rows.append({
        "trade_date": stock.get("trade_date", ""),
        "board": board,
        "board_name": BOARDS[board],
        "code": str(stock.get("code", "")).split(".")[-1],
        "name": stock.get("name", ""),
        "data_status": "FAIL",
        "failure_stage": stage,
        "data_error": str(reason),
        "screening_result": "FAIL",
        "strategy_status": "NOT_EVALUATED",
    })


def main():
    date = os.getenv("TRADE_DATE", datetime.now(BJ).strftime("%Y-%m-%d"))
    run_id = os.getenv("ASHARE_RUN_ID") or ("local-" + date + "-" + datetime.now(BJ).strftime("%H%M%S"))
    try:
        market_context = analyze_market_context(date, "1530")
        market_context_error = None
    except Exception as exc:
        market_context = {"status": "MISSING", "summary": {}, "missing_files": []}
        market_context_error = f"{type(exc).__name__}: {exc}"
    market_status = str(market_context.get("status", "MISSING"))
    market_context_summary = {
        "status": market_status,
        "snapshot_version": market_context.get("snapshot_version"),
        "summary": market_context.get("summary", {}),
        "missing_files": market_context.get("missing_files", []),
        "error": market_context_error,
    }

    all_rows = []
    candidates = []
    limit_up_rows = []
    board_data = {}
    failed_rows = []
    for board in selected_boards():
        print("LOAD", board, flush=True)
        try:
            universe, histories = load_board(board, date)
            target_codes = {code for code, history in histories.items() if _has_exact_trade_date(history, date)}
            if not target_codes:
                board_data[board] = {
                    "universe": len(universe), "history": histories, "history_count": len(histories),
                    "universe_count": len(universe), "valid_target_bars": 0,
                    "collection_fail_count": 0, "analysis_fail_count": 0,
                    "failed_count": 0, "failed_codes": [], "status": "NOT_COLLECTED",
                }
                print("BOARD_SKIPPED_NO_TARGET_DATE_DATA", board, date, flush=True)
                continue
            if universe.empty:
                raise RuntimeError(f"{board}: canonical stock universe is empty")
            valid_target_bars = 0
            collection_failed_codes = []
            analysis_failed_codes = []
            for _, stock_row in universe.iterrows():
                    stock = stock_row.to_dict()
                    code = str(stock["code"])
                    history = histories.get(code)
                    if not _has_exact_trade_date(history, date):
                        reason = "Missing exact-date daily bar after bounded collection attempts"
                        collection_failed_codes.append(code)
                        failed_rows.append({
                            "trade_date": date, "board": board, "board_name": BOARDS[board],
                            "code": code.split(".")[-1], "name": stock.get("name", ""),
                            "status": "FAIL", "failure_stage": "collection", "error": reason,
                            "attempts": 2,
                        })
                        _append_failure(all_rows, board, {**stock, "trade_date": date}, reason)
                        continue
                    valid_target_bars += 1
                    try:
                        request = DailyCloseInput(
                            version=DataVersion(
                                trade_date=date, decision_time="15:30",
                                snapshot_version="1530", source="persisted four-board daily bars",
                                completeness_status="AVAILABLE", missing_sources=(),
                            ),
                            board=board, stock=stock,
                            daily_bars_through_decision=history.to_dict("records"),
                        )
                        features, data_status = analyze_daily_close(request, board_names=BOARDS)
                        if features is None:
                            reason = str(data_status or "Daily-close analysis returned no features")
                            analysis_failed_codes.append(code)
                            failed_rows.append({
                                "trade_date": date, "board": board, "board_name": BOARDS[board],
                                "code": code.split(".")[-1], "name": stock.get("name", ""),
                                "status": "FAIL", "failure_stage": "analysis", "error": reason,
                                "attempts": 0,
                            })
                            _append_failure(all_rows, board, {**stock, "trade_date": date}, reason, "analysis")
                            continue
                        strategy_input = prepare_strategy_input(
                            "daily_close", features, trade_date=date,
                            snapshot_version=request.version.snapshot_version,
                            data_status=request.version.completeness_status,
                        )
                        strategy_result = execute_strategy("daily_close", strategy_input, params=P)
                        rec = to_report_payload(strategy_result)
                        reason = strategy_result["reason"]
                        row = {
                            "trade_date": date, "board": board, "board_name": BOARDS[board],
                            "code": code.split(".")[-1], "name": stock["name"],
                            "data_status": "AVAILABLE", "screening_result": reason,
                        }
                        if rec:
                            row.update(rec)
                            rec["full_code"] = code
                            limit_up_rows.append(rec)
                            if rec["pattern_A"] or rec["pattern_B"]:
                                candidates.append(rec)
                        all_rows.append(row)
                    except Exception as exc:
                        reason = f"{type(exc).__name__}: {exc}"
                        analysis_failed_codes.append(code)
                        failed_rows.append({
                            "trade_date": date, "board": board, "board_name": BOARDS[board],
                            "code": code.split(".")[-1], "name": stock.get("name", ""),
                            "status": "FAIL", "failure_stage": "analysis", "error": reason,
                            "attempts": 0,
                        })
                        _append_failure(all_rows, board, {**stock, "trade_date": date}, reason, "analysis")
            failed_count = len(set(collection_failed_codes + analysis_failed_codes))
            status = "PASS" if failed_count == 0 else ("PARTIAL" if valid_target_bars > 0 else "FAILED")
            board_data[board] = {
                "universe": len(universe), "history": histories, "history_count": len(histories),
                "universe_count": len(universe), "valid_target_bars": valid_target_bars,
                "collection_fail_count": len(collection_failed_codes),
                "analysis_fail_count": len(analysis_failed_codes),
                "failed_count": failed_count,
                "failed_codes": sorted(set(collection_failed_codes + analysis_failed_codes)),
                "status": status,
            }
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
            if isinstance(exc, FileNotFoundError) and "No daily CSV files" in str(exc):
                board_data[board] = {"universe": 0, "history": {}, "history_count": 0,
                    "universe_count": 0, "valid_target_bars": 0, "collection_fail_count": 0,
                    "analysis_fail_count": 0, "failed_count": 0, "failed_codes": [],
                    "status": "NOT_COLLECTED"}
                print("BOARD_SKIPPED_NO_DAILY_FILES", board, flush=True)
                continue
            try:
                universe = load_board_universe(board)
            except Exception:
                universe = pd.DataFrame()
            failed_codes = []
            for _, stock_row in universe.iterrows():
                stock = stock_row.to_dict()
                code = str(stock.get("code", ""))
                failed_codes.append(code)
                failed_rows.append({
                    "trade_date": date, "board": board, "board_name": BOARDS[board],
                    "code": code.split(".")[-1], "name": stock.get("name", ""),
                    "status": "FAIL", "failure_stage": "collection", "error": error,
                    "attempts": 0,
                })
                _append_failure(all_rows, board, {**stock, "trade_date": date}, error)
            board_data[board] = {
                "universe": len(universe), "history": {}, "history_count": 0,
                "universe_count": len(universe), "valid_target_bars": 0,
                "collection_fail_count": len(failed_codes), "analysis_fail_count": 0,
                "failed_count": len(failed_codes), "failed_codes": failed_codes,
                "status": "FAILED", "error": error,
            }
            print("BOARD_FAILED", board, error, flush=True)

    for row in all_rows:
        try:
            attach_stock_context(row, market_context)
        except Exception as exc:
            row["market_context_status"] = "MISSING"
            row["market_context_error"] = f"{type(exc).__name__}: {exc}"
    for row in candidates:
        try:
            attach_stock_context(row, market_context)
        except Exception:
            row["market_context_status"] = "MISSING"
    for row in limit_up_rows:
        try:
            attach_stock_context(row, market_context)
        except Exception:
            row["market_context_status"] = "MISSING"

    OUT.mkdir(parents=True, exist_ok=True)
    candidate_csv = OUT / "实际采集板块AB与收盘涨停交集.csv"
    all_csv = OUT / "实际采集板块全市场逐股筛选结果.csv"
    save_csv(candidate_csv, candidates)
    save_csv(all_csv, all_rows)
    save_csv(OUT / "close_candidates.csv", candidates)
    save_csv(OUT / "limit_up_candidates.csv", limit_up_rows)
    save_csv(OUT / "failed_codes.csv", failed_rows)

    valid_main_rows = sum(1 for row in all_rows if row.get("data_status") == "AVAILABLE")
    failed_count = len(failed_rows)
    overall_status = "PASS" if failed_count == 0 and market_status in {"PASS", "AVAILABLE"} else (
        "PARTIAL" if valid_main_rows > 0 or any(v.get("valid_target_bars", 0) for v in board_data.values())
        else "FAILED"
    )
    report = {
        "trade_date": date, "run_id": run_id, "overall_status": overall_status,
        "selection_policy": "仅处理BOARD_SELECTION指定且存在目标日期日线数据的板块；各板块按自身涨停幅度执行(A OR B) AND 收盘涨停；仅交集为策略候选，另存收盘涨停股；不设置日常覆盖率门槛",
        "candidate_count": len(candidates), "limit_up_pool_count": len(limit_up_rows),
        "analyzed_universe_rows": len(all_rows), "failed_count": failed_count,
        "valid_analyzed_rows": valid_main_rows,
        "board_status": {
            k: {x: y for x, y in v.items() if x != "history"}
            for k, v in board_data.items()
        },
        "market_context": market_context_summary,
        "collection_policy": "Each stock is read at most twice. A stock still missing its exact-date bar is FAIL; valid stocks and other boards continue independently.",
        "email_status": "PENDING_QUALITY_GATE", "archive_status": "PENDING_QUALITY_GATE",
        "strategy_parameters": P,
        "candidates": [{k: v for k, v in c.items() if k != "full_code"} for c in candidates],
    }
    write_json_report(OUT / "four_board_daily_close_report.json", report)
    write_report_markdown(report, OUT)
    try:
        email_draft = build_email_draft(
            date, candidates, board_data, all_rows, candidate_csv, all_csv, market_context_summary
        )
        chart_generation_error = None
    except Exception as exc:
        chart_generation_error = f"{type(exc).__name__}: {exc}"
        from ashare.reporting.lifecycle import save_email_draft
        fallback = {
            "subject": f"A股15:30收盘报告｜{date}",
            "plain_text": f"15:30收盘报告｜{date}\n图表生成遇到错误：{chart_generation_error}\n请查看报告及失败股票清单。",
            "html_text": f"<html><body><h1>15:30收盘报告｜{date}</h1><p>图表生成遇到错误：{chart_generation_error}</p><p>请查看报告及失败股票清单。</p></body></html>",
            "attachments": [(candidate_csv.name, candidate_csv.read_bytes(), "csv")],
        }
        email_draft = save_email_draft(fallback, OUT)
        report["chart_generation_error"] = chart_generation_error
    required_files = [
        "four_board_daily_close_report.json", "report.md",
        "实际采集板块AB与收盘涨停交集.csv", "实际采集板块全市场逐股筛选结果.csv",
        "close_candidates.csv", "limit_up_candidates.csv", "failed_codes.csv",
        "email_body.html", "email_body.txt",
    ]
    quality = finalize_report("daily_close", report, OUT, required_files)
    report["report_quality_status"] = quality["status"]
    notifications_disabled = os.getenv("ASHARE_DISABLE_NOTIFICATIONS", "").lower() in {"1", "true", "yes"}
    delivery_eligible = quality["status"] == "PASS" and valid_main_rows > 0
    if notifications_disabled:
        report["email_status"] = "NOT_SENT_SIMULATION"
    elif delivery_eligible:
        try:
            report["email_status"] = send_email(email_draft)
        except Exception as exc:
            report["email_status"] = "ERROR:" + repr(exc)
    else:
        report["email_status"] = "BLOCKED_QUALITY_FAILED" if quality["status"] != "PASS" else "BLOCKED_INCOMPLETE_DATA"

    # Freeze the final report artifacts before archive; never rewrite them after upload.
    report["archive_status"] = "PENDING"
    write_json_report(OUT / "four_board_daily_close_report.json", report)
    write_report_markdown(report, OUT)
    quality = finalize_report("daily_close", report, OUT, required_files)
    report["report_quality_status"] = quality["status"]
    if quality["status"] == "PASS":
        try:
            archive = archive_report("daily_close", date, run_id, OUT)
            report["archive_status"] = archive["status"]
            record_archive_status(OUT, archive["status"], details=archive)
        except Exception as archive_error:
            record_archive_status(OUT, "FAILED", repr(archive_error))
            report["archive_status"] = "FAILED"
    else:
        report["archive_status"] = "BLOCKED_QUALITY_FAILED"
        record_archive_status(OUT, "BLOCKED_QUALITY_FAILED")
    print(json.dumps({
        k: v for k, v in report.items() if k not in {"candidates", "strategy_parameters"}
    } | {"candidates": report["candidates"]}, ensure_ascii=False, indent=2), flush=True)
    if report["report_quality_status"] != "PASS":
        raise SystemExit("Report quality gate failed; local diagnostic report retained, notification and archive blocked")



if __name__=="__main__": main()
