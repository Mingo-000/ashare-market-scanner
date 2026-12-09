"""Tencent collection for the 14:40 scan and its embedded daily charts.

This module owns external requests, raw-row parsing and the existing normalized
return contracts. Strategy selection and report presentation remain elsewhere.
"""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

BJ = ZoneInfo('Asia/Shanghai')

import pandas as pd
import requests

from ashare.storage.paths import data_root
from ashare.providers.tencent import (
    DAILY_KLINE_TIMEOUT,
    DAILY_KLINE_URL,
    HEADERS,
    KLINE_URL,
    TIMEOUT,
)

MAX_TARGET_BAR_RETRIES = 1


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



def load_universe(board: str) -> list[dict]:
    """Load the canonical four-board universe used by the 14:40 collection."""
    import pandas as pd
    from ashare.storage.paths import universe_path

    path = universe_path(board)
    frame = pd.read_csv(path, dtype=str, encoding="utf-8-sig").fillna("")
    frame = frame[frame["board"].eq(board)].drop_duplicates("code")
    stocks = []
    for _, row in frame.iterrows():
        sec_code = str(row["code"]).strip()
        code = sec_code.split(".")[-1]
        if code and code.isdigit():
            stocks.append({
                "code": code, "name": str(row["name"]).strip(),
                "sec_code": sec_code, "board": board,
            })
    if len(stocks) < 100:
        raise RuntimeError(f"{board}: universe unexpectedly small ({len(stocks)})")
    return sorted(stocks, key=lambda item: item["code"])


def collect_board(
    board: str,
    trade_date: str,
    target_time: str = "14:40",
    max_workers: int = 12,
    collection_start_time: str | None = None,
) -> dict:
    """Collect a point or range of 5-minute bars and persist only the selected bars."""
    import concurrent.futures
    import json
    import time
    from ashare.storage.paths import data_root

    started = time.monotonic()
    collection_start_time = (collection_start_time or target_time).strip()
    start_clock = datetime.strptime(collection_start_time, "%H:%M").time()
    end_clock = datetime.strptime(target_time, "%H:%M").time()
    if start_clock > end_clock:
        raise ValueError("collection_start_time must be <= target_time")
    stocks = load_universe(board)
    def has_target(result):
        return sum(
            bar["dt"].strftime("%Y-%m-%d %H:%M") == f"{trade_date} {target_time}"
            for bar in result[1]
        ) == 1

    results_by_code, errors_by_code = {}, {}
    retry_counts = {stock["code"]: 0 for stock in stocks}
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {pool.submit(fetch, stock, trade_date): stock for stock in stocks}
        for future in concurrent.futures.as_completed(futures):
            stock = futures[future]
            code = stock["code"]
            try:
                results_by_code[code] = future.result()
            except Exception as exc:
                errors_by_code[code] = {"code": code, "error": repr(exc)[:160]}

    # Retry only request failures or stocks without exactly one target bar.
    # Each stock receives at most one retry (two requests total).
    for retry_number in range(1, MAX_TARGET_BAR_RETRIES + 1):
        missing = [
            stock for stock in stocks
            if stock["code"] not in results_by_code
            or not has_target(results_by_code[stock["code"]])
        ]
        if not missing:
            break
        time.sleep(0.25)
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as pool:
            futures = {pool.submit(fetch, stock, trade_date): stock for stock in missing}
            for future in concurrent.futures.as_completed(futures):
                stock = futures[future]
                code = stock["code"]
                retry_counts[code] = retry_number
                try:
                    results_by_code[code] = future.result()
                    errors_by_code.pop(code, None)
                except Exception as exc:
                    errors_by_code[code] = {"code": code, "error": repr(exc)[:160]}

    results = []
    raw_failures = []
    for stock in stocks:
        code = stock["code"]
        result = results_by_code.get(code)
        if result is not None and has_target(result):
            item_stock, raw_bars, stats = result
            session_bars = [
                bar for bar in raw_bars
                if bar["dt"].strftime("%Y-%m-%d") == trade_date
                and bar["dt"].strftime("%H:%M") <= target_time
            ]
            selected_bars = [
                bar for bar in session_bars
                if collection_start_time <= bar["dt"].strftime("%H:%M") <= target_time
            ]
            if not selected_bars or not any(
                bar["dt"].strftime("%H:%M") == target_time for bar in selected_bars
            ):
                raw_failures.append({"code": code, "name": stock.get("name", ""), "board": board,
                    "failure_stage": "collection", "request_count": 1 + retry_counts[code],
                    "error": "selected_interval_missing_target_bar", "data_status": "FAIL"})
                continue
            session_summary = {
                "session_start_time": session_bars[0]["dt"].strftime("%H:%M") if session_bars else None,
                "session_end_time": target_time,
                "session_open": float(session_bars[0]["open"]),
                "session_high": max(float(bar["high"]) for bar in session_bars),
                "session_low": min(float(bar["low"]) for bar in session_bars),
                "session_volume_raw": sum(float(bar["volume"]) for bar in session_bars),
                "session_bar_count": len(session_bars),
            }
            results.append((item_stock, selected_bars, {
                **stats, "request_count": 1 + retry_counts[code],
                "session_summary": session_summary,
            }))
        else:
            error = errors_by_code.get(code, {}).get("error", f"target_bar_missing_after_{1 + retry_counts[code]}_requests")
            raw_failures.append({"code": code, "name": stock.get("name", ""), "board": board,
                "failure_stage": "collection", "request_count": 1 + retry_counts[code],
                "error": error, "data_status": "FAIL"})
    # No suspension classification or exemption: two reads without a target bar = FAIL.
    suspended, failures = [], raw_failures
    errors = failures
    request_errors = failures
    missing_target_codes = [item["code"] for item in failures]
    suspended_codes = []
    valid = len(results)
    suspended_count = 0
    failed_count = len(failures)
    coverage = valid / max(len(stocks), 1)
    accounted_coverage = coverage
    tradable_universe = len(stocks)
    tradable_coverage = coverage
    missing_target_bar_count = len(failures)
    raw = sum(stats["raw"] for _, _, stats in results)
    parsed = sum(stats["parsed"] for _, _, stats in results)
    bad = sum(stats["bad"] for _, _, stats in results)
    status = "PASS" if len(stocks) > 0 and valid + suspended_count == len(stocks) and failed_count == 0 else ("PARTIAL" if valid + suspended_count > 0 else "FAILED")

    artifact_dir = data_root() / "boards" / board / "intraday_5m" / trade_date
    artifact_dir.mkdir(parents=True, exist_ok=True)
    run_stamp = datetime.now().strftime("%Y%m%dT%H%M%S%f")
    artifact = artifact_dir / f"{board}_{run_stamp}.json"
    failure_csv = artifact_dir / f"{board}_{run_stamp}_failed_codes.csv"
    pd.DataFrame([{"trade_date":trade_date,"board":board,"code":x.get("code",""),"name":x.get("name",""),
        "status":x.get("data_status","FAIL"),"request_count":x.get("request_count",0),"error":x.get("error","")} for x in failures],
        columns=["trade_date","board","code","name","status","request_count","error"]).to_csv(failure_csv,index=False,encoding="utf-8-sig")
    payload = {
        "trade_date": trade_date,
        "target_time": target_time,
        "board": board,
        "source": "tencent_native_5m_kline",
        "universe_count": len(stocks),
        "valid_target_bars": valid,
        "missing_target_codes": missing_target_codes,
        "suspended_count": suspended_count,
        "suspended_codes": suspended_codes,
        "suspended": suspended,
        "failed_count": failed_count,
        "request_error_count": len(request_errors),
        "missing_target_bar_count": missing_target_bar_count,
        "coverage": round(coverage, 6),
        "accounted_coverage": round(accounted_coverage, 6),
        "tradable_coverage": round(tradable_coverage, 6) if tradable_coverage is not None else None,
        "status": status,
        "failures": failures,
        "failed_codes_csv": str(failure_csv),
        "universe": stocks,
        "target_bar_retry_attempts": retry_counts,
        "max_target_bar_retries": MAX_TARGET_BAR_RETRIES,
        "max_target_bar_requests": 1 + MAX_TARGET_BAR_RETRIES,
        "raw_rows": raw,
        "parsed_rows": parsed,
        "bad_rows": bad,
        "request_errors": request_errors,
        "collected_at": datetime.now(BJ).isoformat(timespec="seconds"),
        "elapsed_seconds": round(time.monotonic() - started, 2),
        "collection_start_time": collection_start_time,
        "collection_end_time": target_time,
        "target_interval": (
            f"{(datetime.strptime(target_time, '%H:%M') - timedelta(minutes=5)).strftime('%H:%M')}-{target_time}"
            if collection_start_time == target_time else f"{collection_start_time}-{target_time}"
        ),
        "target_bar_end_time": target_time,
        "stocks": [
            {
                "stock": stock,
                "bars": [{**bar, "dt": bar["dt"].isoformat()} for bar in bars],
                "target_bar": next(
                    (
                        {**bar, "dt": bar["dt"].isoformat()}
                        for bar in bars
                        if bar["dt"].strftime("%Y-%m-%d %H:%M") == f"{trade_date} {target_time}"
                    ),
                    None,
                ),
                "target_close": next(
                    (
                        bar["close"]
                        for bar in bars
                        if bar["dt"].strftime("%Y-%m-%d %H:%M") == f"{trade_date} {target_time}"
                    ),
                    None,
                ),
                "parse_stats": {k: v for k, v in stats.items() if k != "session_summary"},
                "session_summary": stats.get("session_summary", {}),
            }
            for stock, bars, stats in results
        ],
    }
    temporary = artifact.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(artifact)

    return {
        "stocks": stocks, "results": results, "errors": errors, "failures": failures,
        "suspended": suspended, "suspended_count": suspended_count, "suspended_codes": suspended_codes,
        "failed_count": failed_count, "request_errors": request_errors,
        "request_error_count": len(request_errors), "missing_target_bar_count": missing_target_bar_count,
        "valid_target_bars": valid, "missing_target_codes": missing_target_codes,
        "coverage": round(coverage, 6), "accounted_coverage": round(accounted_coverage, 6),
        "tradable_coverage": round(tradable_coverage, 6) if tradable_coverage is not None else None,
        "status": status, "target_bar_retry_attempts": retry_counts, "failed_codes_csv": str(failure_csv), "raw_rows": raw,
        "parsed_rows": parsed, "bad_rows": bad,
        "collection_file": str(artifact),
        "elapsed_seconds": round(time.monotonic() - started, 2),
    }
