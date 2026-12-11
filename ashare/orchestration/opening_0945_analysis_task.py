"""09:45 opening-pool analysis, strategy evaluation, report, email and archive."""
from __future__ import annotations

import argparse
import json
import os
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

from ashare.analysis.data_access.daily_bars import load_board_daily_bars
from ashare.analysis.market_context import analyze_market_context, attach_stock_context
from ashare.analysis.opening_0945 import analyze_opening_pool
from ashare.reporting.files import write_csv_rows, write_json_report
from ashare.reporting.opening_collection import build_opening_collection_report
from ashare.reporting.lifecycle import archive_report, finalize_report, record_archive_status
from ashare.storage.paths import data_root, results_root
from ashare.orchestration.run_receipts import current_run_identity, verify_collection_receipt, verify_market_context_receipt
from ashare.strategies.engine import execute_strategy

BJ = timezone(timedelta(hours=8))
BOARDS = ("main_sh", "main_sz")
REQUIRED_FILES = [
    "opening_collection_report.json", "report.md", "opening_bars.csv",
    "failed_codes.csv", "opening_0945_analysis.csv", "email_body.html", "email_body.txt",
]


def _code(value) -> str:
    return str(value or "").split(".")[0].strip().zfill(6)


def _read_csv(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    return pd.read_csv(path, dtype={"code": str}, encoding="utf-8-sig").fillna("").to_dict("records")


def _load_prior_daily(signal_date: str, codes: set[str]) -> tuple[dict[str, dict], list[str]]:
    by_code: dict[str, dict] = {}
    missing: list[str] = []
    if not signal_date or signal_date == "UNKNOWN":
        return by_code, sorted(codes)
    for board in BOARDS:
        try:
            frame = load_board_daily_bars(board, end_date=signal_date)
        except Exception:
            frame = pd.DataFrame()
        if frame.empty:
            continue
        frame = frame.copy()
        frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
        frame = frame[frame["date"].notna() & (frame["date"] <= pd.Timestamp(signal_date))]
        if frame.empty or frame["date"].max().strftime("%Y-%m-%d") != signal_date:
            continue
        for code, group in frame.groupby("code", sort=False):
            normalized = _code(code)
            if normalized in codes:
                latest = group.sort_values("date").iloc[-1].to_dict()
                latest["date"] = pd.Timestamp(latest["date"]).strftime("%Y-%m-%d")
                by_code[normalized] = latest
    missing = sorted(codes - set(by_code))
    return by_code, missing


def run_opening_0945_analysis(trade_date: str | None = None) -> dict:
    trade_date = trade_date or datetime.now(BJ).strftime("%Y-%m-%d")
    identity = current_run_identity()
    run_id = identity["run_id"]
    run_attempt = identity["run_attempt"]
    collection_dir = data_root() / "opening_data" / trade_date / f"run-{run_id}-attempt-{run_attempt}"
    opening_receipt = verify_collection_receipt("opening_0945", trade_date, "opening_bars")
    receipt_valid = opening_receipt.get("verification_status") == "VERIFIED"
    collection_manifest = {}
    collection_manifest_path = collection_dir / "manifest.json"
    bars_source = collection_dir / "opening_bars.csv"
    failures_source = collection_dir / "failed_codes.csv"
    if receipt_valid:
        receipt_details = (opening_receipt.get("receipt") or {}).get("details", {})
        recorded_manifest = receipt_details.get("snapshot_path")
        receipt_paths_match = (
            str(recorded_manifest or "") == str(collection_manifest_path)
            and str(receipt_details.get("bars_path") or "") == str(collection_dir / "opening_bars.csv")
            and str(receipt_details.get("failures_path") or "") == str(collection_dir / "failed_codes.csv")
        )
        if receipt_paths_match:
            try:
                collection_manifest = json.loads(collection_manifest_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                receipt_valid = False
        else:
            receipt_valid = False
    manifest_identity_matches = (
        str(collection_manifest.get("run_id", "")) == run_id
        and str(collection_manifest.get("run_attempt", "")) == run_attempt
        and str(collection_manifest.get("commit_sha", "")) == identity["commit_sha"]
    )
    if not manifest_identity_matches:
        receipt_valid = False
    if receipt_valid:
        bars = _read_csv(bars_source)
        failed_codes = _read_csv(failures_source)
    else:
        bars = []
        failed_codes = []
        collection_manifest = {}
    signal_date = str(collection_manifest.get("signal_date") or "UNKNOWN")
    pool_count = int(collection_manifest.get("pool_count", 0))
    complete_count = int(collection_manifest.get("complete_stock_count", 0))
    failed_count = int(collection_manifest.get("failed_stock_count", 0))
    saved_bar_count = int(collection_manifest.get("saved_bar_count", 0))
    expected_intervals = collection_manifest.get("expected_intervals", [
        "09:30-09:35", "09:35-09:40", "09:40-09:45",
    ])
    collection_status = opening_receipt.get("status") if receipt_valid else "FAIL"

    collect_market = os.getenv("COLLECT_MARKET", "false").strip().lower() in {"1", "true", "yes", "on"}
    market_version = "0945"
    market_receipt = (
        verify_market_context_receipt("opening_0945", trade_date, "0945")
        if collect_market else {"verification_status": "NOT_REQUESTED", "status": "NOT_REQUESTED"}
    )
    market_receipt_valid = collect_market and market_receipt.get("verification_status") == "VERIFIED"
    if market_receipt_valid:
        try:
            market_context = analyze_market_context(trade_date, market_version)
        except Exception as exc:
            market_context = {"status": "FAILED", "snapshot_version": market_version,
                "missing_files": [], "summary": {"error": repr(exc)}, "stock_context": {}}
    elif collect_market:
        market_context = {"status": "FAIL", "snapshot_version": market_version,
            "missing_files": ["current_run_market_receipt_invalid"],
            "summary": {"collection_verification": market_receipt.get("verification_status")},
            "stock_context": {}}
    else:
        market_context = {"status": "NOT_REQUESTED", "snapshot_version": market_version,
            "missing_files": [], "summary": {"status": "NOT_REQUESTED"}, "stock_context": {}}
    market_collection_status = (
        "NOT_REQUESTED" if not collect_market
        else (market_receipt.get("status") if market_receipt_valid else "FAIL")
    )
    market_failed = collect_market and (market_collection_status != "PASS" or market_context.get("status") not in {"PASS", "AVAILABLE"})
    if collect_market and market_failed:
        market_context["status"] = "FAIL"
        market_context["collection_verification"] = market_receipt.get("verification_status")

    codes = {_code(row.get("code")) for row in bars}
    prior_daily_by_code, missing_history = _load_prior_daily(signal_date, codes) if codes and receipt_valid else ({}, [])
    analysis_rows, rejected = analyze_opening_pool(bars, prior_daily_by_code)
    for row in analysis_rows:
        row["prior_history_status"] = "AVAILABLE" if row["code"] in prior_daily_by_code else "MISSING"
        row["data_status"] = "AVAILABLE" if row["code"] in prior_daily_by_code else "PARTIAL"
        strategy_result = execute_strategy("opening_0945", row)
        row["strategy_id"] = strategy_result["strategy_id"]
        row["strategy_status"] = strategy_result["reason"]
        row["strategy_candidate"] = bool(strategy_result["candidate"])
        row["strategy_passed"] = bool(strategy_result["passed"])
        attach_stock_context(row, market_context)

    failure_types = []
    if not receipt_valid or not collection_manifest or failed_count or collection_status != "PASS":
        failure_types.append({
            "type": "opening_5m_bars", "status": "FAIL",
            "collection_status": collection_status,
            "collection_verification": opening_receipt.get("verification_status"),
            "expected_count": pool_count, "covered_count": complete_count,
            "coverage_ratio": complete_count / pool_count if pool_count else None,
            "missing_sources": ["current_run_opening_collection_receipt_invalid"] if not receipt_valid else (["opening_collection_manifest"] if not collection_manifest else []),
            "failed_stock_count": failed_count,
        })
    if missing_history:
        failure_types.append({
            "type": "prior_daily_history", "status": "FAIL",
            "expected_count": len(codes), "covered_count": len(codes) - len(missing_history),
            "coverage_ratio": (len(codes) - len(missing_history)) / len(codes) if codes else None,
            "missing_codes": missing_history,
        })
    if rejected:
        failure_types.append({
            "type": "opening_analysis_rows", "status": "FAIL",
            "expected_count": len(bars), "covered_count": len(analysis_rows),
            "coverage_ratio": len(analysis_rows) / len(bars) if bars else None,
            "rejected": rejected,
        })
    if market_failed:
        summary = market_context.get("summary", {})
        failure_types.append({
            "type": "market_environment_and_sector_quotes", "status": "FAIL",
            "sector_daily_coverage": summary.get("sector_daily_coverage"),
            "industry_sector_daily_coverage": summary.get("industry_sector_daily_coverage"),
            "concept_sector_daily_coverage": summary.get("concept_sector_daily_coverage"),
            "membership_sector_coverage": summary.get("membership_sector_coverage"),
            "missing_files": market_context.get("missing_files", []),
        })
    data_quality_status = "FAIL" if failure_types else "PASS"
    overall_status = (
        "PASS" if data_quality_status == "PASS"
        else ("PARTIAL" if analysis_rows else "FAILED")
    )

    output = results_root("opening-0945") / trade_date / run_id
    output.mkdir(parents=True, exist_ok=True)
    for source, name, header in (
        (bars_source, "opening_bars.csv",
         "trade_date,signal_date,board,code,name,opening_price,bar_start,bar_end,source_timestamp,open,high,low,close,volume,source,record_type\n"),
        (failures_source, "failed_codes.csv",
         "trade_date,board,code,name,status,attempts,missing_bars,error\n"),
    ):
        target = output / name
        if receipt_valid and source.is_file():
            shutil.copy2(source, target)
        else:
            target.write_text(header, encoding="utf-8")
    write_csv_rows(output / "opening_0945_analysis.csv", analysis_rows, exclude_nested=True)

    report_manifest = {
        "trade_date": trade_date, "signal_date": signal_date,
        "run_id": run_id, "run_attempt": run_attempt, "commit_sha": identity["commit_sha"],
        "collection_status": collection_status,
        "collection_verification": opening_receipt.get("verification_status"),
        "collection_receipt": opening_receipt,
        "market_collection_receipt": market_receipt,
        "output_dir": str(collection_dir),
        "pool_count": pool_count, "complete_stock_count": complete_count,
        "failed_stock_count": failed_count, "saved_bar_count": saved_bar_count,
        "expected_intervals": expected_intervals,
    }
    collection_selection = {
        "collect_market": collect_market, "collect_intraday": True,
        "market_context_version": market_version,
        "pool_scope": "prior_session_main_board_limit_up",
    }
    market_report_context = {
        "status": market_context.get("status", "MISSING"),
        "collection_status": market_collection_status,
        "snapshot_version": market_context.get("snapshot_version", market_version),
        "summary": market_context.get("summary", {}),
        "missing_files": market_context.get("missing_files", []),
    }
    report, draft = build_opening_collection_report(
        report_manifest, output,
        analysis_rows=analysis_rows,
        market_context=market_report_context,
        data_quality_status=data_quality_status,
        failure_types=failure_types,
        strategy_status="PENDING_RULES",
        collection_selection=collection_selection,
        overall_status=overall_status,
    )
    report["analysis_rejected_rows"] = rejected
    report["prior_history_missing_codes"] = missing_history
    report["collection_manifest"] = str(collection_manifest_path) if collection_manifest else None
    report["run_id"] = run_id
    report["run_attempt"] = run_attempt
    report["commit_sha"] = identity["commit_sha"]
    report["collection_status"] = collection_status
    report["collection_verification"] = opening_receipt.get("verification_status")
    report["market_collection_receipt"] = market_receipt
    report["market_context_status"] = market_context.get("status", "MISSING")
    quality = finalize_report("opening_collection", report, output, REQUIRED_FILES)
    report["report_quality_status"] = quality["status"]

    notifications_disabled = os.getenv("ASHARE_DISABLE_NOTIFICATIONS", "").lower() in {"1", "true", "yes"}
    if quality["status"] != "PASS":
        email_status = "BLOCKED_REPORT_QUALITY_FAILED"
        archive_status = "BLOCKED_REPORT_QUALITY_FAILED"
        record_archive_status(output, archive_status)
    else:
        if notifications_disabled:
            email_status = "NOT_SENT_SIMULATION"
        else:
            try:
                from ashare.notifications.opening_collection import send_email
                email_status = send_email(draft)
            except Exception as exc:
                email_status = "ERROR:" + repr(exc)
        report["email_status"] = email_status
        try:
            archive = archive_report("opening_collection", trade_date, run_id, output)
            archive_status = archive.get("status", "FAILED")
            record_archive_status(output, archive_status, archive.get("error"), archive)
        except Exception as exc:
            archive_status = "FAILED"
            record_archive_status(output, archive_status, repr(exc))
    report["email_status"] = email_status
    report["archive_status"] = archive_status
    write_json_report(output / "opening_collection_report.json", report)
    summary = {
        "trade_date": trade_date, "signal_date": signal_date,
        "overall_status": overall_status, "data_quality_status": data_quality_status,
        "market_collection_status": market_collection_status,
        "collection_status": collection_status,
        "collection_verification": opening_receipt.get("verification_status"),
        "run_id": run_id, "run_attempt": run_attempt, "commit_sha": identity["commit_sha"],
        "pool_count": pool_count, "complete_stock_count": complete_count,
        "failed_stock_count": failed_count, "analysis_count": len(analysis_rows),
        "strategy_status": "PENDING_RULES", "report_quality_status": quality["status"],
        "email_status": email_status, "archive_status": archive_status,
        "report_dir": str(output), "collection_dir": str(collection_dir),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)
    return {**summary, "exit_code": 0 if quality["status"] == "PASS" else 2}


def main(argv: list[str] | None = None) -> int:
    from ashare.orchestration.collection_task import normalize_trade_date
    parser = argparse.ArgumentParser(description="Analyze 09:45 first-three-bar snapshots, apply registered strategy status and deliver report.")
    parser.add_argument("--trade-date", default=os.getenv("TRADE_DATE"))
    args = parser.parse_args(argv)
    return int(run_opening_0945_analysis(normalize_trade_date(args.trade_date))["exit_code"])


if __name__ == "__main__":
    raise SystemExit(main())
