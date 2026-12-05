"""Tencent collection for the 14:40 scan and its embedded daily charts.

This module owns external requests, raw-row parsing and the existing normalized
return contracts. Strategy selection and report presentation remain elsewhere.
"""
from datetime import datetime

import pandas as pd
import requests

from ashare.providers.tencent import (
    DAILY_KLINE_TIMEOUT,
    DAILY_KLINE_URL,
    HEADERS,
    KLINE_URL,
    TIMEOUT,
)


def parse_time(value):
    raw = str(value).strip()
    for fmt in (
        "%Y%m%d%H%M",
        "%Y%m%d %H:%M",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
    ):
        try:
            return datetime.strptime(raw, fmt)
        except ValueError:
            pass
    raise ValueError(f"unsupported timestamp {raw!r}")


def fetch(stock, trade_date):
    """Fetch and normalize Tencent intraday bars using the legacy contract."""
    symbol = ("sh" if stock["sec_code"].startswith("sh.") else "sz") + stock["code"]
    response = requests.get(
        KLINE_URL,
        params={"param": f"{symbol},m5,,,640"},
        headers=HEADERS,
        timeout=TIMEOUT,
    )
    response.raise_for_status()
    node = (response.json().get("data", {}).get(symbol, {}) or {})
    raw_rows = node.get("m5", []) or []
    bars = []
    bad = 0
    for row in raw_rows:
        try:
            if not isinstance(row, (list, tuple)) or len(row) < 6:
                raise ValueError("short row")
            bars.append(
                {
                    "dt": parse_time(row[0]),
                    "open": float(row[1]),
                    "close": float(row[2]),
                    "high": float(row[3]),
                    "low": float(row[4]),
                    "volume": float(row[5]),
                }
            )
        except Exception:
            bad += 1
    bars.sort(key=lambda item: item["dt"])
    return stock, bars, {"raw": len(raw_rows), "parsed": len(bars), "bad": bad}


def fetch_daily_chart_history(stock, trade_date):
    """Fetch ~3 calendar months of daily OHLCV, ending no later than scan date."""
    symbol = ("sh" if stock["sec_code"].startswith("sh.") else "sz") + stock["code"]
    response = requests.get(
        DAILY_KLINE_URL,
        params={"param": f"{symbol},day,,,120,qfq"},
        headers=HEADERS,
        timeout=DAILY_KLINE_TIMEOUT,
    )
    response.raise_for_status()
    node = (response.json().get("data", {}).get(symbol, {}) or {})
    raw_rows = node.get("qfqday") or node.get("day") or []
    rows = []
    cutoff = pd.Timestamp(trade_date)
    for row in raw_rows:
        try:
            date = pd.to_datetime(row[0], errors="raise")
            if date > cutoff:
                continue
            rows.append(
                {
                    "date": date,
                    "open": float(row[1]),
                    "close": float(row[2]),
                    "high": float(row[3]),
                    "low": float(row[4]),
                    "volume": float(row[5]),
                }
            )
        except Exception:
            continue
    frame = pd.DataFrame(rows).drop_duplicates("date").sort_values("date")
    if frame.empty:
        raise RuntimeError(f"No daily chart bars for {symbol} through {trade_date}")
    frame = frame[
        frame["date"] >= cutoff - pd.DateOffset(months=3)
    ].copy()
    if len(frame) < 30:
        raise RuntimeError(
            f"Only {len(frame)} daily bars in three-month chart window for {symbol}"
        )
    for window in (5, 10, 20, 60):
        frame[f"ma{window}"] = frame["close"].rolling(
            window, min_periods=window
        ).mean()
    return frame
