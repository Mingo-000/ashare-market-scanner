#!/usr/bin/env python3
"""Sequential THS sector-history source failover.

Provider 1: zzshare THS endpoints. Provider 2: AKShare THS endpoints.
Only writes to data/market_context/ths_source_failover; never touches stock bars
or the existing Eastmoney sector store.
"""
import csv
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

BJ = timezone(timedelta(hours=8))
ROOT = Path(__file__).resolve().parent
START = os.getenv("START_DATE", "2026-06-01")
END = os.getenv("END_DATE", "2026-12-02")
LIMIT_SECONDS = int(os.getenv("PROVIDER_TIMEOUT_SECONDS", "1800"))
BASE = ROOT / "data" / "market_context" / "ths_source_failover"
OUT = ROOT / "output" / "ths_source_failover"
BASE.mkdir(parents=True, exist_ok=True)
OUT.mkdir(parents=True, exist_ok=True)
TRADING_DAYS = []

def stamp():
    return datetime.now(BJ).isoformat()

def jsonable(value):
    if hasattr(value, "to_dict"):
        try:
            return value.to_dict(orient="records")
        except TypeError:
            return value.to_dict()
    if hasattr(value, "item"):
        try:
            return value.item()
        except Exception:
            pass
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(v) for v in value]
    return str(value)

def rows_of(value):
    value = jsonable(value)
    if value is None:
        return []
    if isinstance(value, dict):
        for key in ("items", "data", "rows", "list", "result"):
            if isinstance(value.get(key), list):
                return value[key]
        return [value]
    return value if isinstance(value, list) else []

def first(row, keys):
    for key in keys:
        if isinstance(row, dict) and row.get(key) not in (None, ""):
            return row[key]
    return None

def get_boards(api, provider):
    if provider == "zzshare":
        all_boards = []
        for kind, level in (("industry", 2), ("concept", None)):
            kwargs = {"kind": kind, "date": END}
            if level is not None:
                kwargs["level"] = level
            result = api.ths_boards(**kwargs)
            for item in rows_of(result):
                code = first(item, ("plate_code", "code", "ts_code", "b_code", "指数代码", "板块代码"))
                name = first(item, ("plate_name", "name", "板块名称", "名称", "industry_name"))
                if code and name:
                    all_boards.append({"kind": kind, "code": str(code), "name": str(name)})
        return dedupe_boards(all_boards)
    import akshare as ak
    all_boards = []
    sources = (
        ("industry", "stock_board_industry_name_ths"),
        ("concept", "stock_board_concept_name_ths"),
    )
    for kind, fn_name in sources:
        fn = getattr(ak, fn_name, None)
        if fn is None:
            raise RuntimeError("AKShare missing interface: " + fn_name)
        for item in rows_of(fn()):
            code = first(item, ("板块代码", "代码", "code", "指数代码"))
            name = first(item, ("板块名称", "名称", "name", "行业名称"))
            if name:
                all_boards.append({"kind": kind, "code": str(code or ""), "name": str(name)})
    return dedupe_boards(all_boards)

def dedupe_boards(items):
    seen, out = set(), []
    for x in items:
        key = (x["kind"], x["code"] or x["name"])
        if key not in seen:
            seen.add(key)
            out.append(x)
    return out

def get_calendar():
    import baostock as bs
    login = bs.login()
    if login.error_code != "0":
        raise RuntimeError("BaoStock login failed: " + login.error_msg)
    try:
        q = bs.query_trade_dates(start_date=START, end_date=END)
        if q.error_code != "0":
            raise RuntimeError("BaoStock trade calendar: " + q.error_msg)
        days = []
        while q.next():
            row = dict(zip(q.fields, q.get_row_data()))
            if row.get("is_trading_day") == "1":
                days.append(row["calendar_date"])
        if q.error_code != "0":
            raise RuntimeError("BaoStock trade calendar read: " + q.error_msg)
        return days
    finally:
        bs.logout()

def normalize_kline(value):
    result = []
    aliases = {
        "date": ("trade_date", "date", "日期", "交易日期", "时间"),
        "open": ("open", "开盘", "开盘价"),
        "high": ("high", "最高", "最高价"),
        "low": ("low", "最低", "最低价"),
        "close": ("close", "收盘", "收盘价"),
        "volume": ("volume", "成交量"),
        "amount": ("amount", "成交额"),
    }
    for raw in rows_of(value):
        if not isinstance(raw, dict):
            continue
        row = {}
        for field, keys in aliases.items():
            row[field] = first(raw, keys)
        if row["date"] is None:
            continue
        day = str(row["date"])[:10].replace("/", "-")
        if len(day) == 8 and day.isdigit():
            day = day[:4] + "-" + day[4:6] + "-" + day[6:]
        if day < START or day > END:
            continue
        try:
            for field in ("open", "high", "low", "close"):
                row[field] = float(str(row[field]).replace(",", ""))
            if min(row[x] for x in ("open", "high", "low", "close")) <= 0:
                continue
            for field in ("volume", "amount"):
                try:
                    row[field] = float(str(row[field]).replace(",", "")) if row[field] not in (None, "") else None
                except Exception:
                    row[field] = None
            row["date"] = day
            result.append(row)
        except Exception:
            continue
    by_date = {x["date"]: x for x in result}
    return [by_date[d] for d in sorted(by_date)]

def fetch_zzshare_kline(api, board):
    date1, date2 = START.replace("-", ""), END.replace("-", "")
    errors = []
    try:
        value = api.plate_kline(b_code=board["code"], date1=date1, date2=date2)
        rows = normalize_kline(value)
        if rows:
            return rows, "plate_kline"
        errors.append("plate_kline returned no valid rows")
    except Exception as exc:
        errors.append("plate_kline: " + repr(exc)[:300])
    plate_type = 24 if board["kind"] == "industry" else 25
    try:
        value = api.plates_trend(
            plate_type=plate_type, plate_code=board["code"],
            day_start=START, day_end=END
        )
        rows = normalize_kline(value)
        if rows:
            return rows, "plates_trend"
        errors.append("plates_trend returned no valid rows")
    except Exception as exc:
        errors.append("plates_trend: " + repr(exc)[:300])
    raise RuntimeError("; ".join(errors))

def fetch_akshare_kline(ak, board):
    fn_name = ("stock_board_industry_index_ths" if board["kind"] == "industry"
               else "stock_board_concept_index_ths")
    fn = getattr(ak, fn_name)
    value = fn(symbol=board["name"], start_date=START.replace("-", ""),
               end_date=END.replace("-", ""))
    rows = normalize_kline(value)
    if not rows:
        raise RuntimeError(fn_name + " returned no valid rows")
    return rows, fn_name

def atomic_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(jsonable(payload), ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)

def atomic_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["date","open","high","low","close","volume","amount"])
        w.writeheader()
        w.writerows(rows)
    tmp.replace(path)

def provider_worker(provider):
    started = time.monotonic()
    api = None
    if provider == "zzshare":
        import zzshare
        api = zzshare.pro_api()
    else:
        import akshare as ak
    boards = get_boards(api if provider == "zzshare" else ak, provider)
    atomic_json(OUT / (provider + "_board_list.json"), {
        "provider": provider, "created_at": stamp(), "board_count": len(boards),
        "boards": boards
    })
    if not boards:
        raise RuntimeError(provider + " returned no boards")
    errors, completed = [], 0
    provider_dir = BASE / provider
    for i, board in enumerate(boards, 1):
        safe_code = "".join(c for c in (board["code"] or board["name"]) if c.isalnum() or c in "-_")[:60]
        key = board["kind"] + "_" + safe_code
        try:
            if provider == "zzshare":
                rows, method = fetch_zzshare_kline(api, board)
            else:
                rows, method = fetch_akshare_kline(ak, board)
            atomic_csv(provider_dir / "daily" / (key + ".csv"), rows)
            completed += 1
            board["kline_rows"] = len(rows)
            board["kline_method"] = method
            board["kline_status"] = "OK"
        except Exception as exc:
            board["kline_status"] = "FAILED"
            board["kline_error"] = repr(exc)[:500]
            errors.append({"kind": board["kind"], "code": board["code"],
                           "name": board["name"], "error": repr(exc)[:500]})
        # Historical constituent membership is a zzshare-only capability.
        if provider == "zzshare":
            try:
                members = api.ths_board_members(
                    kind=board["kind"], code=board["code"], date=END, history=True
                )
                atomic_json(provider_dir / "membership" / (key + ".json"), {
                    "kind": board["kind"], "code": board["code"], "name": board["name"],
                    "date": END, "data": jsonable(members)
                })
                board["membership_status"] = "OK"
            except Exception as exc:
                board["membership_status"] = "FAILED"
                board["membership_error"] = repr(exc)[:500]
        if i % max(1, len(boards) // 10) == 0 or i == len(boards):
            pct = int(i * 100 / len(boards))
            print(json.dumps({
                "event": "progress", "provider": provider, "completed_boards": i,
                "total_boards": len(boards), "progress_pct": pct,
                "kline_success": completed, "kline_failed": len(errors),
                "elapsed_seconds": round(time.monotonic() - started, 1),
                "timestamp_beijing": stamp()
            }, ensure_ascii=False), flush=True)
        if i % 10 == 0:
            atomic_json(OUT / (provider + "_progress.json"), {
                "provider": provider, "updated_at": stamp(), "completed_boards": i,
                "total_boards": len(boards), "boards": boards, "errors": errors
            })
    atomic_json(OUT / (provider + "_progress.json"), {
        "provider": provider, "updated_at": stamp(), "completed_boards": len(boards),
        "total_boards": len(boards), "boards": boards, "errors": errors,
        "elapsed_seconds": round(time.monotonic() - started, 1)
    })
    print(json.dumps({"event":"provider_worker_finished","provider":provider,
                      "boards":len(boards),"kline_success":completed,
                      "kline_failed":len(errors)}, ensure_ascii=False), flush=True)

def measure_coverage(provider):
    list_path = OUT / (provider + "_board_list.json")
    if not list_path.exists():
        return {"provider": provider, "board_count": 0, "expected_records": 0,
                "received_records": 0, "coverage_pct": 0.0, "board_coverage_pct": 0.0}
    boards = json.loads(list_path.read_text(encoding="utf-8")).get("boards", [])
    progress_path = OUT / (provider + "_progress.json")
    details = {}
    if progress_path.exists():
        details = json.loads(progress_path.read_text(encoding="utf-8"))
    # Conservative denominator: each discovered board is expected on every session.
    expected = len(boards) * len(TRADING_DAYS)
    received = 0
    complete_boards = 0
    for board in boards:
        safe_code = "".join(c for c in (board.get("code") or board["name"]) if c.isalnum() or c in "-_")[:60]
        key = board["kind"] + "_" + safe_code
        p = BASE / provider / "daily" / (key + ".csv")
        dates = set()
        if p.exists():
            try:
                with p.open(encoding="utf-8-sig", newline="") as f:
                    dates = {r["date"] for r in csv.DictReader(f) if r.get("date") in TRADING_DAYS}
            except Exception:
                dates = set()
        received += len(dates)
        if len(dates) == len(TRADING_DAYS):
            complete_boards += 1
    return {
        "provider": provider, "board_count": len(boards), "trading_days": len(TRADING_DAYS),
        "expected_records": expected, "received_records": received,
        "coverage_pct": round(100 * received / expected, 4) if expected else 0.0,
        "boards_with_full_period": complete_boards,
        "board_coverage_pct": round(100 * complete_boards / len(boards), 4) if boards else 0.0,
        "worker_completed_boards": details.get("completed_boards", 0),
        "worker_errors": len(details.get("errors", [])),
        "membership_success": sum(1 for x in details.get("boards", []) if x.get("membership_status") == "OK"),
        "membership_failed": sum(1 for x in details.get("boards", []) if x.get("membership_status") == "FAILED"),
    }

def run_provider(provider):
    log_path = OUT / (provider + "_worker.log")
    started = time.monotonic()
    with log_path.open("w", encoding="utf-8") as log:
        proc = subprocess.Popen(
            [sys.executable, str(Path(__file__).resolve()), "--worker", provider],
            cwd=str(ROOT), stdout=log, stderr=subprocess.STDOUT,
            start_new_session=True
        )
        timed_out = False
        try:
            proc.wait(timeout=LIMIT_SECONDS)
        except subprocess.TimeoutExpired:
            timed_out = True
            proc.kill()
            proc.wait()
    return {"provider": provider, "return_code": proc.returncode,
            "timed_out": timed_out, "elapsed_seconds": round(time.monotonic() - started, 1),
            "log": str(log_path.relative_to(ROOT))}

def main():
    global TRADING_DAYS
    TRADING_DAYS = get_calendar()
    if not TRADING_DAYS:
        raise RuntimeError("No BaoStock trading sessions in requested date range")
    run_history = []
    first = run_provider("zzshare")
    first["coverage"] = measure_coverage("zzshare")
    run_history.append(first)
    print("ZZSHARE_RESULT=" + json.dumps(first, ensure_ascii=False), flush=True)
    if first["coverage"]["coverage_pct"] >= 90.0:
        selected = "zzshare"
        fallback_reason = "Provider 1 reached >=90% daily K-line record coverage; provider 2 skipped."
    else:
        fallback_reason = "Provider 1 coverage below 90% or unavailable; automatically starting provider 2."
        print(fallback_reason, flush=True)
        second = run_provider("akshare_ths")
        second["coverage"] = measure_coverage("akshare_ths")
        run_history.append(second)
        print("AKSHARE_RESULT=" + json.dumps(second, ensure_ascii=False), flush=True)
        selected = ("akshare_ths" if second["coverage"]["coverage_pct"] > first["coverage"]["coverage_pct"]
                    else "zzshare")
    report = {
        "created_at_beijing": stamp(), "period": {"start": START, "end": END},
        "trading_sessions": len(TRADING_DAYS), "first_session": TRADING_DAYS[0],
        "last_session": TRADING_DAYS[-1], "provider_timeout_seconds": LIMIT_SECONDS,
        "success_threshold_pct": 90.0, "run_history": run_history,
        "selected_provider_by_kline_coverage": selected,
        "fallback_reason": fallback_reason,
        "membership_note": "Historical membership is attempted only via zzshare and reported separately; it is not included in the 90% K-line gate.",
        "capital_flow_status": "NOT_COLLECTED: neither provider adapter in this workflow has a validated half-year daily sector capital-flow endpoint.",
        "data_source_note": "AKShare THS endpoints and zzshare THS endpoints are separate access paths but may share Tonghuashun as the upstream source; source independence is not guaranteed."
    }
    atomic_json(OUT / "final_report.json", report)
    print("FINAL_REPORT=" + json.dumps(report, ensure_ascii=False), flush=True)
    if max(x["coverage"]["coverage_pct"] for x in run_history) < 90.0:
        raise SystemExit("Both providers finished/timed out below 90%; diagnostics saved, data remains partial.")

if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--worker":
        provider_worker(sys.argv[2])
    else:
        main()

# Workflow registration trigger: isolated THS source failover branch.
