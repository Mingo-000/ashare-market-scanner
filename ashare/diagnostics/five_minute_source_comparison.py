"""Tencent-vs-BaoStock five-minute timestamp comparison diagnostics."""
from __future__ import annotations

import concurrent.futures as cf
from datetime import datetime, timedelta

import requests

from ashare.providers.tencent import HEADERS, KLINE_URL, TIMEOUT


def parse_tencent_timestamp(value: str) -> datetime:
    stamp = str(value).strip()
    for fmt in ("%Y%m%d%H%M", "%Y%m%d %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(stamp, fmt)
        except ValueError:
            pass
    raise ValueError("unsupported timestamp " + repr(stamp))


def fetch_tencent_one(stock: dict, trade_date: str, get=None) -> tuple[str, dict]:
    get = get or requests.get
    code = stock["code"].split(".")[-1]
    symbol = "sh" + code
    try:
        response = get(
            KLINE_URL,
            params={"param": f"{symbol},m5,,,640"},
            headers=HEADERS,
            timeout=TIMEOUT,
        )
        response.raise_for_status()
        payload = response.json()
        node = (payload.get("data", {}).get(symbol, {}) or {})
        raw_rows = node.get("m5", []) or []
        parsed, parse_errors = [], []
        for item in raw_rows:
            if not isinstance(item, (list, tuple)) or len(item) < 6:
                continue
            try:
                raw_dt = parse_tencent_timestamp(item[0])
                if raw_dt.strftime("%Y-%m-%d") != trade_date:
                    continue
                parsed.append({
                    "raw_time": raw_dt.strftime("%Y%m%d%H%M"),
                    "raw_dt": raw_dt,
                    "plus5_dt": raw_dt + timedelta(minutes=5),
                    "open": float(item[1]), "close": float(item[2]),
                    "high": float(item[3]), "low": float(item[4]),
                    "volume": float(item[5]),
                })
            except Exception as exc:
                if len(parse_errors) < 3:
                    parse_errors.append(repr(exc))
        parsed.sort(key=lambda row: row["raw_dt"])
        return stock["code"], {
            "http_ok": True, "raw_row_count": len(raw_rows),
            "parsed_target_day_count": len(parsed), "rows": parsed,
            "parse_errors": parse_errors, "response_keys": sorted(node.keys()),
        }
    except Exception as exc:
        return stock["code"], {"http_ok": False, "error": repr(exc), "rows": []}


def fetch_tencent_all(stocks: list[dict], trade_date: str, get=None, max_workers: int = 16) -> dict:
    results = {}
    with cf.ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = [pool.submit(fetch_tencent_one, stock, trade_date, get) for stock in stocks]
        for index, future in enumerate(cf.as_completed(futures), 1):
            code, data = future.result()
            results[code] = data
            if index % 100 == 0 or index == len(futures):
                print(f"Tencent progress {index}/{len(futures)}", flush=True)
    return results


def baostock_bar_time(row: dict):
    stamp = str(row.get("time", "")).strip()
    if len(stamp) < 14:
        return None
    try:
        return datetime.strptime(stamp[:14], "%Y%m%d%H%M%S")
    except ValueError:
        return None


def compare_five_minute_sources(
    stocks: list[dict],
    baostock_by_code: dict[str, list[dict]],
    tencent_by_code: dict[str, dict],
    baostock_errors_by_code: dict[str, str] | None = None,
) -> dict:
    baostock_errors_by_code = baostock_errors_by_code or {}
    comparison = []
    raw_time_matches = plus5_time_matches = 0
    raw_close_matches = plus5_close_matches = 0
    baostock_total = tencent_http_ok = tencent_raw_rows = tencent_parsed_rows = 0
    stocks_with_48 = 0

    for stock in stocks:
        code = stock["code"]
        baostock_rows = baostock_by_code.get(code, [])
        tencent_data = tencent_by_code.get(code, {})
        tencent_rows = tencent_data.get("rows", [])
        baostock_map = {}
        for row in baostock_rows:
            stamp = baostock_bar_time(row)
            if stamp:
                baostock_map[stamp.strftime("%Y%m%d%H%M")] = row
        raw_map = {row["raw_time"]: row for row in tencent_rows}
        plus5_map = {row["plus5_dt"].strftime("%Y%m%d%H%M"): row for row in tencent_rows}
        raw_common = set(baostock_map) & set(raw_map)
        plus5_common = set(baostock_map) & set(plus5_map)
        raw_close = sum(
            abs(float(baostock_map[key]["close"]) - raw_map[key]["close"]) < 0.0001
            for key in raw_common if baostock_map[key].get("close", "") not in ("", None)
        )
        plus5_close = sum(
            abs(float(baostock_map[key]["close"]) - plus5_map[key]["close"]) < 0.0001
            for key in plus5_common if baostock_map[key].get("close", "") not in ("", None)
        )
        raw_time_matches += len(raw_common)
        plus5_time_matches += len(plus5_common)
        raw_close_matches += raw_close
        plus5_close_matches += plus5_close
        baostock_total += len(baostock_rows)
        if len(baostock_rows) >= 48:
            stocks_with_48 += 1
        if tencent_data.get("http_ok"):
            tencent_http_ok += 1
        tencent_raw_rows += tencent_data.get("raw_row_count", 0)
        tencent_parsed_rows += len(tencent_rows)
        baostock_times = sorted(baostock_map)
        tencent_times = sorted(raw_map)
        comparison.append({
            "code": code, "name": stock.get("name", ""),
            "baostock_rows": len(baostock_rows),
            "baostock_first_time": baostock_times[0] if baostock_times else None,
            "baostock_last_time": baostock_times[-1] if baostock_times else None,
            "tencent_target_day_rows": len(tencent_rows),
            "tencent_first_raw_time": tencent_times[0] if tencent_times else None,
            "tencent_last_raw_time": tencent_times[-1] if tencent_times else None,
            "same_time_matches_raw_label": len(raw_common),
            "same_time_matches_after_plus5": len(plus5_common),
            "close_matches_raw_label": raw_close,
            "close_matches_after_plus5": plus5_close,
            "baostock_error": baostock_errors_by_code.get(code),
            "tencent_error": tencent_data.get("error"),
        })

    return {
        "baostock_rows_total": baostock_total,
        "baostock_stocks_with_48_or_more_bars": stocks_with_48,
        "tencent_http_success_stocks": tencent_http_ok,
        "tencent_raw_rows_total": tencent_raw_rows,
        "tencent_parsed_target_day_rows": tencent_parsed_rows,
        "tencent_stocks_with_target_day_rows": sum(1 for item in tencent_by_code.values() if item.get("rows")),
        "timestamp_match_count_using_raw_tencent_label": raw_time_matches,
        "timestamp_match_count_using_tencent_label_plus_5min": plus5_time_matches,
        "close_match_count_using_raw_tencent_label": raw_close_matches,
        "close_match_count_using_tencent_label_plus_5min": plus5_close_matches,
        "tencent_timestamp_alignment_verdict": (
            "RAW_LABEL_MATCHES_BETTER" if raw_time_matches > plus5_time_matches
            else "PLUS_5_MIN_MATCHES_BETTER" if plus5_time_matches > raw_time_matches
            else "TIE_OR_NO_MATCH"
        ),
        "comparison_sample_first_20": comparison[:20],
    }
