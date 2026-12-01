#!/usr/bin/env python3
"""Read-only 20-symbol STAR Market 5-minute K-line probe via mootdx/TDX.

The test deliberately uses a small STAR sample first. It does not modify
production market-data or strategy workflows.
"""
import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
from mootdx.quotes import Quotes
from mootdx import consts

BJ = timezone(timedelta(hours=8))
NOW = datetime.now(BJ)
TODAY = NOW.strftime("%Y-%m-%d")
SAMPLE_SIZE = 20


def value_to_text(value):
    if pd.isna(value):
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat(sep=" ") if hasattr(value, "hour") else value.isoformat()
    return str(value)


def find_code_column(df):
    for col in ("code", "symbol", "证券代码", "代码"):
        if col in df.columns:
            return col
    return None


def load_star_universe(client):
    frames = []
    for market in (consts.MARKET_SH,):
        frame = client.stocks(market=market)
        if frame is not None and len(frame):
            frames.append(frame.copy())
    if not frames:
        raise RuntimeError("mootdx stocks() returned no Shanghai symbols")
    stocks = pd.concat(frames, ignore_index=False)
    code_col = find_code_column(stocks)
    if code_col:
        codes = stocks[code_col].astype(str).str.extract(r"(\d{6})", expand=False)
    else:
        codes = pd.Series(stocks.index.astype(str), index=stocks.index).str.extract(r"(\d{6})", expand=False)
    stocks = stocks.copy()
    stocks["_code"] = codes.values
    stocks = stocks[stocks["_code"].str.startswith(("688", "689"), na=False)]
    stocks = stocks.drop_duplicates("_code").sort_values("_code")
    if stocks.empty:
        raise RuntimeError("TDX stock list returned no 688/689 STAR symbols")
    return stocks


def get_name(row):
    for key in ("name", "证券名称", "名称"):
        if key in row.index and pd.notna(row[key]):
            return str(row[key])
    return None


def normalize_bars(frame):
    if frame is None or len(frame) == 0:
        return []
    df = frame.copy()
    if "datetime" in df.columns:
        times = pd.to_datetime(df["datetime"], errors="coerce")
    elif "date" in df.columns:
        times = pd.to_datetime(df["date"], errors="coerce")
    else:
        times = pd.to_datetime(df.index, errors="coerce")
    df["_time"] = times
    today = df[df["_time"].dt.strftime("%Y-%m-%d") == TODAY]
    out = []
    for _, row in today.iterrows():
        item = {"datetime": value_to_text(row["_time"])}
        for col in ("open", "high", "low", "close", "vol", "volume", "amount"):
            if col in row.index:
                v = row[col]
                item[col] = None if pd.isna(v) else float(v)
        out.append(item)
    return out


def probe_one(client, stock):
    code = stock["_code"]
    item = {"code": code, "name": get_name(stock)}
    started = time.monotonic()
    try:
        # mootdx frequency=0 is documented as 5-minute bars.
        frame = client.bars(symbol=code, frequency=0, offset=800)
        rows = normalize_bars(frame)
        item.update({
            "status": "nonempty" if rows else "empty_today",
            "today_bar_count": len(rows),
            "first_today_bar": rows[0] if rows else None,
            "last_today_bar": rows[-1] if rows else None,
            "today_bars": rows,
            "returned_frame_rows": 0 if frame is None else int(len(frame)),
            "frame_columns": [] if frame is None else [str(c) for c in frame.columns],
        })
    except Exception as exc:
        item.update({"status": "error", "error": repr(exc)})
    item["elapsed_seconds"] = round(time.monotonic() - started, 3)
    return item


def main():
    started = time.monotonic()
    client = Quotes.factory(
        market="std", multithread=False, heartbeat=True,
        bestip=True, timeout=15
    )
    universe = load_star_universe(client)
    total = len(universe)
    # Deterministic spread across the sorted universe, rather than only the first 20.
    if total > SAMPLE_SIZE:
        positions = [round(i * (total - 1) / (SAMPLE_SIZE - 1)) for i in range(SAMPLE_SIZE)]
        sample = universe.iloc[positions].drop_duplicates("_code")
    else:
        sample = universe
    results = [probe_one(client, row) for _, row in sample.iterrows()]
    counts = {}
    for item in results:
        counts[item["status"]] = counts.get(item["status"], 0) + 1
    report = {
        "provider": "mootdx online Quotes / Tongdaxin protocol",
        "tested_at_beijing": NOW.isoformat(),
        "trade_date": TODAY,
        "board": "STAR Market / 科创板",
        "tdx_star_universe_count": total,
        "sample_count": len(results),
        "sampling": "20 deterministic evenly-spaced codes from the TDX STAR list (or all if fewer)",
        "frequency_parameter": 0,
        "frequency_meaning": "5-minute bars per mootdx documentation",
        "status_counts": counts,
        "nonempty_today_count": counts.get("nonempty", 0),
        "empty_today_count": counts.get("empty_today", 0),
        "error_count": counts.get("error", 0),
        "total_elapsed_seconds": round(time.monotonic() - started, 2),
        "results": results,
        "limitations": [
            "This is a 20-symbol diagnostic sample, not a full-universe reliability test.",
            "Empty bars for the current date may reflect test time, server coverage, or endpoint behavior; they are not automatically treated as request failures.",
            "TDX bar timestamps are preserved as returned; start/end convention has not been inferred.",
            "Volume and amount units have not yet been normalized or cross-validated.",
            "Do not use this result for live trading until target-bar availability and OHLCV are cross-checked against a second source."
        ]
    }
    Path("output").mkdir(exist_ok=True)
    Path("output/mootdx_star_5min_probe.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
    )
    print(json.dumps({k: v for k, v in report.items() if k != "results"}, ensure_ascii=False, indent=2), flush=True)
    for item in results:
        print(json.dumps({k: v for k, v in item.items() if k != "today_bars"}, ensure_ascii=False), flush=True)
    print("DETAIL_FILE=output/mootdx_star_5min_probe.json", flush=True)


if __name__ == "__main__":
    main()
