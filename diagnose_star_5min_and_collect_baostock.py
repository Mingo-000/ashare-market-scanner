#!/usr/bin/env python3
"""Compare Tencent native 5m timestamps with BaoStock and persist full-day STAR 5m data."""
import csv
import concurrent.futures as cf
import json
import re
import socket
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

import baostock as bs
import requests

from scan_star_afternoon import URL, HEADERS, TIMEOUT

BJ = timezone(timedelta(hours=8))
NOW = datetime.now(BJ)
TODAY = NOW.date()
OUT = Path("output")
DATA_DIR = Path("data/boards/star/intraday")
OUT.mkdir(exist_ok=True)
DATA_DIR.mkdir(parents=True, exist_ok=True)
FIELDS = "date,time,code,open,high,low,close,volume,amount,adjustflag"
socket.setdefaulttimeout(30)
MAX_RETRIES = 3


def get_target_trade_date():
    login = bs.login()
    if login.error_code != "0":
        raise RuntimeError("BaoStock login failed: " + login.error_msg)
    try:
        cal = bs.query_trade_dates(
            start_date=(TODAY - timedelta(days=30)).isoformat(),
            end_date=TODAY.isoformat()
        )
        if cal.error_code != "0":
            raise RuntimeError("Trade calendar query failed: " + cal.error_msg)
        days = []
        while cal.next():
            row = dict(zip(cal.fields, cal.get_row_data()))
            if row.get("is_trading_day") == "1":
                days.append(row.get("calendar_date"))
        if cal.error_code != "0":
            raise RuntimeError("Trade calendar read failed: " + cal.error_msg)
        # BaoStock's 5-minute bars for the current session were not yet
        # available at 15:15 Beijing in the live test. Collect the latest
        # strictly completed prior session (T+1), not today's partial/empty data.
        completed = [d for d in days if d and d < TODAY.isoformat()]
        if not completed:
            raise RuntimeError("No completed trading date found in BaoStock calendar")
        return max(completed)
    finally:
        bs.logout()


def load_universe():
    path = Path("data/boards/star/universe.csv")
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    result = []
    seen = set()
    for row in rows:
        code = (row.get("code") or "").strip()
        name = (row.get("name") or "").strip()
        if re.fullmatch(r"sh\.(688|689)\d{3}", code) and code not in seen:
            result.append({"code": code, "name": name})
            seen.add(code)
    if len(result) < 400:
        raise RuntimeError(f"STAR universe unexpectedly small: {len(result)}")
    return sorted(result, key=lambda x: x["code"])


def parse_tencent_timestamp(value):
    stamp = str(value).strip()
    for fmt in ("%Y%m%d%H%M", "%Y%m%d %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(stamp, fmt)
        except ValueError:
            pass
    raise ValueError("unsupported timestamp " + repr(stamp))


def fetch_tencent_one(stock, trade_date):
    code = stock["code"].split(".")[-1]
    sym = "sh" + code
    try:
        r = requests.get(URL, params={"param": f"{sym},m5,,,640"}, headers=HEADERS, timeout=TIMEOUT)
        r.raise_for_status()
        obj = r.json()
        node = (obj.get("data", {}).get(sym, {}) or {})
        rows = node.get("m5", []) or []
        parsed = []
        parse_errors = []
        for x in rows:
            if not isinstance(x, (list, tuple)) or len(x) < 6:
                continue
            try:
                raw_dt = parse_tencent_timestamp(x[0])
                if raw_dt.strftime("%Y-%m-%d") != trade_date:
                    continue
                parsed.append({
                    "raw_time": raw_dt.strftime("%Y%m%d%H%M"),
                    "raw_dt": raw_dt,
                    "plus5_dt": raw_dt + timedelta(minutes=5),
                    "open": float(x[1]), "close": float(x[2]),
                    "high": float(x[3]), "low": float(x[4]),
                    "volume": float(x[5]),
                })
            except Exception as exc:
                if len(parse_errors) < 3:
                    parse_errors.append(repr(exc))
        parsed.sort(key=lambda x: x["raw_dt"])
        return stock["code"], {
            "http_ok": True, "raw_row_count": len(rows),
            "parsed_target_day_count": len(parsed),
            "rows": parsed, "parse_errors": parse_errors,
            "response_keys": sorted(node.keys()),
        }
    except Exception as exc:
        return stock["code"], {"http_ok": False, "error": repr(exc), "rows": []}


def fetch_baostock_one(code, trade_date):
    last_error = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            rs = bs.query_history_k_data_plus(
                code, FIELDS, start_date=trade_date, end_date=trade_date,
                frequency="5", adjustflag="3"
            )
            if rs.error_code != "0":
                raise RuntimeError("query " + rs.error_code + ": " + rs.error_msg)
            rows = []
            while rs.next():
                row = dict(zip(rs.fields, rs.get_row_data()))
                if row.get("date") == trade_date:
                    rows.append(row)
            if rs.error_code != "0":
                raise RuntimeError("read " + rs.error_code + ": " + rs.error_msg)
            return rows, None, attempt - 1
        except Exception as exc:
            last_error = repr(exc)
            try:
                bs.logout()
            except Exception:
                pass
            if attempt < MAX_RETRIES:
                login = bs.login()
                if login.error_code != "0":
                    last_error += "; relogin failed: " + login.error_msg
                time.sleep(attempt)
    return [], last_error, MAX_RETRIES - 1


def bs_bar_time(row):
    stamp = str(row.get("time", "")).strip()
    if len(stamp) < 14:
        return None
    try:
        return datetime.strptime(stamp[:14], "%Y%m%d%H%M%S")
    except ValueError:
        return None


def main():
    t0 = time.monotonic()
    trade_date = get_target_trade_date()
    stocks = load_universe()
    report = {
        "tested_at_beijing": NOW.isoformat(),
        "trade_date_collected": trade_date,
        "universe_count": len(stocks),
        "provider_primary": "BaoStock query_history_k_data_plus frequency=5 adjustflag=3",
        "provider_comparison": "Tencent Finance native m5 endpoint",
        "fields": FIELDS,
        "note": "BaoStock rows are saved as raw returned fields. Tencent timestamp comparison checks both raw label and raw label + 5 minutes; no assumption is made about timestamp semantics.",
    }

    print(f"Target completed trade date: {trade_date}; STAR stocks: {len(stocks)}", flush=True)
    print("Stage 1/3: querying Tencent 5-minute endpoint for all STAR stocks...", flush=True)
    tencent = {}
    with cf.ThreadPoolExecutor(max_workers=16) as pool:
        futures = [pool.submit(fetch_tencent_one, s, trade_date) for s in stocks]
        for i, future in enumerate(cf.as_completed(futures), 1):
            code, data = future.result()
            tencent[code] = data
            if i % 100 == 0 or i == len(futures):
                print(f"Tencent progress {i}/{len(futures)}", flush=True)

    print("Stage 2/3: logging into BaoStock and collecting full-day 5-minute rows...", flush=True)
    login = bs.login()
    if login.error_code != "0":
        raise RuntimeError("BaoStock login failed: " + login.error_msg)

    all_rows = []
    per_stock = {}
    errors = []
    retries_total = 0
    try:
        for i, stock in enumerate(stocks, 1):
            rows, error, retries = fetch_baostock_one(stock["code"], trade_date)
            retries_total += retries
            per_stock[stock["code"]] = rows
            if error:
                errors.append({"code": stock["code"], "error": error})
            for row in rows:
                row = dict(row)
                row["name"] = stock["name"]
                all_rows.append(row)
            if i % 50 == 0 or i == len(stocks):
                print(f"BaoStock progress {i}/{len(stocks)}; accumulated rows={len(all_rows)}; errors={len(errors)}", flush=True)
    finally:
        try:
            bs.logout()
        except Exception:
            pass

    print("Stage 3/3: comparing timestamp alignment and writing files...", flush=True)
    comparison = []
    raw_time_matches = 0
    plus5_time_matches = 0
    raw_close_matches = 0
    plus5_close_matches = 0
    bs_total = 0
    tencent_http_ok = 0
    tencent_raw_rows = 0
    tencent_parsed_rows = 0
    stocks_with_48 = 0
    for stock in stocks:
        code = stock["code"]
        b_rows = per_stock.get(code, [])
        t_data = tencent.get(code, {})
        t_rows = t_data.get("rows", [])
        bs_map = {}
        for row in b_rows:
            dt = bs_bar_time(row)
            if dt:
                bs_map[dt.strftime("%Y%m%d%H%M")] = row
        raw_map = {x["raw_time"]: x for x in t_rows}
        plus5_map = {x["plus5_dt"].strftime("%Y%m%d%H%M"): x for x in t_rows}
        raw_common = set(bs_map) & set(raw_map)
        plus5_common = set(bs_map) & set(plus5_map)
        raw_close = sum(
            abs(float(bs_map[k]["close"]) - raw_map[k]["close"]) < 0.0001
            for k in raw_common if bs_map[k].get("close", "") not in ("", None)
        )
        plus5_close = sum(
            abs(float(bs_map[k]["close"]) - plus5_map[k]["close"]) < 0.0001
            for k in plus5_common if bs_map[k].get("close", "") not in ("", None)
        )
        raw_time_matches += len(raw_common)
        plus5_time_matches += len(plus5_common)
        raw_close_matches += raw_close
        plus5_close_matches += plus5_close
        bs_total += len(b_rows)
        if len(b_rows) >= 48:
            stocks_with_48 += 1
        if t_data.get("http_ok"):
            tencent_http_ok += 1
        tencent_raw_rows += t_data.get("raw_row_count", 0)
        tencent_parsed_rows += len(t_rows)
        bs_times = sorted(bs_map)
        t_raw_times = sorted(raw_map)
        comparison.append({
            "code": code, "name": stock["name"],
            "baostock_rows": len(b_rows),
            "baostock_first_time": bs_times[0] if bs_times else None,
            "baostock_last_time": bs_times[-1] if bs_times else None,
            "tencent_target_day_rows": len(t_rows),
            "tencent_first_raw_time": t_raw_times[0] if t_raw_times else None,
            "tencent_last_raw_time": t_raw_times[-1] if t_raw_times else None,
            "same_time_matches_raw_label": len(raw_common),
            "same_time_matches_after_plus5": len(plus5_common),
            "close_matches_raw_label": raw_close,
            "close_matches_after_plus5": plus5_close,
            "baostock_error": next((e["error"] for e in errors if e["code"] == code), None),
            "tencent_error": t_data.get("error"),
        })

    csv_path = DATA_DIR / f"{trade_date}_5min_baostock.csv"
    columns = list(FIELDS.split(",")) + ["name"]
    if all_rows:
        with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(all_rows)
    elif csv_path.exists():
        csv_path.unlink()

    report.update({
        "baostock_login_and_queries_completed": True,
        "baostock_rows_total": len(all_rows),
        "baostock_stocks_with_any_rows": sum(1 for x in per_stock.values() if x),
        "baostock_stocks_with_48_or_more_bars": stocks_with_48,
        "baostock_query_errors": len(errors),
        "baostock_retries": retries_total,
        "expected_regular_session_bars_per_stock": 48,
        "tencent_http_success_stocks": tencent_http_ok,
        "tencent_raw_rows_total": tencent_raw_rows,
        "tencent_parsed_target_day_rows": tencent_parsed_rows,
        "tencent_stocks_with_target_day_rows": sum(1 for x in tencent.values() if x.get("rows")),
        "timestamp_match_count_using_raw_tencent_label": raw_time_matches,
        "timestamp_match_count_using_tencent_label_plus_5min": plus5_time_matches,
        "close_match_count_using_raw_tencent_label": raw_close_matches,
        "close_match_count_using_tencent_label_plus_5min": plus5_close_matches,
        "tencent_timestamp_alignment_verdict": (
            "RAW_LABEL_MATCHES_BETTER" if raw_time_matches > plus5_time_matches
            else "PLUS_5_MIN_MATCHES_BETTER" if plus5_time_matches > raw_time_matches
            else "TIE_OR_NO_MATCH"
        ),
        "baostock_data_csv": str(csv_path) if all_rows else None,
        "baostock_data_csv_bytes": csv_path.stat().st_size if csv_path.exists() else 0,
        "comparison_sample_first_20": comparison[:20],
        "baostock_errors_sample": errors[:50],
        "elapsed_seconds": round(time.monotonic() - t0, 2),
    })
    report["collection_verdict"] = (
        "BAOSTOCK_FULL_UNIVERSE_COLLECTED"
        if len(all_rows) > 0 and not errors and stocks_with_48 == len(stocks)
        else "BAOSTOCK_DATA_NOT_YET_AVAILABLE"
        if len(all_rows) == 0 and not errors
        else "BAOSTOCK_PARTIAL_OR_ERRORS"
    )
    report_path = OUT / f"star_5min_source_comparison_{trade_date}.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
    print(f"CSV_PATH={csv_path}", flush=True)
    print(f"REPORT_PATH={report_path}", flush=True)
    if report["collection_verdict"] != "BAOSTOCK_FULL_UNIVERSE_COLLECTED":
        raise SystemExit("BaoStock collection incomplete; inspect report before use")


if __name__ == "__main__":
    main()
