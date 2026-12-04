#!/usr/bin/env python3
"""Collect only the final 09:25 opening-auction result for prior-day main-board limit-ups.

The provider response may contain multiple pre-open timestamps. This collector
filters and persists only the 09:25 final match row; no minute-by-minute
snapshots and no 09:26 continuous-session row are retained.
"""
import json
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
BJ = timezone(timedelta(hours=8))
DATA_ROOT = Path(os.getenv("DATA_ROOT", ROOT / "data"))
OUT_DIR = DATA_ROOT / "auction_daily"
BOARDS = ("main_sh", "main_sz")
FINAL_AUCTION_TIME = "09:25"
SOURCE = "AKShare.stock_zh_a_hist_pre_min_em"


def now_bj():
    return datetime.now(BJ)


def load_prior_limit_up_pool(trade_date):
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
            hist[col] = pd.to_numeric(hist[col], errors="coerce")
        hist = hist.dropna(subset=["date", "code", "close"]).sort_values(["code", "date"])
        hist = hist.drop_duplicates(["code", "date"], keep="last")
        hist = hist[hist["date"] < pd.Timestamp(trade_date)]
        if hist.empty:
            raise RuntimeError(f"No prior-session bars for {board} before {trade_date}")
        latest = hist["date"].max()
        board_dates[board] = latest.strftime("%Y-%m-%d")
        # The latest daily CSV itself is the authoritative stock universe; this
        # avoids depending on a separate universe.csv file being present.
        for code, rows in hist.groupby("code"):
            rows = rows.tail(2).sort_values("date")
            if len(rows) != 2:
                continue
            today, prev = rows.iloc[-1], rows.iloc[-2]
            if today["date"] != latest or pd.isna(prev["close"]) or float(prev["close"]) <= 0:
                continue
            name = str(today.get("name", ""))
            if "ST" in name.upper() or "退" in name:
                continue
            limit_price = round(float(prev["close"]) * 1.10 + 1e-9, 2)
            if abs(float(today["close"]) - limit_price) <= 0.011:
                pool.append({
                    "trade_date": trade_date,
                    "signal_date": latest.strftime("%Y-%m-%d"),
                    "board": board,
                    "code": str(code).split(".")[-1],
                    "full_code": str(code),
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
        return pd.DataFrame(), {"status": "empty", "rows": 0, "auction_time": FINAL_AUCTION_TIME}
    time_col = next((c for c in ("时间", "日期", "成交时间", "time", "datetime") if c in df.columns), None)
    if time_col is None:
        raise RuntimeError(f"No recognizable time column; columns={list(df.columns)}")
    raw_time = df[time_col].astype(str).str.strip()
    parsed = pd.to_datetime(raw_time, errors="coerce")
    if parsed.isna().all():
        parsed = pd.to_datetime(trade_date + " " + raw_time, errors="coerce")
    clock = parsed.dt.strftime("%H:%M")
    mask = parsed.notna() & (parsed.dt.strftime("%Y-%m-%d") == trade_date) & (clock == FINAL_AUCTION_TIME)
    result = df.loc[mask].copy()
    if result.empty:
        return result, {
            "status": "missing_0925_final_match",
            "rows": 0,
            "auction_time": FINAL_AUCTION_TIME,
            "provider_times_seen": sorted(set(clock.dropna().tolist())),
        }
    # There should be one final opening-auction result per stock. If the
    # provider returns duplicates, retain the last provider row deterministically.
    result = result.tail(1).copy()
    result.insert(0, "trade_date", trade_date)
    result.insert(1, "board", stock["board"])
    result.insert(2, "code", stock["code"])
    result.insert(3, "name", stock["name"])
    result["auction_result_time"] = FINAL_AUCTION_TIME
    result["source"] = SOURCE
    result["collected_at_bj"] = collected_at
    return result, {
        "status": "complete",
        "rows": 1,
        "auction_time": FINAL_AUCTION_TIME,
        "provider_time_column": time_col,
    }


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
    source_limited = False
    for i, stock in enumerate(pool, 1):
        rows, audit = fetch_one(ak, stock, trade_date, collected_at)
        if not rows.empty:
            records.append(rows)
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
            print("Source appears rate-limited; stop further requests to avoid extending the ban.", flush=True)
            break
        if audit["status"] == "missing_0925_final_match":
            for pending in pool[i:]:
                stock_audits.append({
                    "board": pending["board"], "code": pending["code"], "name": pending["name"],
                    "status": "not_attempted_no_current_day_data", "rows": 0
                })
            print("No 09:25 final auction row; stop the batch (likely a non-trading day or source not updated).", flush=True)
            break
        time.sleep(0.25)

    data_path = OUT_DIR / f"{trade_date}.csv"
    new_data = pd.concat(records, ignore_index=True) if records else pd.DataFrame()
    if data_path.exists():
        # Preserve previously collected final results when a retry returns no rows.
        old = pd.read_csv(data_path, dtype={"code": str}, encoding="utf-8-sig")
        if new_data.empty:
            new_data = old
        else:
            key_cols = [c for c in ("trade_date", "board", "code", "auction_result_time") if c in old.columns and c in new_data.columns]
            new_data = pd.concat([old, new_data], ignore_index=True, sort=False)
            if key_cols:
                new_data = new_data.drop_duplicates(subset=key_cols, keep="last")
    if not new_data.empty:
        sort_cols = [c for c in ("board", "code") if c in new_data.columns]
        new_data = new_data.sort_values(sort_cols)
    new_data.to_csv(data_path, index=False, encoding="utf-8-sig")

    complete = sum(x["status"] == "complete" for x in stock_audits)
    partial = sum(x["status"] == "partial" for x in stock_audits)
    errors = sum(x["status"] == "error" for x in stock_audits)
    no_rows = sum(x["status"] in ("empty", "missing_0925_final_match") for x in stock_audits)
    report = {
        "trade_date": trade_date,
        "signal_date": next(iter(prior_dates.values()), None),
        "prior_daily_dates_by_board": prior_dates,
        "source": SOURCE,
        "collection_time_bj": collected_at,
        "auction_result_time": "09:25",
        "records_per_stock": 1,
        "collection_scope": "final opening-auction result and its provider fields only",
        "pool_count": len(pool),
        "complete_stock_count": complete,
        "partial_stock_count": partial,
        "error_stock_count": errors,
        "not_attempted_stock_count": sum(x["status"] == "not_attempted_source_rate_limit" for x in stock_audits),
        "no_auction_rows_stock_count": no_rows,
        "saved_rows": int(len(new_data)),
        "coverage_rate": round(complete / len(pool), 6) if pool else 1.0,
        "status": "EMPTY_POOL" if not pool else ("COMPLETE" if complete == len(pool) else "PARTIAL"),
        "data_file": str(data_path.relative_to(DATA_ROOT)),
        "pool_file": str(pool_path.relative_to(DATA_ROOT)),
        "stock_audits": stock_audits,
    }
    report_path = OUT_DIR / f"{trade_date}_report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "stock_audits"}, ensure_ascii=False, indent=2), flush=True)
    # A partial day is still persisted; the report makes gaps explicit.
    if errors or partial or no_rows or source_limited:
        print("WARNING: auction collection is partial; raw results and per-stock diagnostics were persisted.", flush=True)
        raise SystemExit("PARTIAL_AUCTION_COLLECTION: inspect per-stock diagnostics; do not treat as complete backtest coverage.")


if __name__ == "__main__":
    main()
