#!/usr/bin/env python3
"""Collect current-day pre-open snapshots for prior-session main-board limit-ups.

The collector intentionally stores only 09:15-09:25 snapshots from
AKShare stock_zh_a_hist_pre_min_em. It does not reconstruct historical auctions.
"""
import json
import math
import os
import re
import sys
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

from ashare.storage.paths import data_root
from ashare.collectors.preparation.auction_pool import latest_prior_main_board_daily_dates
from ashare.collectors.trading_status import fetch_trading_statuses

BJ = timezone(timedelta(hours=8))
DATA_ROOT = data_root()
OUT_DIR = DATA_ROOT / "auction_daily"
BOARDS = ("main_sh", "main_sz")
EXPECTED_TIMES = {f"09:{m:02d}" for m in range(15, 26)}
SUPPLEMENTAL_TIMES = {"09:26"}
SOURCE = "AKShare.stock_zh_a_hist_pre_min_em"
MAX_REQUEST_ATTEMPTS = 4


def now_bj():
    return datetime.now(BJ)


def _is_one(value):
    """Treat numeric/string representations of 1 consistently (e.g. 1, 1.0, '1.0')."""
    if isinstance(value, bool):
        return value
    try:
        return float(str(value).strip()) == 1.0
    except (TypeError, ValueError):
        return str(value).strip().lower() in {"true", "yes", "y"}


def normalize_auction_rows(df, stock, trade_date, collected_at):
    if df is None or df.empty:
        return pd.DataFrame(), {"status": "empty", "rows": 0, "times": []}
    time_col = next((c for c in ("时间", "日期", "成交时间", "time", "datetime") if c in df.columns), None)
    if time_col is None:
        raise RuntimeError(f"No recognizable time column; columns={list(df.columns)}")
    raw_time = df[time_col].astype(str).str.strip()
    parsed = pd.to_datetime(raw_time, errors="coerce")
    # Some provider responses may expose clock-only values.
    if parsed.isna().all():
        parsed = pd.to_datetime(trade_date + " " + raw_time, errors="coerce")
    valid = parsed.notna()
    clock = parsed.dt.strftime("%H:%M")
    mask = valid & (parsed.dt.strftime("%Y-%m-%d") == trade_date) & clock.isin(EXPECTED_TIMES | SUPPLEMENTAL_TIMES)
    result = df.loc[mask].copy()
    if result.empty:
        return result, {"status": "no_auction_rows_for_trade_date", "rows": 0, "times": []}
    result.insert(0, "trade_date", trade_date)
    result.insert(1, "board", stock["board"])
    result.insert(2, "code", stock["code"])
    result.insert(3, "name", stock["name"])
    result["source"] = SOURCE
    result["collected_at_bj"] = collected_at
    times = sorted(set(parsed.loc[mask].dt.strftime("%H:%M")))
    core_times = set(times) & EXPECTED_TIMES
    missing = sorted(EXPECTED_TIMES - core_times)
    status = "complete" if not missing else "partial"
    return result, {
        "status": status, "rows": len(result), "times": times,
        "missing_times": missing, "supplemental_0926_present": "09:26" in times
    }




def _numeric(value):
    try:
        if value is None or str(value).strip() in ("", "-", "None", "nan"):
            return None
        result = float(str(value).replace(",", "").strip())
        return result if math.isfinite(result) else None
    except (TypeError, ValueError):
        return None


def standardize_final_result(rows, stock, trade_date, collected_at, source_status=None):
    """Build one auditable 09:26-source final-result record per pool stock.

    The provider timestamp remains 09:26; the business signal time remains 09:25.
    No unsupported matched/unmatched or virtual-auction fields are inferred.
    """
    record = {
        "trade_date": trade_date,
        "signal_date": stock.get("signal_date", ""),
        "board": stock.get("board", ""),
        "code": str(stock.get("code", "")).zfill(6),
        "name": stock.get("name", ""),
        "source": SOURCE,
        "source_timestamp": "09:26",
        "business_signal_time": "09:25",
        "record_type": "auction_final_result_source_0926",
        "auction_price": "",
        "auction_volume": "",
        "auction_volume_unit": "lots",
        "auction_amount": "",
        "auction_amount_unit": "UNVERIFIED",
        "previous_close": stock.get("previous_close", ""),
        "previous_volume_shares": stock.get("previous_volume_shares", ""),
        "auction_volume_shares": "",
        "auction_volume_to_prevday_pct": "",
        "auction_change_pct": "",
        "price_field_check": "NOT_CHECKED",
        "unmatched_volume": "",
        "unmatched_side": "",
        "unsupported_fields": "unmatched_volume,unmatched_side,virtual_match_price,virtual_match_volume",
        "raw_fields_json": "",
        "row_status": "MISSING_TARGET_BAR",
        "error": "",
        "status_source": "",
        "tradestatus": "",
        "request_count": 0,
        "retry_count": 0,
        "collected_at": collected_at,
        "available_at": collected_at,
    }
    special_statuses = {
        "SUSPENDED", "NO_TRADE_RECORD", "REQUEST_FAILED", "PARSE_FAILED",
        "MISSING_TARGET_BAR", "UNKNOWN_STATUS_NO_AUCTION_RECORD",
        "UNKNOWN_STATUS_MISSING_0926", "SOURCE_SCHEMA_ERROR",
    }
    if rows is None or rows.empty:
        status_map = {
            "error": "REQUEST_FAILED",
            "empty": "MISSING_TARGET_BAR",
            "no_auction_rows_for_trade_date": "NO_TRADE_RECORD",
            "suspended": "SUSPENDED",
            "no_trade_record": "NO_TRADE_RECORD",
            "request_failed": "REQUEST_FAILED",
            "parse_failed": "PARSE_FAILED",
            "missing_target_bar": "MISSING_TARGET_BAR",
            "unknown_status_no_auction_record": "UNKNOWN_STATUS_NO_AUCTION_RECORD",
            "unknown_status_missing_0926": "UNKNOWN_STATUS_MISSING_0926",
        }
        record["row_status"] = status_map.get(source_status, source_status if source_status in special_statuses else "MISSING_TARGET_BAR")
        record["error"] = "No usable 09:26 provider row"
        return record
    if "时间" not in rows.columns:
        record["row_status"] = "SOURCE_SCHEMA_ERROR"
        record["error"] = "Missing provider time column 时间"
        return record

    times = pd.to_datetime(rows["时间"].astype(str), errors="coerce")
    selected = rows.loc[times.dt.strftime("%H:%M") == "09:26"]
    if selected.empty:
        record["row_status"] = source_status if source_status in special_statuses else "MISSING_TARGET_BAR"
        record["error"] = "Provider response has no 09:26 row"
        return record
    if len(selected) > 1:
        record["row_status"] = "ANOMALOUS_DUPLICATE_0926"
        record["error"] = f"Provider returned {len(selected)} rows for 09:26"
        return record

    source_row = selected.iloc[0].to_dict()
    record["source_timestamp"] = str(source_row.get("时间", "09:26"))
    record["raw_fields_json"] = json.dumps(
        {str(k): (None if pd.isna(v) else str(v)) for k, v in source_row.items()},
        ensure_ascii=False,
        sort_keys=True,
    )
    close_price = _numeric(source_row.get("收盘"))
    latest_price = _numeric(source_row.get("最新价"))
    if close_price is None or latest_price is None or close_price <= 0 or latest_price <= 0:
        record["row_status"] = "ANOMALOUS_MISSING_PRICE"
        record["error"] = "09:26 收盘/最新价 missing or non-positive"
        return record
    if abs(close_price - latest_price) > 0.001:
        record["row_status"] = "ANOMALOUS_PRICE_FIELD_CONFLICT"
        record["price_field_check"] = "MISMATCH"
        record["error"] = f"09:26 收盘={close_price} differs from 最新价={latest_price}"
        return record

    volume = _numeric(source_row.get("成交量"))
    amount = _numeric(source_row.get("成交额"))
    previous_close = _numeric(stock.get("previous_close"))
    previous_volume_shares = _numeric(stock.get("previous_volume_shares"))
    if volume is None or volume < 0:
        record["row_status"] = "ANOMALOUS_VOLUME"
        record["error"] = "09:26 成交量 missing or negative"
        return record
    if amount is None or amount < 0:
        record["row_status"] = "ANOMALOUS_AMOUNT"
        record["error"] = "09:26 成交额 missing or negative"
        return record
    if previous_close is None or previous_close <= 0:
        record["row_status"] = "ANOMALOUS_PREVIOUS_CLOSE"
        record["error"] = "Previous-session close missing or non-positive"
        return record
    if previous_volume_shares is None or previous_volume_shares <= 0:
        record["row_status"] = "ANOMALOUS_PREVIOUS_VOLUME"
        record["error"] = "Previous-session BaoStock volume (shares) missing or non-positive"
        return record

    auction_volume_shares = volume * 100.0
    record.update({
        "auction_price": close_price,
        "auction_volume": volume,
        "auction_volume_shares": auction_volume_shares,
        "auction_volume_to_prevday_pct": round(auction_volume_shares / previous_volume_shares * 100.0, 6),
        "auction_amount": amount,
        "auction_change_pct": round((close_price / previous_close - 1) * 100, 6),
        "price_field_check": "MATCH",
        "row_status": "COMPLETE",
    })
    return record


def persist_final_result_records(path, records):
    """Persist one row per pool stock without downgrading an existing complete row."""
    by_key = {}
    if path.exists():
        old = pd.read_csv(path, dtype={"code": str}, encoding="utf-8-sig")
        for row in old.to_dict("records"):
            by_key[(str(row.get("trade_date", "")), str(row.get("board", "")),
                    str(row.get("code", "")).zfill(6))] = row
    for row in records:
        key = (str(row.get("trade_date", "")), str(row.get("board", "")),
               str(row.get("code", "")).zfill(6))
        existing = by_key.get(key)
        if existing and existing.get("row_status") in {"COMPLETE", "SUSPENDED"} and row.get("row_status") not in {"COMPLETE", "SUSPENDED"}:
            continue
        by_key[key] = row
    if not by_key:
        return 0
    output = pd.DataFrame(by_key.values()).sort_values(["board", "code"])
    output.to_csv(path, index=False, encoding="utf-8-sig")
    return len(output)


def fetch_one(ak, stock, trade_date, collected_at):
    last_error = None
    last_rows, last_audit = pd.DataFrame(), {}
    delays = (1, 2, 3)
    for attempt in range(1, MAX_REQUEST_ATTEMPTS + 1):
        try:
            df = ak.stock_zh_a_hist_pre_min_em(symbol=stock["code"])
            rows, audit = normalize_auction_rows(df, stock, trade_date, collected_at)
            audit["attempts"] = attempt
            audit["retries"] = attempt - 1
            last_rows, last_audit = rows, audit
            if audit.get("status") == "complete" and audit.get("supplemental_0926_present"):
                return rows, audit
        except Exception as exc:
            last_error = f"{type(exc).__name__}: {exc}"
        if attempt < MAX_REQUEST_ATTEMPTS:
            time.sleep(delays[attempt - 1])
    if last_audit:
        last_audit["attempts"] = MAX_REQUEST_ATTEMPTS
        last_audit["retries"] = MAX_REQUEST_ATTEMPTS - 1
        if last_audit.get("status") == "complete" and not last_audit.get("supplemental_0926_present"):
            last_audit["status"] = "partial"
            last_audit["missing_target"] = "09:26"
            last_audit["error"] = "09:26 source row missing after bounded retries"
        if last_error:
            last_audit["last_request_error"] = last_error
        return last_rows, last_audit
    return pd.DataFrame(), {
        "status": "error", "rows": 0, "error": last_error or "no_provider_response",
        "attempts": MAX_REQUEST_ATTEMPTS, "retries": MAX_REQUEST_ATTEMPTS - 1,
    }


def main(trade_date: str | None = None):
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    trade_date = trade_date or os.getenv("TRADE_DATE", now_bj().strftime("%Y-%m-%d"))
    current = now_bj()
    if trade_date != current.strftime("%Y-%m-%d"):
        raise RuntimeError(f"This endpoint is current-day only; TRADE_DATE must be Beijing today ({current:%Y-%m-%d})")
    if current.hour * 60 + current.minute < 9 * 60 + 26:
        raise RuntimeError("Run after 09:26 Beijing time so the 09:25 snapshot has settled")

    # Read only the previous session date, then load the immutable pool frozen
    # after that session's 15:30 daily-bar collection. Never rebuild the pool here.
    prior_dates = latest_prior_main_board_daily_dates(trade_date)
    signal_date = next(iter(set(prior_dates.values())))
    pool_path = OUT_DIR / f"{signal_date}_pool.csv"
    if not pool_path.is_file():
        raise FileNotFoundError(
            f"Required 15:30 prior-session auction pool is missing: {pool_path}"
        )
    pool_frame = pd.read_csv(pool_path, dtype={"code": str}, encoding="utf-8-sig")
    if not pool_frame.empty and set(pool_frame["signal_date"].astype(str)) != {signal_date}:
        raise RuntimeError(f"Auction pool signal_date mismatch in {pool_path}")
    pool = pool_frame.to_dict("records")
    for stock in pool:
        stock["trade_date"] = trade_date
    collected_at = now_bj().isoformat(timespec="seconds")

    import akshare as ak
    records = []
    stock_audits = []
    rows_by_code = {}
    audits_by_code = {}
    for i, stock in enumerate(pool, 1):
        rows, audit = fetch_one(ak, stock, trade_date, collected_at)
        if not rows.empty:
            records.append(rows)
        code = str(stock["code"]).zfill(6)
        rows_by_code[code] = rows
        audits_by_code[code] = audit
        stock_audits.append({"board": stock["board"], "code": code, "name": stock["name"], **audit})
        print(f"[{i}/{len(pool)}] {code} {stock['name']}: {audit['status']} rows={audit['rows']} attempts={audit.get('attempts', 0)}", flush=True)
        time.sleep(0.25)

    # Resolve only missing 09:26 records. A status lookup timeout/no-row remains UNKNOWN.
    status_candidates = [
        str(stock["code"]).zfill(6) for stock in pool
        if not audits_by_code[str(stock["code"]).zfill(6)].get("supplemental_0926_present")
        and audits_by_code[str(stock["code"]).zfill(6)].get("status") in {"empty", "no_auction_rows_for_trade_date", "partial"}
    ]
    status_map = fetch_trading_statuses(status_candidates, trade_date, timeout_seconds=30) if status_candidates else {}
    stock_audit_by_code = {str(item.get("code", "")).zfill(6): item for item in stock_audits}
    final_result_records = []
    for stock in pool:
        code = str(stock["code"]).zfill(6)
        rows, audit = rows_by_code[code], audits_by_code[code]
        lookup = status_map.get(code, {})
        source_status = audit.get("status", "error")
        if source_status == "error":
            error_text = str(audit.get("error", ""))
            source_status = "parse_failed" if "No recognizable time column" in error_text or "Missing provider time column" in error_text else "request_failed"
        elif not audit.get("supplemental_0926_present"):
            if lookup.get("status") == "SUSPENDED":
                source_status = "suspended"
            elif lookup.get("status") == "TRADING":
                source_status = "no_trade_record" if rows.empty else "missing_target_bar"
            else:
                source_status = "unknown_status_no_auction_record" if rows.empty else "unknown_status_missing_0926"
        final_record = standardize_final_result(rows, stock, trade_date, collected_at, source_status)
        final_record.update({
            "request_count": int(audit.get("attempts", 0) or 0),
            "retry_count": int(audit.get("retries", 0) or 0),
            "status_source": lookup.get("source", ""),
            "tradestatus": lookup.get("tradestatus", ""),
        })
        if lookup:
            audit["status_lookup"] = lookup
        audit["data_status"] = final_record["row_status"]
        audit["status_source"] = lookup.get("source", "")
        audit["tradestatus"] = lookup.get("tradestatus", "")
        audit_row = stock_audit_by_code.get(code)
        if audit_row is not None:
            audit_row.update({
                "data_status": final_record["row_status"],
                "status_source": lookup.get("source", ""),
                "tradestatus": lookup.get("tradestatus", ""),
                "status_lookup": lookup or None,
                "source_status": source_status,
            })
        if audit.get("error") and final_record["row_status"] != "COMPLETE":
            final_record["error"] = str(audit.get("error"))[:300]
        final_result_records.append(final_record)

    data_path = OUT_DIR / f"{trade_date}.csv"
    final_result_path = OUT_DIR / f"{trade_date}_final.csv"
    new_data = pd.concat(records, ignore_index=True) if records else pd.DataFrame()
    if data_path.exists() and not new_data.empty:
        # Merge same-day retries without discarding already captured stocks.
        old = pd.read_csv(data_path, dtype={"code": str}, encoding="utf-8-sig")
        key_cols = [c for c in ("trade_date", "board", "code", "时间") if c in old.columns and c in new_data.columns]
        new_data = pd.concat([old, new_data], ignore_index=True, sort=False)
        if key_cols:
            new_data = new_data.drop_duplicates(subset=key_cols, keep="last")
    if not new_data.empty:
        sort_cols = [c for c in ("board", "code", "时间") if c in new_data.columns]
        new_data = new_data.sort_values(sort_cols)
    # Do not replace an existing raw snapshot file with an empty file on a failed fetch.
    if not new_data.empty:
        new_data.to_csv(data_path, index=False, encoding="utf-8-sig")
    final_result_saved = persist_final_result_records(final_result_path, final_result_records)
    pool_keys = {(str(x["board"]), str(x["code"]).zfill(6)) for x in pool}
    saved_final = pd.read_csv(final_result_path, dtype={"code": str}, encoding="utf-8-sig") if final_result_path.exists() else pd.DataFrame()
    saved_status = {}
    if not saved_final.empty:
        saved_today = saved_final[saved_final["trade_date"].astype(str) == trade_date]
        for row in saved_today.to_dict("records"):
            key = (str(row.get("board", "")), str(row.get("code", "")).zfill(6))
            if key in pool_keys:
                saved_status[key] = str(row.get("row_status", "MISSING"))
    status_counts = Counter(saved_status.values())
    final_complete = status_counts.get("COMPLETE", 0)
    final_suspended = status_counts.get("SUSPENDED", 0)
    final_no_trade_record = status_counts.get("NO_TRADE_RECORD", 0)
    final_request_failed = status_counts.get("REQUEST_FAILED", 0)
    final_parse_failed = status_counts.get("PARSE_FAILED", 0)
    final_missing = sum(status_counts.get(state, 0) for state in (
        "MISSING", "MISSING_TARGET_BAR", "UNKNOWN_STATUS_NO_AUCTION_RECORD", "UNKNOWN_STATUS_MISSING_0926"
    ))
    final_anomalous = sum(count for state, count in status_counts.items() if state.startswith("ANOMALOUS") or state == "SOURCE_SCHEMA_ERROR")
    final_not_attempted = status_counts.get("NOT_ATTEMPTED", 0)
    final_unrecorded = len(pool_keys - set(saved_status))
    final_accounted = len(pool_keys) - final_unrecorded
    final_tradable_universe = len(pool_keys) - final_suspended

    complete = sum(x["status"] == "complete" for x in stock_audits)
    partial = sum(x["status"] == "partial" for x in stock_audits)
    errors = sum(x["status"] == "error" for x in stock_audits)
    no_rows = sum(x["status"] in ("empty", "no_auction_rows_for_trade_date") for x in stock_audits)
    request_failed = sum(x.get("data_status") == "REQUEST_FAILED" for x in stock_audits)
    parse_failed = sum(x.get("data_status") == "PARSE_FAILED" for x in stock_audits)
    report = {
        "trade_date": trade_date,
        "signal_date": next(iter(prior_dates.values()), None),
        "prior_daily_dates_by_board": prior_dates,
        "source": SOURCE,
        "collection_time_bj": collected_at,
        "auction_window": "09:15-09:25",
        "expected_minute_snapshots_per_stock": 11,
        "supplemental_source_row": "09:26 (may carry the final 09:25 opening-match fields)",
        "pool_count": len(pool),
        "complete_stock_count": complete,
        "partial_stock_count": partial,
        "error_stock_count": errors,
        "request_failed_stock_count": request_failed,
        "parse_failed_stock_count": parse_failed,
        "not_attempted_stock_count": final_not_attempted,
        "no_auction_rows_stock_count": no_rows,
        "suspended_stock_count": final_suspended,
        "saved_rows": int(len(new_data)),
        "final_result_data_file": str(final_result_path.relative_to(DATA_ROOT)),
        "final_result_pool_records_saved": final_result_saved,
        "final_result_complete_stock_count": final_complete,
        "final_result_suspended_stock_count": final_suspended,
        "final_result_no_trade_record_stock_count": final_no_trade_record,
        "final_result_request_failed_stock_count": final_request_failed,
        "final_result_parse_failed_stock_count": final_parse_failed,
        "final_result_missing_stock_count": final_missing,
        "final_result_anomalous_stock_count": final_anomalous,
        "final_result_not_attempted_stock_count": final_not_attempted,
        "final_result_unrecorded_stock_count": final_unrecorded,
        "final_result_accounted_stock_count": final_accounted,
        "final_result_source_error_stock_count": status_counts.get("SOURCE_ERROR", 0),
        "final_result_status_counts": dict(status_counts),
        "raw_snapshot_status_counts": dict(Counter(x.get("status", "UNKNOWN") for x in stock_audits)),
        "final_result_coverage_rate": round(final_complete / len(pool), 6) if pool else 1.0,
        "final_result_accounted_coverage_rate": round(final_accounted / len(pool), 6) if pool else 1.0,
        "final_result_tradable_coverage_rate": round(final_complete / final_tradable_universe, 6) if final_tradable_universe > 0 else None,
        "final_result_status": "EMPTY_POOL" if not pool else ("COMPLETE" if final_complete + final_suspended == len(pool) else ("PARTIAL" if final_accounted > 0 else "FAILED")),
        "raw_snapshot_status": "EMPTY_POOL" if not pool else ("COMPLETE" if complete == len(pool) else ("PARTIAL" if complete + partial + errors + no_rows > 0 else "FAILED")),
        "final_result_basis": "AKShare 09:26 provider row; source timestamp retained; business signal time 09:25",
        "unsupported_fields": ["unmatched_volume", "unmatched_side", "virtual_match_price", "virtual_match_volume"],
        "coverage_rate": round(complete / len(pool), 6) if pool else 1.0,
        "status": "COMPLETE" if pool and final_complete + final_suspended == len(pool) and complete == len(pool) else ("EMPTY_POOL" if not pool else ("PARTIAL" if final_accounted > 0 else "FAILED")),
        "data_file": str(data_path.relative_to(DATA_ROOT)),
        "pool_file": str(pool_path.relative_to(DATA_ROOT)),
        "stock_audits": stock_audits,
    }
    report_path = OUT_DIR / f"{trade_date}_report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "stock_audits"}, ensure_ascii=False, indent=2), flush=True)
    if report["status"] != "COMPLETE":
        print("WARNING: 09:26 collection is PARTIAL; all per-stock outcomes are retained for analysis and reporting.", flush=True)
    return report


if __name__ == "__main__":
    main()
