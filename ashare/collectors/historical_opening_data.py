"""09:45 opening collection: prior-session main-board limit-up pool and its first three 5-minute bars.

This is deliberately separate from 09:26 auction snapshots. Tencent m5 rows are
timestamped at bar close, so 09:35/09:40/09:45 represent the intervals
09:30-09:35, 09:35-09:40 and 09:40-09:45 respectively.
"""
from __future__ import annotations

import argparse
import json
import os
import time
from collections import Counter
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path

import pandas as pd
import requests

from ashare.providers.tencent import HEADERS, KLINE_URL, TIMEOUT
from ashare.storage.paths import data_root
from ashare.collectors.preparation.auction_pool import latest_prior_main_board_daily_dates

MAX_ATTEMPTS = 2
EXPECTED_CLOSE_TIMES = ("09:35", "09:40", "09:45")
INTERVALS = (
    ("09:30", "09:35"),
    ("09:35", "09:40"),
    ("09:40", "09:45"),
)


def _parse_timestamp(value: object) -> datetime:
    raw = str(value).strip()
    for fmt in ("%Y%m%d%H%M", "%Y%m%d %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(raw, fmt)
        except ValueError:
            continue
    raise ValueError(f"Unsupported Tencent timestamp: {raw!r}")


def fetch_bars(stock: dict, trade_date: str) -> list[dict]:
    code = str(stock["code"]).zfill(6)
    board = str(stock["board"])
    market = "sh" if board == "main_sh" else "sz"
    symbol = market + code
    response = requests.get(
        KLINE_URL,
        params={"param": f"{symbol},m5,,,640"},
        headers=HEADERS,
        timeout=TIMEOUT,
    )
    response.raise_for_status()
    payload = response.json()
    raw_rows = ((payload.get("data") or {}).get(symbol) or {}).get("m5") or []
    bars = []
    for row in raw_rows:
        if not isinstance(row, (list, tuple)) or len(row) < 6:
            continue
        try:
            dt = _parse_timestamp(row[0])
            if dt.strftime("%Y-%m-%d") != trade_date:
                continue
            values = [float(row[i]) for i in range(1, 6)]
            if not all(pd.notna(value) for value in values):
                continue
            open_price, close_price, high, low, volume = values
            if min(open_price, close_price, high, low) <= 0 or volume < 0:
                continue
            bars.append({
                "timestamp": dt.strftime("%Y-%m-%d %H:%M:%S"),
                "close_time": dt.strftime("%H:%M"),
                "open": open_price,
                "close": close_price,
                "high": high,
                "low": low,
                "volume": volume,
            })
        except (TypeError, ValueError, OverflowError):
            continue
    return sorted(bars, key=lambda item: item["timestamp"])


def select_first_three_bars(bars: list[dict]) -> tuple[list[dict], list[str]]:
    by_time: dict[str, list[dict]] = {}
    for bar in bars:
        by_time.setdefault(bar["close_time"], []).append(bar)
    selected, missing = [], []
    for (start, end), close_time in zip(INTERVALS, EXPECTED_CLOSE_TIMES):
        matches = by_time.get(close_time, [])
        if len(matches) != 1:
            if not matches:
                missing.append(close_time)
            else:
                missing.append(f"{close_time}(duplicate:{len(matches)})")
            continue
        bar = dict(matches[0])
        bar["bar_start"] = start
        bar["bar_end"] = end
        selected.append(bar)
    return selected, missing


def load_frozen_pool(trade_date: str) -> tuple[list[dict], str, Path]:
    board_dates = latest_prior_main_board_daily_dates(trade_date)
    if len(set(board_dates.values())) != 1:
        raise RuntimeError(f"Prior main-board daily dates differ: {board_dates}")
    signal_date = next(iter(board_dates.values()))
    path = data_root() / "auction_daily" / f"{signal_date}_pool.csv"
    if not path.is_file():
        raise FileNotFoundError(f"Missing exact prior-session frozen pool: {path}")
    frame = pd.read_csv(path, dtype={"code": str}, encoding="utf-8-sig")
    required = {"signal_date", "board", "code", "name"}
    if frame.empty or not required.issubset(frame.columns):
        raise RuntimeError(f"Frozen prior-session pool is empty or has invalid columns: {path}")
    signal_dates = set(frame["signal_date"].astype(str))
    if signal_dates != {signal_date}:
        raise RuntimeError(f"Pool signal_date mismatch: expected {signal_date}, got {sorted(signal_dates)}")
    frame = frame[frame["board"].isin(("main_sh", "main_sz"))].copy()
    frame["code"] = frame["code"].astype(str).str.replace(r"\.0$", "", regex=True).str.zfill(6)
    if frame.duplicated(["board", "code"]).any():
        raise RuntimeError(f"Duplicate stock keys in frozen pool: {path}")
    stocks = frame.to_dict("records")
    if not stocks:
        raise RuntimeError(f"Frozen main-board pool is empty: {path}")
    return stocks, signal_date, path

def run_backfill(trade_date: str, run_id: str | None = None, run_attempt: str | None = None) -> dict:
    datetime.strptime(trade_date, "%Y-%m-%d")
    run_id = str(run_id or os.getenv("GITHUB_RUN_ID") or "manual")
    run_attempt = str(run_attempt or os.getenv("ASHARE_RUN_ATTEMPT") or "1")
    if not run_id.replace("-", "").replace("_", "").isalnum():
        raise ValueError("Unsafe run_id")
    if not run_attempt.isdigit() or int(run_attempt) < 1:
        raise ValueError("Unsafe run_attempt")
    stocks, signal_date, pool_path = load_frozen_pool(trade_date)
    output_dir = data_root() / "opening_data" / trade_date / f"run-{run_id}-attempt-{run_attempt}"
    output_dir.mkdir(parents=True, exist_ok=False)
    collected_at = datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(timespec="seconds")
    records, failures = [], []
    attempts_by_code = {}
    for index, stock in enumerate(stocks, 1):
        code = str(stock["code"]).zfill(6)
        last_error = ""
        selected: list[dict] = []
        missing: list[str] = []
        attempts = 0
        for attempts in range(1, MAX_ATTEMPTS + 1):
            try:
                bars = fetch_bars(stock, trade_date)
                selected, missing = select_first_three_bars(bars)
                if not missing:
                    break
                last_error = "Missing/duplicate target bars: " + ",".join(missing)
            except Exception as exc:
                last_error = f"{type(exc).__name__}: {exc}"
            if attempts < MAX_ATTEMPTS:
                time.sleep(1)
        attempts_by_code[code] = attempts
        if len(selected) == 3:
            opening_price = selected[0]["open"]
            for bar in selected:
                records.append({
                    "trade_date": trade_date,
                    "signal_date": signal_date,
                    "board": stock["board"],
                    "code": code,
                    "name": stock.get("name", ""),
                    "opening_price": opening_price,
                    "bar_start": bar["bar_start"],
                    "bar_end": bar["bar_end"],
                    "source_timestamp": bar["timestamp"],
                    "open": bar["open"],
                    "high": bar["high"],
                    "low": bar["low"],
                    "close": bar["close"],
                    "volume": bar["volume"],
                    "source": "Tencent m5",
                    "record_type": "opening_0945",
                })
            status = "COMPLETE"
        else:
            failures.append({
                "trade_date": trade_date, "board": stock["board"], "code": code,
                "name": stock.get("name", ""), "status": "FAIL",
                "attempts": attempts, "missing_bars": ",".join(missing),
                "error": last_error[:500],
            })
            status = "FAIL"
        print(f"[{index}/{len(stocks)}] {code} {stock.get('name','')}: {status}, attempts={attempts}", flush=True)

    bars_path = output_dir / "opening_bars.csv"
    failures_path = output_dir / "failed_codes.csv"
    manifest_path = output_dir / "manifest.json"
    columns = [
        "trade_date", "signal_date", "board", "code", "name", "opening_price",
        "bar_start", "bar_end", "source_timestamp", "open", "high", "low",
        "close", "volume", "source", "record_type",
    ]
    pd.DataFrame(records, columns=columns).to_csv(bars_path, index=False, encoding="utf-8-sig")
    pd.DataFrame(failures, columns=[
        "trade_date", "board", "code", "name", "status", "attempts", "missing_bars", "error"
    ]).to_csv(failures_path, index=False, encoding="utf-8-sig")
    status_counts = Counter(item["status"] for item in failures)
    complete_count = len(stocks) - len(failures)
    manifest = {
        "trade_date": trade_date,
        "run_id": run_id,
        "run_attempt": run_attempt,
        "commit_sha": os.getenv("ASHARE_GITHUB_SHA") or os.getenv("GITHUB_SHA") or "unknown",
        "signal_date": signal_date,
        "pool_file": str(pool_path),
        "output_dir": str(output_dir),
        "pool_count": len(stocks),
        "complete_stock_count": complete_count,
        "failed_stock_count": len(failures),
        "expected_bars_per_stock": 3,
        "saved_bar_count": len(records),
        "expected_intervals": [f"{start}-{end}" for start, end in INTERVALS],
        "timestamp_convention": "Tencent m5 timestamp is bar close time",
        "opening_price_definition": "open of 09:30-09:35 first 5-minute bar",
        "status_counts": dict(status_counts),
        "attempts_by_code": attempts_by_code,
        "collection_time": collected_at,
        "record_type": "historical_opening_data",
        "files": {
            "opening_bars": str(bars_path),
            "failed_codes": str(failures_path),
        },
    }
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2), flush=True)
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description="Collect the prior-session main-board limit-up pool opening price and first three 5m bars.")
    parser.add_argument("--trade-date", required=True)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    result = run_backfill(args.trade_date, args.run_id)
    return 0 if result["failed_stock_count"] == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
