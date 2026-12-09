"""09:26 auction analysis, quality-gated notification and archive orchestration.

This task reads only the persisted inputs produced by the preceding 09:26
collection stage. It analyzes and reports once, sends only after complete
input/report gates pass, then archives the same report artifacts. It never
collects market data or runs backtests.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from ashare.analysis.contracts import AuctionInput, DataVersion
from ashare.analysis.auction import analyze_auction_input
from ashare.analysis.data_access.daily_bars import load_board_daily_bars
from ashare.reporting.files import write_csv_rows, write_json_report
from ashare.reporting.auction import build_auction_report
from ashare.storage.paths import data_root, results_root
from ashare.strategies.engine import execute_strategy
from ashare.strategies.outputs import to_report_payloads

BJ = timezone(timedelta(hours=8))
BOARDS = ("main_sh", "main_sz")


def _code(value: Any) -> str:
    raw = str(value or "").strip().upper()
    if "." in raw:
        left, right = raw.split(".", 1)
        if left in {"SH", "SZ"}:
            raw = right
        elif right in {"SH", "SZ"}:
            raw = left
        else:
            raw = right
    return raw.zfill(6)


def _read_csv(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    return pd.read_csv(path, dtype={"code": str}, encoding="utf-8-sig").fillna("").to_dict("records")


def _read_json(path: Path) -> dict:
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _latest_prior_ab_candidates(signal_date: str) -> tuple[list[dict], str | None]:
    """Find the 15:30 close task output for the exact prior signal date."""
    close_root = results_root("four-board-daily-close").parent
    matches = []
    if close_root.is_dir():
        for folder in close_root.iterdir():
            candidate = folder / "close_candidates.csv"
            report = folder / "four_board_daily_close_report.json"
            if not folder.is_dir() or not candidate.is_file() or not report.is_file():
                continue
            try:
                metadata = json.loads(report.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if str(metadata.get("trade_date", "")) == signal_date:
                matches.append((candidate.stat().st_mtime, candidate))
    if not matches:
        return [], None
    path = max(matches, key=lambda item: item[0])[1]
    rows = _read_csv(path)
    normalized = []
    for row in rows:
        code = _code(row.get("code") or row.get("full_code"))
        board = str(row.get("board", "")).strip()
        # Reporting writes a message-only marker when the prior A/B pool is empty.
        if not board or code == "000000":
            continue
        normalized.append({
            **row,
            "signal_date": signal_date,
            "code": code,
            "board": board,
            "pattern_A": row.get("pattern_A", row.get("pattern_a", False)),
            "pattern_B": row.get("pattern_B", row.get("pattern_b", False)),
        })
    return normalized, str(path)


def _load_prior_history(signal_date: str, codes: set[str]) -> tuple[dict[str, list[dict]], dict[str, str]]:
    """Load each board independently; one missing board/history must not abort other stocks."""
    histories: dict[str, list[dict]] = {}
    board_dates: dict[str, str] = {}
    for board in BOARDS:
        try:
            frame = load_board_daily_bars(board, end_date=signal_date)
        except Exception:
            board_dates[board] = "UNAVAILABLE"
            continue
        if frame.empty:
            board_dates[board] = "UNAVAILABLE"
            continue
        frame = frame.copy()
        frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
        frame = frame.loc[frame["date"] <= pd.Timestamp(signal_date)]
        if frame.empty:
            board_dates[board] = "UNAVAILABLE"
            continue
        latest = frame["date"].max().strftime("%Y-%m-%d")
        board_dates[board] = latest
        if latest != signal_date:
            continue
        for code, group in frame.groupby("code"):
            normalized = _code(code)
            if normalized in codes:
                histories[normalized] = group.sort_values("date").to_dict("records")
    return histories, board_dates


def run_auction_analysis(trade_date: str | None = None) -> dict:
    trade_date = trade_date or datetime.now(BJ).strftime("%Y-%m-%d")
    auction_dir = data_root() / "auction_daily"
    final_path = auction_dir / f"{trade_date}_final.csv"
    final_records = _read_csv(final_path)

    signal_dates = {str(row.get("signal_date", ""))[:10] for row in final_records if row.get("signal_date")}
    if len(signal_dates) > 1:
        raise RuntimeError(f"Auction final file contains multiple signal dates: {sorted(signal_dates)}")
    if signal_dates:
        signal_date = next(iter(signal_dates))
    else:
        # Resolve the prior session from persisted main-board daily bars only.
        latest_dates = []
        for board in BOARDS:
            frame = load_board_daily_bars(board, end_date=trade_date)
            frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
            prior = frame.loc[frame["date"] < pd.Timestamp(trade_date), "date"]
            if prior.empty:
                raise FileNotFoundError(f"No prior daily bars for {board} before {trade_date}")
            latest_dates.append(prior.max().strftime("%Y-%m-%d"))
        if len(set(latest_dates)) != 1:
            raise RuntimeError(f"Main-board prior daily dates differ: {latest_dates}")
        signal_date = latest_dates[0]

    pool_path = auction_dir / f"{signal_date}_pool.csv"
    prior_pool = _read_csv(pool_path)
    ab_candidates, ab_path = _latest_prior_ab_candidates(signal_date)
    codes = {_code(row.get("code")) for row in prior_pool}
    codes.update(_code(row.get("code")) for row in final_records)
    history_load_error = ""
    if codes:
        try:
            histories, board_dates = _load_prior_history(signal_date, codes)
        except Exception as exc:
            histories, board_dates = {}, {}
            history_load_error = f"{type(exc).__name__}: {exc}"
    else:
        histories, board_dates = {}, {}

    pool_keys = {(str(row.get("board", "")), _code(row.get("code"))) for row in prior_pool}
    final_keys = {(str(row.get("board", "")), _code(row.get("code"))) for row in final_records}
    missing_final_keys = pool_keys - final_keys
    incomplete_final_rows = [row for row in final_records if str(row.get("row_status", "")) != "COMPLETE"]
    missing_history_codes = sorted(codes - set(histories))
    collector_report_path = auction_dir / f"{trade_date}_report.json"
    collector_report = _read_json(collector_report_path) if collector_report_path.exists() else {}
    raw_snapshot_status = collector_report.get("raw_snapshot_status", "UNKNOWN")
    raw_snapshot_status_counts = collector_report.get("raw_snapshot_status_counts", {})

    missing_sources = []
    if not final_path.is_file() and prior_pool:
        missing_sources.append("auction_final_0926")
    if not pool_path.is_file():
        missing_sources.append("prior_limit_up_pool")
    if ab_path is None:
        missing_sources.append("prior_ab_candidates")
    if missing_final_keys or incomplete_final_rows:
        missing_sources.append("auction_final_rows_incomplete")
    if raw_snapshot_status not in {"COMPLETE", "EMPTY_POOL"}:
        missing_sources.append("auction_raw_snapshots_incomplete")
    if missing_history_codes:
        missing_sources.append("prior_daily_history_incomplete")

    critical_file_missing = not pool_path.is_file()
    source_complete = (
        not critical_file_missing and ab_path is not None
        and not missing_final_keys and not incomplete_final_rows
        and not missing_history_codes
        and raw_snapshot_status in {"COMPLETE", "EMPTY_POOL"}
    )
    completeness_status = (
        "MISSING" if critical_file_missing
        else ("AVAILABLE" if source_complete else "PARTIAL")
    )
    version = DataVersion(
        trade_date=trade_date,
        decision_time="09:26",
        snapshot_version="0926",
        source="persisted AKShare 09:26 final records + frozen prior-session pool + saved daily bars",
        completeness_status=completeness_status,
        missing_sources=tuple(missing_sources),
        manifest_id=f"auction-analysis:{trade_date}:{signal_date}",
    )
    request = AuctionInput(
        version=version,
        auction_records=final_records,
        prior_limit_up_pool=prior_pool,
        prior_ab_candidates=ab_candidates,
        prior_daily_history_by_code=histories,
    )

    analysis_error = None
    try:
        analysis = analyze_auction_input(request)
    except Exception as exc:
        analysis_error = f"{type(exc).__name__}: {exc}"
        analysis = analyze_auction_input(
            request, market_context={"status": "MISSING", "summary": {}, "error": analysis_error}
        )
    strategy_results = execute_strategy("auction_next_day", request)
    strategy_rows = to_report_payloads(strategy_results)
    strategy_by_key = {(str(row.get("board", "")), _code(row.get("code"))): row for row in strategy_rows}
    combined = []
    for row in analysis.get("stock_analysis", []):
        key = (str(row.get("board", "")), _code(row.get("code")))
        strategy_row = dict(strategy_by_key.get(key, {}))
        if (
            str(row.get("row_status", "")) != "COMPLETE"
            or str(row.get("prior_history_status", "")) != "AVAILABLE"
        ):
            strategy_row.update({
                "strategy_input_status": "NOT_EVALUATED_DATA_INCOMPLETE",
                "ab_pattern_eligible": False,
                "ab_pattern_strategy_status": "NOT_EVALUATED_DATA_INCOMPLETE",
                "ordinary_limit_up_strategy_status": "NOT_EVALUATED_DATA_INCOMPLETE",
                "buy_decision": "NOT_EVALUATED_DATA_INCOMPLETE",
                "auction_score": None,
                "score_status": "NOT_EVALUATED",
                "strategy_reason": "Auction record or exact prior-session daily history is incomplete.",
            })
        combined.append({**row, **strategy_row})
    # Preserve every frozen pool member even when no final 09:26 row was saved.
    prior_by_key = {
        (str(row.get("board", "")), _code(row.get("code"))): row
        for row in prior_pool
    }
    for key in sorted(missing_final_keys):
        source = prior_by_key.get(key, {})
        combined.append({
            "trade_date": trade_date, "signal_date": signal_date,
            "board": key[0], "code": key[1],
            "name": source.get("name", ""),
            "row_status": "FAIL", "data_status": "FAIL",
            "data_error": "No persisted 09:26 final row after the bounded collection attempts",
            "strategy_input_status": "NOT_EVALUATED",
            "prior_history_status": "AVAILABLE" if key[1] in histories else "MISSING_OR_INVALID",
        })

    market_status = str(analysis.get("market_context_status", "MISSING"))
    final_missing_sources = list(version.missing_sources)
    if market_status not in ("AVAILABLE", "PASS"):
        final_missing_sources.append("market_context_0926")
    if analysis_error:
        final_missing_sources.append("auction_analysis_market_context_error")
    complete = version.completeness_status == "AVAILABLE" and market_status in ("AVAILABLE", "PASS")
    overall_status = "AVAILABLE" if complete else ("MISSING" if version.completeness_status == "MISSING" else "PARTIAL")
    out = results_root("auction-analysis")
    out.mkdir(parents=True, exist_ok=True)
    json_path = out / "auction_analysis.json"
    csv_path = out / "auction_analysis.csv"
    manifest_path = out / "manifest.json"
    report = {
        "trade_date": trade_date,
        "signal_date": signal_date,
        "decision_time": "09:26",
        "business_signal_time": "09:25",
        "status": overall_status,
        "input_completeness_status": version.completeness_status,
        "missing_sources": final_missing_sources,
        "market_context_status": market_status,
        "market_context_summary": analysis.get("market_context_summary", {}),
        "source_files": {
            "auction_final": str(final_path),
            "auction_collection_report": str(collector_report_path) if collector_report_path.exists() else None,
            "prior_limit_up_pool": str(pool_path),
            "prior_ab_candidates": ab_path,
        },
        "prior_daily_dates_by_board": board_dates,
        "input_quality": {
            "empty_pool_expected": len(prior_pool) == 0,
            "pool_keys": len(pool_keys),
            "final_record_keys": len(final_keys),
            "missing_final_pool_rows": len(missing_final_keys),
            "incomplete_final_rows": len(incomplete_final_rows),
            "raw_snapshot_status": raw_snapshot_status,
            "raw_snapshot_status_counts": raw_snapshot_status_counts,
            "missing_prior_history_codes": missing_history_codes,
            "prior_history_load_error": history_load_error,
        },
        "failed_count": sum(
            1 for row in combined
            if str(row.get("row_status", "")) != "COMPLETE"
            or str(row.get("prior_history_status", "AVAILABLE")) != "AVAILABLE"
        ),
        "counts": {
            "auction_records": len(final_records),
            "incomplete_auction_records": len(incomplete_final_rows),
            "prior_limit_up_pool": len(prior_pool),
            "prior_ab_candidates": len(ab_candidates),
            "prior_history_codes": len(histories),
            "analyzed_stocks": len(combined),
            "strategy_input_ready": sum(row.get("strategy_input_status") == "READY_FOR_CONTEXTUAL_EVALUATION" for row in combined),
        },
        "analysis": analysis,
        "strategy_input": strategy_rows,
        "notification": "NOT_SENT",
        "backtest": "NOT_RUN_BY_DESIGN",
    }
    write_json_report(json_path, report)
    write_csv_rows(csv_path, combined, exclude_nested=True)
    manifest = {
        "trade_date": trade_date, "signal_date": signal_date, "status": overall_status,
        "json_file": str(json_path), "csv_file": str(csv_path),
        "source_files": report["source_files"], "missing_sources": final_missing_sources,
    }
    write_json_report(manifest_path, manifest)
    run_id = os.getenv("ASHARE_RUN_ID") or f"local-{trade_date}-{datetime.now(BJ).strftime('%H%M%S')}"
    os.environ.setdefault("ASHARE_RUN_ID", run_id)
    report_out = results_root("auction-report") / trade_date / run_id
    failure_rows = [
        {
            "trade_date": trade_date,
            "signal_date": signal_date,
            "board": row.get("board", ""),
            "code": _code(row.get("code")),
            "name": row.get("name", ""),
            "status": "FAIL",
            "error": row.get("data_error") or row.get("prior_history_error") or "Incomplete 09:26 input",
        }
        for row in combined
        if str(row.get("row_status", "")) != "COMPLETE"
        or str(row.get("prior_history_status", "AVAILABLE")) != "AVAILABLE"
    ]
    report_artifacts = build_auction_report(
        trade_date, combined, report_out,
        market_context={
            "status": market_status,
            "snapshot_version": "0926",
            "source": version.source,
            "summary": analysis.get("market_context_summary", {}),
            "input_completeness_status": version.completeness_status,
            "missing_sources": final_missing_sources,
        },
        failure_rows=failure_rows,
    )
    quality_status = (report_artifacts.get("report_quality") or {}).get("status")
    delivery_eligible = quality_status == "PASS" and overall_status in {"AVAILABLE", "PARTIAL"}
    notifications_disabled = os.getenv("ASHARE_DISABLE_NOTIFICATIONS", "").lower() in {"1", "true", "yes"}
    if notifications_disabled:
        notification_status = "NOT_SENT_SIMULATION"
    elif delivery_eligible:
        from ashare.notifications.auction import notify_auction_report
        try:
            notification_status = notify_auction_report(report_artifacts["email_draft"], enabled=True)
        except Exception as notification_error:
            notification_status = "ERROR:" + repr(notification_error)
    else:
        notification_status = "BLOCKED_INCOMPLETE_DATA" if quality_status == "PASS" else "BLOCKED_QUALITY_GATE"
    report_artifacts.pop("email_draft", None)
    report_artifacts["notification_status"] = notification_status
    report_artifacts["report_quality_status"] = quality_status
    report_artifacts["archive_status"] = "PENDING"
    persisted_report = dict(report_artifacts)
    persisted_report.pop("report_quality", None)
    write_json_report(Path(report_artifacts["json_report"]), persisted_report)

    # Recompute the immutable artifact manifest after final notification metadata
    # is written, and do not rewrite report files after the archive is committed.
    from ashare.reporting.lifecycle import archive_report, finalize_report, record_archive_status
    required_files = [
        "auction_full_pool_analysis.csv", "auction_analysis_report.json",
        "auction_report_body.html", "email_body.html", "email_body.txt",
        "failed_codes.csv",
    ]
    final_quality = finalize_report("auction", report_artifacts, report_out, required_files)
    quality_status = final_quality["status"]
    report_artifacts["report_quality_status"] = quality_status
    run_id = os.getenv("ASHARE_RUN_ID") or f"local-{trade_date}-{datetime.now(BJ).strftime('%H%M%S')}"
    try:
        archive_result = archive_report("auction", trade_date, run_id, report_out) if quality_status == "PASS" else {"status": "BLOCKED_QUALITY_GATE"}
        if quality_status != "PASS":
            record_archive_status(report_out, "BLOCKED_QUALITY_GATE")
        else:
            record_archive_status(report_out, archive_result["status"], details=archive_result)
        report_artifacts["archive_status"] = archive_result["status"]
    except Exception as archive_error:
        record_archive_status(report_out, "FAILED", repr(archive_error))
        report_artifacts["archive_status"] = "FAILED"
    result = {
        "trade_date": trade_date, "signal_date": signal_date, "status": overall_status,
        "record_count": len(final_records), "analyzed_count": len(combined),
        "market_context_status": market_status, "missing_sources": final_missing_sources,
        "json_file": str(json_path), "csv_file": str(csv_path), "manifest_file": str(manifest_path),
        "notification": notification_status, "backtest": "NOT_RUN_BY_DESIGN",
        "report_dir": str(report_out), "report_quality": quality_status,
        "archive_status": report_artifacts.get("archive_status"),
    }
    print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
    return result


def main(argv: list[str] | None = None) -> int:
    import argparse
    parser = argparse.ArgumentParser(description="Analyze persisted 09:26 auction data and deliver only after quality gates pass.")
    parser.add_argument("--trade-date", default=os.getenv("TRADE_DATE"))
    args = parser.parse_args(argv)
    result = run_auction_analysis(args.trade_date)
    return 0 if result.get("report_quality") == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
