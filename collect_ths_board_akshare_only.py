#!/usr/bin/env python3
# Manual start trigger: run the approved AKShare-only THS six-month board history collection.
"""AKShare-only Tonghuashun industry/concept board daily history collector.

Resumes complete CSVs from the previous interrupted AKShare run.
Writes only data/market_context/ths_source_failover/akshare_ths and
output/ths_source_failover/akshare_only_*.
"""
import csv, json, os, signal, time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import akshare as ak
import baostock as bs

BJ = timezone(timedelta(hours=8))
START = os.getenv("START_DATE", "2026-06-01")
END = os.getenv("END_DATE", "2026-12-02")
MAX_ATTEMPTS = int(os.getenv("MAX_ATTEMPTS", "4"))  # initial call + at most 3 retries
CALL_TIMEOUT = int(os.getenv("CALL_TIMEOUT_SECONDS", "20"))
TOTAL_TIMEOUT = int(os.getenv("TOTAL_TIMEOUT_SECONDS", "1800"))
ROOT = Path(__file__).resolve().parent
BASE = ROOT / "data/market_context/ths_source_failover/akshare_ths"
DAILY = BASE / "daily"
OUT = ROOT / "output/ths_source_failover"
DAILY.mkdir(parents=True, exist_ok=True)
OUT.mkdir(parents=True, exist_ok=True)
FIELDS = ["date", "open", "high", "low", "close", "volume", "amount"]

def stamp():
    return datetime.now(BJ).isoformat()

def rows_of(value):
    if hasattr(value, "to_dict"):
        try:
            return value.to_dict(orient="records")
        except TypeError:
            return value.to_dict()
    return value if isinstance(value, list) else []

def first(row, names):
    for name in names:
        value = row.get(name) if isinstance(row, dict) else None
        if value not in (None, ""):
            return value
    return None

def get_calendar():
    login = bs.login()
    if login.error_code != "0":
        raise RuntimeError("BaoStock login failed: " + login.error_msg)
    try:
        q = bs.query_trade_dates(start_date=START, end_date=END)
        if q.error_code != "0":
            raise RuntimeError("BaoStock calendar failed: " + q.error_msg)
        days = []
        while q.next():
            row = dict(zip(q.fields, q.get_row_data()))
            if row.get("is_trading_day") == "1":
                days.append(row["calendar_date"])
        if q.error_code != "0":
            raise RuntimeError("BaoStock calendar read failed: " + q.error_msg)
        return days
    finally:
        bs.logout()

def get_boards():
    boards = []
    for kind, fn_name in (
        ("industry", "stock_board_industry_name_ths"),
        ("concept", "stock_board_concept_name_ths"),
    ):
        df = getattr(ak, fn_name)()
        for row in rows_of(df):
            name = first(row, ("name", "板块名称", "名称", "行业名称"))
            code = first(row, ("code", "板块代码", "代码", "指数代码"))
            if name:
                boards.append({"kind": kind, "code": str(code or ""), "name": str(name)})
    seen, result = set(), []
    for b in boards:
        key = (b["kind"], b["code"] or b["name"])
        if key not in seen:
            seen.add(key)
            result.append(b)
    return result

def safe_key(board):
    raw = board["code"] or board["name"]
    return board["kind"] + "_" + "".join(c for c in raw if c.isalnum() or c in "-_")[:60]

def normalize(df):
    aliases = {
        "date": ("日期", "交易日期", "时间", "date", "trade_date"),
        "open": ("开盘价", "开盘", "open"),
        "high": ("最高价", "最高", "high"),
        "low": ("最低价", "最低", "low"),
        "close": ("收盘价", "收盘", "close"),
        "volume": ("成交量", "volume"),
        "amount": ("成交额", "amount"),
    }
    output = []
    for raw in rows_of(df):
        row = {k: first(raw, v) for k, v in aliases.items()}
        if row["date"] is None:
            continue
        day = str(row["date"])[:10].replace("/", "-")
        if len(day) == 8 and day.isdigit():
            day = day[:4] + "-" + day[4:6] + "-" + day[6:]
        if not START <= day <= END:
            continue
        try:
            for k in ("open", "high", "low", "close"):
                row[k] = float(str(row[k]).replace(",", ""))
                if row[k] <= 0:
                    raise ValueError("non-positive OHLC")
            for k in ("volume", "amount"):
                row[k] = float(str(row[k]).replace(",", "")) if row[k] not in (None, "") else None
            row["date"] = day
            output.append(row)
        except Exception:
            continue
    by_date = {x["date"]: x for x in output}
    return [by_date[d] for d in sorted(by_date)]

class CallTimeout(Exception):
    pass

def alarm_handler(signum, frame):
    raise CallTimeout("AKShare call exceeded per-request timeout")

def fetch_one(board):
    fn = ak.stock_board_industry_index_ths if board["kind"] == "industry" else ak.stock_board_concept_index_ths
    old = signal.signal(signal.SIGALRM, alarm_handler)
    try:
        signal.alarm(CALL_TIMEOUT)
        try:
            df = fn(symbol=board["name"], start_date=START.replace("-", ""), end_date=END.replace("-", ""))
        finally:
            signal.alarm(0)
    finally:
        signal.signal(signal.SIGALRM, old)
    return normalize(df)

def read_dates(path):
    if not path.exists():
        return set()
    try:
        with path.open(encoding="utf-8-sig", newline="") as f:
            return {r["date"] for r in csv.DictReader(f) if r.get("date")}
    except Exception:
        return set()

def pad_pre_availability(rows, trading_days):
    """Represent dates before a board first has published history as -1 rows."""
    if not rows:
        return rows
    by_date = {r["date"]: r for r in rows}
    available = sorted(by_date)
    first_day = available[0]
    if first_day not in trading_days:
        raise RuntimeError(f"first available date {first_day} is not in trading calendar")
    first_idx = trading_days.index(first_day)
    expected_suffix = set(trading_days[first_idx:])
    if set(by_date) != expected_suffix:
        missing = sorted(expected_suffix - set(by_date))
        raise RuntimeError(f"missing dates after first available date: {len(missing)}")
    padded = []
    for day in trading_days[:first_idx]:
        padded.append({field: (day if field == "date" else -1) for field in FIELDS})
    padded.extend(by_date[d] for d in trading_days[first_idx:])
    return padded

def write_csv(path, rows):
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(path)

def atomic_json(path, data):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)

def main():
    started = time.monotonic()
    trading_days = get_calendar()
    if not trading_days:
        raise RuntimeError("No trading days found")
    boards = get_boards()
    if not boards:
        raise RuntimeError("AKShare returned no THS boards")
    atomic_json(OUT / "akshare_only_board_list.json", {
        "created_at_beijing": stamp(), "period": [START, END],
        "board_count": len(boards), "industry_count": sum(x["kind"] == "industry" for x in boards),
        "concept_count": sum(x["kind"] == "concept" for x in boards), "boards": boards
    })
    expected_set = set(trading_days)
    results, errors = [], []
    success = resumed = 0
    total = len(boards)
    for i, board in enumerate(boards, 1):
        if time.monotonic() - started >= TOTAL_TIMEOUT:
            print("TOTAL_TIMEOUT reached; stop safely and retain completed files.", flush=True)
            break
        path = DAILY / (safe_key(board) + ".csv")
        existing = read_dates(path)
        if existing == expected_set:
            success += 1
            resumed += 1
            board_result = {"kind": board["kind"], "code": board["code"], "name": board["name"],
                            "status": "RESUMED_COMPLETE", "rows": len(existing)}
            results.append(board_result)
        else:
            board_result = {"kind": board["kind"], "code": board["code"], "name": board["name"]}
            last_error = None
            rows = []
            for attempt in range(1, MAX_ATTEMPTS + 1):
                if time.monotonic() - started >= TOTAL_TIMEOUT:
                    break
                try:
                    rows = pad_pre_availability(fetch_one(board), trading_days)
                    got = {x["date"] for x in rows}
                    missing = sorted(expected_set - got)
                    if got != expected_set:
                        raise RuntimeError(f"coverage mismatch after pre-availability padding: got {len(got)}/{len(expected_set)} trading days; missing {len(missing)}")
                    write_csv(path, rows)
                    success += 1
                    board_result.update({"status": "OK", "rows": len(rows), "attempts": attempt})
                    last_error = None
                    break
                except Exception as exc:
                    last_error = repr(exc)[:500]
                    board_result["attempts"] = attempt
            if last_error is not None:
                board_result.update({"status": "FAILED", "error": last_error, "partial_rows": len(rows)})
                errors.append(board_result)
                if rows:
                    atomic_json(OUT / (safe_key(board) + ".partial.json"), {
                        "board": board, "rows": rows, "expected_trading_days": len(expected_set),
                        "error": last_error, "created_at_beijing": stamp()
                    })
            results.append(board_result)
    expected_records = total * len(trading_days)
    received_records = sum(len(read_dates(DAILY / (safe_key(b) + ".csv")) & expected_set) for b in boards)
    report = {
        "created_at_beijing": stamp(), "period": {"start": START, "end": END},
        "trading_days": len(trading_days), "board_count": total,
        "industry_count": sum(x["kind"] == "industry" for x in boards),
        "concept_count": sum(x["kind"] == "concept" for x in boards),
        "expected_records": expected_records, "received_records": received_records,
        "record_coverage_pct": round(received_records * 100 / expected_records, 4) if expected_records else 0,
        "successful_boards": success, "resumed_complete_boards": resumed,
        "failed_boards": len(errors), "unprocessed_boards": total - len(results),
        "elapsed_seconds": round(time.monotonic() - started, 1),
        "capital_flow_status": "NOT_COLLECTED",
        "historical_membership_status": "NOT_COLLECTED_BY_AKSHARE_THS",
        "errors": errors, "results": results
    }
    atomic_json(OUT / "akshare_only_final_report.json", report)
    print("AKSHARE_ONLY_FINAL_REPORT=" + json.dumps(report, ensure_ascii=False), flush=True)
    if success != total:
        raise SystemExit("AKShare-only collection incomplete; partial files and diagnostics retained.")

if __name__ == "__main__":
    main()
