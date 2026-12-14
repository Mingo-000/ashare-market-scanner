#!/usr/bin/env python3
"""Collect only the current-day 09:26 final result for prior-session main-board limit-ups.

Minute-by-minute pre-open rows are used only transiently to locate the 09:26 source row;
raw minute snapshots are not persisted.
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

BJ = timezone(timedelta(hours=8))
DATA_ROOT = data_root()
OUT_DIR = DATA_ROOT / "auction_daily"
BOARDS = ("main_sh", "main_sz")
SOURCE = "AKShare.stock_zh_a_hist_pre_min_em"
MAX_REQUEST_ATTEMPTS = 2


def now_bj():
    return datetime.now(BJ)


def normalize_auction_rows(df, stock, trade_date, collected_at):
    """Return only the provider's 09:26 row; earlier minute rows are discarded."""
    if df is None or df.empty:
        return pd.DataFrame(), {"status": "error", "rows": 0, "times": [], "error": "empty_provider_response"}
    time_col = next((c for c in ("时间", "日期", "成交时间", "time", "datetime") if c in df.columns), None)
    if time_col is None:
        raise RuntimeError(f"No recognizable time column; columns={list(df.columns)}")
    raw_time = df[time_col].astype(str).str.strip()
    parsed = pd.to_datetime(raw_time, errors="coerce")
    if parsed.isna().all():
        parsed = pd.to_datetime(trade_date + " " + raw_time, errors="coerce")
    mask = parsed.notna() & (parsed.dt.strftime("%Y-%m-%d") == trade_date) & (parsed.dt.strftime("%H:%M") == "09:26")
    result = df.loc[mask].copy()
    if time_col != "时间" and not result.empty:
        result = result.rename(columns={time_col: "时间"})
    if result.empty:
        return result, {"status": "error", "rows": 0, "times": [], "error": "missing_0926_source_row"}
    result.insert(0, "trade_date", trade_date)
    result.insert(1, "board", stock["board"])
    result.insert(2, "code", stock["code"])
    result.insert(3, "name", stock["name"])
    result["source"] = SOURCE
    result["collected_at_bj"] = collected_at
    return result, {"status": "complete", "rows": len(result), "times": ["09:26"]}



def _numeric(value):
    try:
        if value is None or str(value).strip() in ("", "-", "None", "nan"):
            return None
        result = float(str(value).replace(",", "").strip())
        return result if math.isfinite(result) else None
    except (TypeError, ValueError):
        return None


def standardize_final_result(rows, stock, trade_date, collected_at):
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
        "row_status": "FAIL",
        "error": "",
        "request_count": 0,
        "retry_count": 0,
        "collected_at": collected_at,
        "available_at": collected_at,
    }
    if rows is None or rows.empty:
        record["row_status"] = "FAIL"
        record["error"] = "No usable 09:26 provider row after two reads"
        return record
    if "时间" not in rows.columns:
        record["row_status"] = "FAIL"
        record["error"] = "Missing provider time column 时间"
        return record

    times = pd.to_datetime(rows["时间"].astype(str), errors="coerce")
    selected = rows.loc[times.dt.strftime("%H:%M") == "09:26"]
    if selected.empty:
        record["row_status"] = "FAIL"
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
        if existing and existing.get("row_status") == "COMPLETE" and row.get("row_status") != "COMPLETE":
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
    delays = (1,)
    for attempt in range(1, MAX_REQUEST_ATTEMPTS + 1):
        try:
            df = ak.stock_zh_a_hist_pre_min_em(symbol=stock["code"])
            rows, audit = normalize_auction_rows(df, stock, trade_date, collected_at)
            audit["attempts"] = attempt
            audit["retries"] = attempt - 1
            last_rows, last_audit = rows, audit
            if audit.get("status") == "complete":
                return rows, audit
        except Exception as exc:
            last_error = f"{type(exc).__name__}: {exc}"
        if attempt < MAX_REQUEST_ATTEMPTS:
            time.sleep(delays[attempt - 1])
    if last_audit:
        last_audit["attempts"] = MAX_REQUEST_ATTEMPTS
        last_audit["retries"] = MAX_REQUEST_ATTEMPTS - 1
        if last_audit.get("status") != "complete":
            last_audit["status"] = "error"
            last_audit["error"] = last_audit.get("error") or "09:26 source row missing after two reads"
        if last_error:
            last_audit["last_request_error"] = last_error
        return last_rows, last_audit
    return pd.DataFrame(), {
        "status": "error", "rows": 0, "error": last_error or "no_provider_response",
        "attempts": MAX_REQUEST_ATTEMPTS, "retries": MAX_REQUEST_ATTEMPTS - 1,
    }



def build_failure_rows(trade_date, stock_audits):
    """Return only stocks whose standardized final 09:26 record is not complete."""
    return [
        {
            "trade_date": trade_date,
            "board": row.get("board", ""),
            "code": str(row.get("code", "")).zfill(6),
            "name": row.get("name", ""),
            "status": row.get("data_status", "FAIL"),
            "attempts": row.get("attempts", 0),
            "error": row.get("error", row.get("last_request_error", "")),
        }
        for row in stock_audits
        if row.get("data_status", "FAIL") != "COMPLETE"
    ]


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
    stock_audits = []
    rows_by_code = {}
    audits_by_code = {}
    for i, stock in enumerate(pool, 1):
        rows, audit = fetch_one(ak, stock, trade_date, collected_at)
        code = str(stock["code"]).zfill(6)
        rows_by_code[code] = rows
        audits_by_code[code] = audit
        stock_audits.append({"board": stock["board"], "code": code, "name": stock["name"], **audit})
        print(f"[{i}/{len(pool)}] {code} {stock['name']}: {audit['status']} rows={audit['rows']} attempts={audit.get('attempts', 0)}", flush=True)
        time.sleep(0.25)

    # Every stock without a usable 09:26 row after two reads is a generic FAIL.
    final_result_records = []
    for stock in pool:
        code = str(stock["code"]).zfill(6)
        rows, audit = rows_by_code[code], audits_by_code[code]
        final_record = standardize_final_result(rows, stock, trade_date, collected_at)
        final_record.update({
            "request_count": int(audit.get("attempts", 0) or 0),
            "retry_count": int(audit.get("retries", 0) or 0),
        })
        audit["data_status"] = final_record["row_status"]
        if audit.get("error") and final_record["row_status"] != "COMPLETE":
            final_record["error"] = str(audit.get("error"))[:300]
        final_result_records.append(final_record)

    final_result_path = OUT_DIR / f"{trade_date}_final.csv"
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
    final_fail = status_counts.get("FAIL", 0)
    final_anomalous = sum(count for state, count in status_counts.items() if state.startswith("ANOMALOUS"))
    final_not_attempted = status_counts.get("NOT_ATTEMPTED", 0)
    final_unrecorded = len(pool_keys - set(saved_status))
    final_accounted = len(pool_keys) - final_unrecorded

    complete = sum(x["status"] == "complete" for x in stock_audits)
    errors = sum(x["status"] == "error" for x in stock_audits)
    report_status = "EMPTY_POOL" if not pool else ("COMPLETE" if final_complete == len(pool) else ("PARTIAL" if final_accounted > 0 else "FAILED"))
    report = {
        "trade_date": trade_date,
        "signal_date": next(iter(prior_dates.values()), None),
        "prior_daily_dates_by_board": prior_dates,
        "source": SOURCE,
        "collection_time_bj": collected_at,
        "source_record_time": "09:26",
        "business_signal_time": "09:25",
        "pool_count": len(pool),
        "complete_stock_count": complete,
        "error_stock_count": errors,
        "final_result_data_file": str(final_result_path.relative_to(DATA_ROOT)),
        "final_result_pool_records_saved": final_result_saved,
        "final_result_complete_stock_count": final_complete,
        "final_result_fail_stock_count": final_fail,
        "final_result_anomalous_stock_count": final_anomalous,
        "final_result_not_attempted_stock_count": final_not_attempted,
        "final_result_unrecorded_stock_count": final_unrecorded,
        "final_result_accounted_stock_count": final_accounted,
        "final_result_status_counts": dict(status_counts),
        "final_result_coverage_rate": round(final_complete / len(pool), 6) if pool else 1.0,
        "final_result_accounted_coverage_rate": round(final_accounted / len(pool), 6) if pool else 1.0,
        "final_result_status": report_status,
        "final_result_basis": "AKShare 09:26 provider row; source timestamp retained; business signal time 09:25",
        "unsupported_fields": ["unmatched_volume", "unmatched_side", "virtual_match_price", "virtual_match_volume"],
        "coverage_rate": round(final_complete / len(pool), 6) if pool else 1.0,
        "status": report_status,
        "pool_file": str(pool_path.relative_to(DATA_ROOT)),
        "stock_audits": stock_audits,
    }
    final_status_by_code = {
        str(stock.get("code", "")).zfill(6): record.get("row_status", "FAIL")
        for stock, record in zip(pool, final_result_records)
    }
    for audit_row in stock_audits:
        audit_row["data_status"] = final_status_by_code.get(str(audit_row.get("code", "")).zfill(6), "FAIL")
    failure_rows = build_failure_rows(trade_date, stock_audits)
    failure_csv_path = OUT_DIR / f"{trade_date}_failed_codes.csv"
    pd.DataFrame(failure_rows, columns=["trade_date","board","code","name","status","attempts","error"]).to_csv(failure_csv_path,index=False,encoding="utf-8-sig")
    report["failed_codes_csv"] = str(failure_csv_path.relative_to(DATA_ROOT))
    report["failed_code_count"] = len(failure_rows)
    report_path = OUT_DIR / f"{trade_date}_report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "stock_audits"}, ensure_ascii=False, indent=2), flush=True)
    if report["status"] not in {"COMPLETE", "EMPTY_POOL"}:
        print("WARNING: 09:26 collection is PARTIAL; all per-stock outcomes are retained for analysis and reporting.", flush=True)
    return report


if __name__ == "__main__":
    main()
