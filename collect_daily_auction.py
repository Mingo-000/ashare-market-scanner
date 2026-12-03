#!/usr/bin/env python3
"""Collect current-day pre-open snapshots for prior-session main-board limit-ups.

The collector intentionally stores only 09:15-09:25 snapshots from
AKShare stock_zh_a_hist_pre_min_em. It does not reconstruct historical auctions.
"""
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
BJ = timezone(timedelta(hours=8))
DATA_ROOT = Path(os.getenv("DATA_ROOT", ROOT / "data"))
OUT_DIR = DATA_ROOT / "auction_daily"
BOARDS = ("main_sh", "main_sz")
EXPECTED_TIMES = {f"09:{m:02d}" for m in range(15, 26)}
SOURCE = "AKShare.stock_zh_a_hist_pre_min_em"


def now_bj():
    return datetime.now(BJ)


def load_prior_limit_up_pool(trade_date):
    pool = []
    board_dates = {}
    for board in BOARDS:
        base = DATA_ROOT / "boards" / board
        universe_path = base / "universe.csv"
        if not universe_path.exists():
            raise RuntimeError(f"Missing universe file: {universe_path}")
        universe = pd.read_csv(universe_path, dtype=str, encoding="utf-8-sig").fillna("")
        universe = universe[universe["board"].eq(board)].drop_duplicates("code")
        files = sorted((base / "daily").glob("*.csv"))
        if not files:
            raise RuntimeError(f"No daily history files for {board}")
        hist = pd.concat(
            [pd.read_csv(p, dtype={"code": str}, encoding="utf-8-sig") for p in files],
            ignore_index=True,
        )
        hist["date"] = pd.to_datetime(hist["date"], errors="coerce")
        for col in ("open", "high", "low", "close", "volume"):
            hist[col] = pd.to_numeric(hist[col], errors="coerce")
        hist = hist.dropna(subset=["date", "close"]).sort_values(["code", "date"])
        hist = hist.drop_duplicates(["code", "date"], keep="last")
        hist = hist[hist["date"] < pd.Timestamp(trade_date)]
        if hist.empty:
            raise RuntimeError(f"No prior-session bars for {board} before {trade_date}")
        latest = hist["date"].max()
        board_dates[board] = latest.strftime("%Y-%m-%d")
        by_code = {str(code): g.tail(2) for code, g in hist.groupby("code")}
        for stock in universe.to_dict("records"):
            code = str(stock["code"])
            name = str(stock["name"])
            if "ST" in name.upper() or "退" in name:
                continue
            rows = by_code.get(code)
            if rows is None or len(rows) != 2:
                continue
            rows = rows.sort_values("date")
            today, prev = rows.iloc[-1], rows.iloc[-2]
            if today["date"] != latest or pd.isna(prev["close"]) or float(prev["close"]) <= 0:
                continue
            limit_price = round(float(prev["close"]) * 1.10 + 1e-9, 2)
            if abs(float(today["close"]) - limit_price) <= 0.011:
                pool.append({
                    "trade_date": trade_date,
                    "signal_date": latest.strftime("%Y-%m-%d"),
                    "board": board,
                    "code": code.split(".")[-1],
                    "full_code": code,
                    "name": name,
                    "previous_close": float(prev["close"]),
                    "signal_close": float(today["close"]),
                    "limit_price": limit_price,
                })
    if len(set(board_dates.values())) != 1:
        raise RuntimeError(f"Main-board latest daily dates differ: {board_dates}")
    return pool, board_dates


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
    mask = valid & (parsed.dt.strftime("%Y-%m-%d") == trade_date) & clock.isin(EXPECTED_TIMES)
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
    missing = sorted(EXPECTED_TIMES - set(times))
    status = "complete" if not missing else "partial"
    return result, {"status": status, "rows": len(result), "times": times, "missing_times": missing}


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


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    trade_date = os.getenv("TRADE_DATE", now_bj().strftime("%Y-%m-%d"))
    current = now_bj()
    if trade_date != current.strftime("%Y-%m-%d"):
        raise RuntimeError(f"This endpoint is current-day only; TRADE_DATE must be Beijing today ({current:%Y-%m-%d})")
    if current.hour * 60 + current.minute < 9 * 60 + 26:
        raise RuntimeError("Run after 09:26 Beijing time so the 09:25 snapshot has settled")

    pool, prior_dates = load_prior_limit_up_pool(trade_date)
    collected_at = now_bj().isoformat(timespec="seconds")
    pool_path = OUT_DIR / f"{trade_date}_pool.csv"
    pd.DataFrame(pool).to_csv(pool_path, index=False, encoding="utf-8-sig")

    import akshare as ak
    records = []
    stock_audits = []
    for i, stock in enumerate(pool, 1):
        rows, audit = fetch_one(ak, stock, trade_date, collected_at)
        if not rows.empty:
            records.append(rows)
        stock_audits.append({
            "board": stock["board"], "code": stock["code"], "name": stock["name"], **audit
        })
        print(f"[{i}/{len(pool)}] {stock['code']} {stock['name']}: {audit['status']} rows={audit['rows']}", flush=True)
        time.sleep(0.25)

    data_path = OUT_DIR / f"{trade_date}.csv"
    new_data = pd.concat(records, ignore_index=True) if records else pd.DataFrame()
    if data_path.exists() and not new_data.empty:
        # Merge same-day retries without discarding already captured stocks.
        old = pd.read_csv(data_path, encoding="utf-8-sig")
        key_cols = [c for c in ("trade_date", "board", "code", "时间") if c in old.columns and c in new_data.columns]
        if key_cols:
            old = old[~old.set_index(key_cols).index.isin(new_data.set_index(key_cols).index)]
        new_data = pd.concat([old, new_data], ignore_index=True, sort=False)
    if not new_data.empty:
        sort_cols = [c for c in ("board", "code", "时间") if c in new_data.columns]
        new_data = new_data.sort_values(sort_cols)
    new_data.to_csv(data_path, index=False, encoding="utf-8-sig")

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
        "pool_count": len(pool),
        "complete_stock_count": complete,
        "partial_stock_count": partial,
        "error_stock_count": errors,
        "no_auction_rows_stock_count": no_rows,
        "saved_rows": int(len(new_data)),
        "coverage_rate": round(complete / len(pool), 6) if pool else 1.0,
        "status": "COMPLETE" if complete == len(pool) else ("EMPTY_POOL" if not pool else "PARTIAL"),
        "data_file": str(data_path.relative_to(DATA_ROOT)),
        "pool_file": str(pool_path.relative_to(DATA_ROOT)),
        "stock_audits": stock_audits,
    }
    report_path = OUT_DIR / f"{trade_date}_report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "stock_audits"}, ensure_ascii=False, indent=2), flush=True)
    # A partial day is still persisted; the report makes gaps explicit.
    if errors or partial or no_rows:
        print("WARNING: auction collection is partial; raw results and per-stock diagnostics were persisted.", flush=True)


if __name__ == "__main__":
    main()
