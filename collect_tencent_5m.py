#!/usr/bin/env python3
"""Collect raw Tencent 5-minute bars into the authoritative data branch.

This is an opt-in collector. It performs no analysis, scoring, charting, email,
or Git push. Run only after the data workflow explicitly checks out this branch.
"""
import argparse
import concurrent.futures as cf
import csv
import json
import os
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

import requests

BJ = timezone(timedelta(hours=8))
URL = "https://ifzq.gtimg.cn/appstock/app/kline/mkline"
HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Referer": "https://gu.qq.com/",
    "Accept": "application/json,text/plain,*/*",
}
TIMEOUT = (5, 12)
BOARDS = ("main_sh", "main_sz", "chinext", "star")


def parse_time(value):
    value = str(value).strip()
    for fmt in ("%Y%m%d%H%M", "%Y%m%d %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(value, fmt).replace(tzinfo=BJ)
        except ValueError:
            pass
    raise ValueError("unsupported Tencent 5m timestamp: " + value)


def load_universe(board):
    base = Path("data") / "boards" / board
    universe_path = base / "universe.csv"
    # Some historical board datasets do not carry a separate universe.csv.
    # In that case, use the latest daily snapshot as the authoritative pool.
    if universe_path.exists():
        source_path = universe_path
    else:
        daily_files = sorted((base / "daily").glob("*.csv"))
        if not daily_files:
            raise FileNotFoundError("missing universe.csv and daily snapshots for " + board)
        source_path = daily_files[-1]
    rows = []
    with source_path.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            row_board = str(row.get("board", board)).strip()
            if row_board and row_board != board:
                continue
            sec_code = str(row.get("code", "")).strip()
            code = sec_code.split(".")[-1]
            if code.isdigit():
                prefix = sec_code.split(".")[0] if "." in sec_code else ("sh" if board in ("main_sh", "star") else "sz")
                rows.append({
                    "code": code,
                    "name": str(row.get("name", "")).strip(),
                    "sec_code": prefix + "." + code,
                    "board": board,
                })
    if not rows:
        raise RuntimeError(board + ": empty universe from " + str(source_path))
    return sorted({item["code"]: item for item in rows}.values(), key=lambda item: item["code"])


def fetch_one(stock, trade_date, cutoff, attempts=3):
    symbol = ("sh" if stock["sec_code"].startswith("sh.") else "sz") + stock["code"]
    last_error = None
    for attempt in range(1, attempts + 1):
        try:
            response = requests.get(
                URL,
                params={"param": f"{symbol},m5,,,640"},
                headers=HEADERS,
                timeout=TIMEOUT,
            )
            response.raise_for_status()
            node = (response.json().get("data", {}).get(symbol) or {})
            raw = node.get("m5", []) or []
            bars = []
            bad_rows = 0
            for item in raw:
                try:
                    if not isinstance(item, (list, tuple)) or len(item) < 6:
                        raise ValueError("short row")
                    dt = parse_time(item[0])
                    if dt.date().isoformat() != trade_date or dt.strftime("%H:%M") > cutoff:
                        continue
                    bars.append({
                        "timestamp": dt.isoformat(),
                        "open": float(item[1]),
                        "close": float(item[2]),
                        "high": float(item[3]),
                        "low": float(item[4]),
                        "volume_raw": float(item[5]),
                    })
                except Exception:
                    bad_rows += 1
            bars.sort(key=lambda bar: bar["timestamp"])
            return {
                "code": stock["code"],
                "name": stock["name"],
                "board": stock["board"],
                "bars": bars,
                "raw_rows": len(raw),
                "parsed_rows": len(bars),
                "bad_rows": bad_rows,
                "error": None,
            }
        except Exception as exc:
            last_error = repr(exc)[:300]
            if attempt < attempts:
                time.sleep(0.5 * attempt)
    return {
        "code": stock["code"],
        "name": stock["name"],
        "board": stock["board"],
        "bars": [],
        "raw_rows": 0,
        "parsed_rows": 0,
        "bad_rows": 0,
        "error": last_error or "unknown_error",
    }


def collect_board(board, trade_date, cutoff, workers):
    universe = load_universe(board)
    results = []
    with cf.ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(fetch_one, stock, trade_date, cutoff) for stock in universe]
        for future in cf.as_completed(futures):
            results.append(future.result())
    results.sort(key=lambda item: item["code"])
    success = sum(1 for item in results if item["bars"])
    payload = {
        "dataset": "tencent_intraday_5m",
        "schema_version": "1.0",
        "source": "Tencent native m5 endpoint",
        "trade_date": trade_date,
        "timezone": "Asia/Shanghai",
        "board": board,
        "cutoff_time": cutoff,
        "volume_unit": "shares" if board == "star" else "lots",
        "timestamp_semantics": "provider timestamp preserved; bar interval semantics not inferred",
        "universe_count": len(universe),
        "stocks_with_bars": success,
        "stocks_without_bars": len(universe) - success,
        "collected_at": datetime.now(BJ).isoformat(),
        "records": results,
    }
    target = Path("data") / "boards" / board / "intraday_5m" / f"{trade_date}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_suffix(".json.tmp")
    temp.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    temp.replace(target)
    return {
        "board": board,
        "trade_date": trade_date,
        "universe_count": len(universe),
        "stocks_with_bars": success,
        "stocks_without_bars": len(universe) - success,
        "path": str(target),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--trade-date", required=True, help="YYYY-MM-DD, Beijing time")
    parser.add_argument("--board", choices=BOARDS + ("all",), default="all")
    parser.add_argument("--cutoff", default="14:40", help="latest included bar timestamp")
    parser.add_argument("--workers", type=int, default=12)
    args = parser.parse_args()
    datetime.strptime(args.trade_date, "%Y-%m-%d")
    datetime.strptime(args.cutoff, "%H:%M")
    boards = BOARDS if args.board == "all" else (args.board,)
    summary = []
    for board in boards:
        summary.append(collect_board(board, args.trade_date, args.cutoff, max(1, args.workers)))
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
