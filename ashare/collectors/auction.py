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
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

from ashare.storage.paths import data_root

BJ = timezone(timedelta(hours=8))
DATA_ROOT = data_root()
OUT_DIR = DATA_ROOT / "auction_daily"
BOARDS = ("main_sh", "main_sz")
EXPECTED_TIMES = {f"09:{m:02d}" for m in range(15, 26)}
SUPPLEMENTAL_TIMES = {"09:26"}
SOURCE = "AKShare.stock_zh_a_hist_pre_min_em"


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


def _main_board_code(code, board):
    """Return six-digit code only when its exchange prefix matches the board."""
    raw = str(code or "").strip().upper()
    if raw.startswith(("SH.", "SZ.")):
        market, digits = raw.split(".", 1)
    elif raw.endswith((".SH", ".SZ")):
        digits, market = raw.split(".", 1)
    else:
        market, digits = "", raw
    if len(digits) != 6 or not digits.isdigit():
        return None
    expected = {"main_sh": ("SH", ("60",)), "main_sz": ("SZ", ("00",))}
    if board not in expected:
        return None
    market_expected, prefixes = expected[board]
    if not digits.startswith(prefixes):
        return None
    if market and market != market_expected:
        return None
    return digits


def load_prior_limit_up_pool(trade_date):
    """Build the previous-session closing-limit-up pool from main-board daily bars.

    The existing ordinary-main-board 10% limit rule is retained. Records with
    insufficient listing history, suspended/zero-volume bars, ST/delisting
    names, or board/code mismatches fail closed and are not collected.
    """
    pool = []
    board_dates = {}
    for board in BOARDS:
        base = DATA_ROOT / "boards" / board
        files = sorted((base / "daily").glob("*.csv"))
        if not files:
            raise RuntimeError(f"No daily history files for {board}")
        hist = pd.concat(
            [pd.read_csv(p, dtype={"code": str}, encoding="utf-8-sig") for p in files],
            ignore_index=True,
        )
        hist["date"] = pd.to_datetime(hist["date"], errors="coerce")
        for col in ("open", "high", "low", "close", "volume"):
            if col in hist.columns:
                hist[col] = pd.to_numeric(hist[col], errors="coerce")
        hist = hist.dropna(subset=["date", "code", "close"]).sort_values(["code", "date"])
        hist = hist.drop_duplicates(["code", "date"], keep="last")
        hist = hist[hist["date"] < pd.Timestamp(trade_date)]
        if hist.empty:
            raise RuntimeError(f"No prior-session bars for {board} before {trade_date}")
        latest = hist["date"].max()
        board_dates[board] = latest.strftime("%Y-%m-%d")
        for raw_code, all_rows in hist.groupby("code"):
            code = _main_board_code(raw_code, board)
            if code is None:
                continue
            rows = all_rows.sort_values("date")
            # Main-board IPOs have no daily price limit during their first five
            # trading sessions; require at least six historical sessions before
            # applying the ordinary 10% limit-price formula.
            if len(rows) < 6:
                continue
            today, prev = rows.iloc[-1], rows.iloc[-2]
            if today["date"] != latest or pd.isna(prev["close"]) or float(prev["close"]) <= 0:
                continue
            name = str(today.get("name", ""))
            if "ST" in name.upper() or "退" in name:
                continue
            if "isST" in rows.columns:
                if _is_one(today.get("isST", "")):
                    continue
            # A suspended bar cannot be a genuine closing limit-up signal.
            if "tradestatus" in rows.columns and not _is_one(today.get("tradestatus", "")):
                continue
            if "volume" not in rows.columns or pd.isna(today.get("volume")) or float(today["volume"]) <= 0:
                continue
            limit_price = round(float(prev["close"]) * 1.10 + 1e-9, 2)
            if abs(float(today["close"]) - limit_price) <= 0.011:
                pool.append({
                    "trade_date": trade_date,
                    "signal_date": latest.strftime("%Y-%m-%d"),
                    "board": board,
                    "code": code,
                    "full_code": str(raw_code),
                    "name": name,
                    "previous_close": float(prev["close"]),
                    # BaoStock daily volume is shares; AKShare auction volume is lots.
                    "previous_volume_shares": float(prev["volume"]),
                    "signal_close": float(today["close"]),
                    "limit_price": limit_price,
                })
    if len(set(board_dates.values())) != 1:
        raise RuntimeError(f"Main-board latest daily dates differ: {board_dates}")
    return pool, board_dates




def latest_prior_main_board_daily_dates(trade_date: str) -> dict[str, str]:
    """Read only date columns to identify the prior session; never rebuild its pool."""
    board_dates = {}
    for board in BOARDS:
        daily_dir = DATA_ROOT / "boards" / board / "daily"
        files = sorted(daily_dir.glob("*.csv"))
        if not files:
            raise RuntimeError(f"No daily history files for {board}")
        frames = []
        for path in files:
            frame = pd.read_csv(path, usecols=["date"])
            frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
            frames.append(frame)
        history = pd.concat(frames, ignore_index=True).dropna(subset=["date"])
        history = history[history["date"] < pd.Timestamp(trade_date)]
        if history.empty:
            raise RuntimeError(f"No prior-session daily date for {board} before {trade_date}")
        board_dates[board] = history["date"].max().strftime("%Y-%m-%d")
    if len(set(board_dates.values())) != 1:
        raise RuntimeError(f"Main-board latest daily dates differ: {board_dates}")
    return board_dates



def build_prior_limit_up_pool_snapshot(signal_date: str):
    """Freeze the main-board closing-limit-up pool after the 15:30 daily collection."""
    signal_day = datetime.strptime(signal_date, "%Y-%m-%d").date()
    next_calendar_day = (signal_day + timedelta(days=1)).isoformat()
    pool, board_dates = load_prior_limit_up_pool(next_calendar_day)
    if set(board_dates.values()) != {signal_date}:
        raise RuntimeError(
            f"15:30 pool build requires both main boards' latest daily bars to be "
            f"{signal_date}; got {board_dates}"
        )
    for row in pool:
        row["trade_date"] = signal_date
        row["signal_date"] = signal_date
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    pool_path = OUT_DIR / f"{signal_date}_pool.csv"
    columns = [
        "trade_date", "signal_date", "board", "code", "full_code", "name",
        "previous_close", "previous_volume_shares", "signal_close", "limit_price",
    ]
    new_pool = pd.DataFrame(pool, columns=columns).sort_values(
        ["board", "code"], kind="stable"
    ).reset_index(drop=True)
    if pool_path.exists():
        existing_pool = pd.read_csv(
            pool_path, dtype={"code": str}, encoding="utf-8-sig"
        ).sort_values(["board", "code"], kind="stable").reset_index(drop=True)
        if not existing_pool.equals(new_pool):
            raise FileExistsError(
                f"Immutable 15:30 auction pool already exists with different content: {pool_path}"
            )
        status = "ALREADY_EXISTS"
    else:
        new_pool.to_csv(pool_path, index=False, encoding="utf-8-sig")
        status = "PASS"
    return {
        "signal_date": signal_date,
        "pool_count": len(pool),
        "main_board_daily_dates": board_dates,
        "pool_file": str(pool_path.relative_to(DATA_ROOT)),
        "status": status,
    }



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
        "row_status": "MISSING",
        "error": "",
        "collected_at": collected_at,
        "available_at": collected_at,
    }
    if rows is None or rows.empty:
        status_map = {
            "error": "SOURCE_ERROR",
            "empty": "MISSING",
            "no_auction_rows_for_trade_date": "MISSING",
        }
        record["row_status"] = status_map.get(source_status, source_status or "MISSING")
        record["error"] = "No usable 09:26 provider row"
        return record
    if "时间" not in rows.columns:
        record["row_status"] = "SOURCE_SCHEMA_ERROR"
        record["error"] = "Missing provider time column 时间"
        return record

    times = pd.to_datetime(rows["时间"].astype(str), errors="coerce")
    selected = rows.loc[times.dt.strftime("%H:%M") == "09:26"]
    if selected.empty:
        record["row_status"] = "MISSING"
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
    for attempt in range(1, 4):
        try:
            df = ak.stock_zh_a_hist_pre_min_em(symbol=stock["code"])
            rows, audit = normalize_auction_rows(df, stock, trade_date, collected_at)
            audit["attempts"] = attempt
            return rows, audit
        except Exception as exc:
            last_error = f"{type(exc).__name__}: {exc}"
            if attempt < 3:
                time.sleep((2, 5)[attempt - 1])
    return pd.DataFrame(), {"status": "error", "rows": 0, "error": last_error, "attempts": 3}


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
    final_result_records = []
    stock_audits = []
    source_limited = False
    for i, stock in enumerate(pool, 1):
        rows, audit = fetch_one(ak, stock, trade_date, collected_at)
        if not rows.empty:
            records.append(rows)
        final_result_records.append(
            standardize_final_result(rows, stock, trade_date, collected_at, audit.get("status"))
        )
        stock_audits.append({
            "board": stock["board"], "code": stock["code"], "name": stock["name"], **audit
        })
        print(f"[{i}/{len(pool)}] {stock['code']} {stock['name']}: {audit['status']} rows={audit['rows']}", flush=True)
        if audit["status"] == "error" and (
            "JSONDecodeError" in audit.get("error", "") or "RateLimit" in audit.get("error", "")
        ):
            source_limited = True
            for pending in pool[i:]:
                stock_audits.append({
                    "board": pending["board"], "code": pending["code"], "name": pending["name"],
                    "status": "not_attempted_source_rate_limit", "rows": 0
                })
                final_result_records.append(
                    standardize_final_result(pd.DataFrame(), pending, trade_date, collected_at,
                                              "NOT_ATTEMPTED")
                )
            print("Source appears rate-limited; stop further requests to avoid extending the ban.", flush=True)
            break
        if audit["status"] == "no_auction_rows_for_trade_date":
            for pending in pool[i:]:
                stock_audits.append({
                    "board": pending["board"], "code": pending["code"], "name": pending["name"],
                    "status": "not_attempted_no_current_day_data", "rows": 0
                })
                final_result_records.append(
                    standardize_final_result(pd.DataFrame(), pending, trade_date, collected_at,
                                              "NOT_ATTEMPTED")
                )
            print("No current-day auction rows; stop the batch (likely a non-trading day or source not updated).", flush=True)
            break
        time.sleep(0.25)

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
    final_complete = sum(saved_status.get(key) == "COMPLETE" for key in pool_keys)
    final_missing = sum(saved_status.get(key) == "MISSING" for key in pool_keys)
    final_anomalous = sum(saved_status.get(key, "").startswith("ANOMALOUS") or
                          saved_status.get(key) == "SOURCE_SCHEMA_ERROR"
                          for key in pool_keys)
    final_source_errors = sum(saved_status.get(key) == "SOURCE_ERROR" for key in pool_keys)
    final_not_attempted = sum(saved_status.get(key) == "NOT_ATTEMPTED" for key in pool_keys)
    final_unrecorded = len(pool_keys - set(saved_status))

    complete = sum(x["status"] == "complete" for x in stock_audits)
    partial = sum(x["status"] == "partial" for x in stock_audits)
    errors = sum(x["status"] == "error" for x in stock_audits)
    no_rows = sum(x["status"] in ("empty", "no_auction_rows_for_trade_date") for x in stock_audits)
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
        "not_attempted_stock_count": sum(x["status"] == "not_attempted_source_rate_limit" for x in stock_audits),
        "no_auction_rows_stock_count": no_rows,
        "saved_rows": int(len(new_data)),
        "final_result_data_file": str(final_result_path.relative_to(DATA_ROOT)),
        "final_result_pool_records_saved": final_result_saved,
        "final_result_complete_stock_count": final_complete,
        "final_result_missing_stock_count": final_missing,
        "final_result_anomalous_stock_count": final_anomalous,
        "final_result_source_error_stock_count": final_source_errors,
        "final_result_not_attempted_stock_count": final_not_attempted,
        "final_result_unrecorded_stock_count": final_unrecorded,
        "final_result_coverage_rate": round(final_complete / len(pool), 6) if pool else 1.0,
        "final_result_status": "EMPTY_POOL" if not pool else ("COMPLETE" if final_complete == len(pool) else "PARTIAL"),
        "raw_snapshot_status": "EMPTY_POOL" if not pool else ("COMPLETE" if complete == len(pool) else "PARTIAL"),
        "final_result_basis": "AKShare 09:26 provider row; source timestamp retained; business signal time 09:25",
        "unsupported_fields": ["unmatched_volume", "unmatched_side", "virtual_match_price", "virtual_match_volume"],
        "coverage_rate": round(complete / len(pool), 6) if pool else 1.0,
        "status": "COMPLETE" if complete == len(pool) else ("EMPTY_POOL" if not pool else "PARTIAL"),
        "data_file": str(data_path.relative_to(DATA_ROOT)),
        "pool_file": str(pool_path.relative_to(DATA_ROOT)),
        "stock_audits": stock_audits,
    }
    report_path = OUT_DIR / f"{trade_date}_report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "stock_audits"}, ensure_ascii=False, indent=2), flush=True)
    # The 09:26 final-result row is the primary first-phase input. Missing
    # 09:15-09:25 minute snapshots are supplementary and must not block a
    # complete final-result dataset.
    if final_complete != len(pool) or final_missing or final_anomalous or final_source_errors or final_not_attempted or final_unrecorded:
        print("WARNING: 09:26 final-result collection is partial; inspect per-stock diagnostics.", flush=True)
        raise SystemExit("PARTIAL_AUCTION_FINAL_RESULT_COLLECTION: final-result coverage is incomplete.")
    if partial or errors or no_rows or source_limited:
        print("INFO: 09:26 final results are complete; supplementary minute snapshots are partial.", flush=True)
    return report


if __name__ == "__main__":
    main()
