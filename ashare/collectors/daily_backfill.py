"""Historical stock daily-bar backfill, migrated from the legacy mixed collector.

The collector owns the complete stock-history backfill pipeline. It only creates
missing date files and never overwrites an existing daily file.
"""
from __future__ import annotations

import csv
import re
import time
from collections import defaultdict
from pathlib import Path

from ashare.storage.paths import data_root
from ashare.providers.baostock_concurrency import login_with_slot, logout_with_slot
from ashare.universe.historical_status import (
    NORMAL, SUSPENDED, NOT_LISTED, DELISTED, UNKNOWN,
    classify_historical_status, validate_all_stock_fields,
    validate_daily_fields, validate_stock_basic_fields,
)

BOARDS = ("main_sh", "main_sz", "star", "chinext")
STOCK_FIELDS = "date,code,open,high,low,close,volume,amount,tradestatus"
CSV_FIELDS = [
    "date", "code", "name", "open", "high", "low", "close",
    "volume", "amount",
]


def board_for(code: str):
    if re.fullmatch(r"sh[.](60|68)[0-9]{4}", code):
        return "star" if code.startswith("sh.68") else "main_sh"
    if re.fullmatch(r"sz[.]00[0-9]{4}", code):
        return "main_sz"
    if re.fullmatch(r"sz[.]30[0-9]{4}", code):
        return "chinext"
    return None


def _rows(query) -> list[dict]:
    rows = []
    while query.next():
        rows.append(dict(zip(query.fields, query.get_row_data())))
    if query.error_code != "0":
        raise RuntimeError(query.error_msg)
    return rows


def _write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def backfill_stock_history(trade_dates: list[str], audit: dict, api=None) -> dict:
    """Backfill missing daily files using each date's historical stock universe.

    Trading dates must be supplied by the caller. This function never invents a
    calendar, never rewrites an existing file, and only persists fully covered dates.
    """
    if api is None:
        import baostock as api
    board_dirs = {board: data_root() / "boards" / board / "daily" for board in BOARDS}
    missing_by_board = {
        board: [date for date in trade_dates if not (board_dirs[board] / (date + ".csv")).exists()]
        for board in BOARDS
    }
    all_missing_dates = set(trade_dates)
    report = audit.setdefault("stock_daily", {})
    report["existing_date_files"] = {
        board: len(trade_dates) - len(missing_by_board[board]) for board in BOARDS
    }
    report["missing_dates"] = missing_by_board
    if not all_missing_dates:
        report["status"] = "NO_TRADING_DATES"
        return report

    expected = {board: defaultdict(dict) for board in BOARDS}
    status_counts = {board: {} for board in BOARDS}
    unknown_by_board_date = {board: defaultdict(list) for board in BOARDS}
    universe_errors = []
    login, connection_slot = login_with_slot(api)
    if login.error_code != "0":
        raise RuntimeError("BaoStock login failed: " + login.error_msg)
    try:
        basic_query = api.query_stock_basic()
        if basic_query.error_code != "0":
            raise RuntimeError("BaoStock stock-basic query failed: " + basic_query.error_msg)
        validate_stock_basic_fields(list(basic_query.fields))
        basic_rows = _rows(basic_query)
        basic_by_code = {}
        for item in basic_rows:
            code = (item.get("code") or "").strip()
            if not code or board_for(code) not in BOARDS or item.get("type") != "1":
                continue
            if code in basic_by_code:
                raise RuntimeError("Duplicate BaoStock stock-basic code: " + code)
            basic_by_code[code] = item

        for date in sorted(all_missing_dates):
            query = api.query_all_stock(day=date)
            if query.error_code != "0":
                universe_errors.append({"date": date, "error": query.error_msg})
                for board in BOARDS:
                    status_counts[board][date] = {"UNKNOWN": None}
                continue
            validate_all_stock_fields(list(query.fields))
            daily_rows = _rows(query)
            daily_by_code = {}
            for item in daily_rows:
                code = (item.get("code") or "").strip()
                if code in daily_by_code:
                    raise RuntimeError(f"Duplicate BaoStock query_all_stock code {code} on {date}")
                daily_by_code[code] = item

            for board in BOARDS:
                counts = {NORMAL: 0, SUSPENDED: 0, NOT_LISTED: 0, DELISTED: 0, UNKNOWN: 0}
                for code, basic in basic_by_code.items():
                    if board_for(code) != board:
                        continue
                    state = classify_historical_status(date, basic, daily_by_code.get(code))
                    counts[state] += 1
                    if state == NORMAL:
                        expected[board][date][code] = (basic.get("code_name") or "").strip()
                    elif state == UNKNOWN:
                        unknown_by_board_date[board][date].append(code)
                for code in daily_by_code:
                    if board_for(code) == board and code not in basic_by_code:
                        counts[UNKNOWN] += 1
                        unknown_by_board_date[board][date].append(code)
                status_counts[board][date] = counts
        report["universe_errors"] = universe_errors
        report["historical_status_counts"] = status_counts
        report["unknown_status_samples"] = {
            board: {
                date: codes[:50]
                for date, codes in dates.items()
                if codes
            } for board, dates in unknown_by_board_date.items()
        }
        codes = sorted({code for board in BOARDS for daily in expected[board].values() for code in daily})
        report["unique_stocks_to_fetch"] = len(codes)
        if not codes:
            report["status"] = "NO_HISTORICAL_UNIVERSE"
            return report

        start, end = min(all_missing_dates), max(all_missing_dates)
        by_code_date = defaultdict(dict)
        fetch_errors = []
        for index, code in enumerate(codes, 1):
            last_error = None
            for attempt in range(2):
                try:
                    query = api.query_history_k_data_plus(
                        code, STOCK_FIELDS, start, end, frequency="d", adjustflag="3"
                    )
                    if query.error_code != "0":
                        raise RuntimeError(query.error_msg)
                    validate_daily_fields(list(query.fields))
                    for row in _rows(query):
                        date = row.get("date", "")
                        if date in all_missing_dates:
                            by_code_date[code][date] = row
                    last_error = None
                    break
                except Exception as exc:
                    last_error = repr(exc)
                    if attempt < 1:
                        try:
                            logout_with_slot(api, connection_slot)
                        except Exception:
                            pass
                        connection_slot = None
                        relogin, connection_slot = login_with_slot(api)
                        if relogin.error_code != "0":
                            last_error += "; relogin: " + relogin.error_msg
                        time.sleep(2)
            if last_error:
                fetch_errors.append({"code": code, "error": last_error})
            if index % 250 == 0:
                print(f"BaoStock history progress {index}/{len(codes)}", flush=True)

        date_reports = []
        for board in BOARDS:
            for date in trade_dates:
                universe = expected[board].get(date, {})
                output, missing, invalid = [], [], []
                for code, name in sorted(universe.items()):
                    row = by_code_date.get(code, {}).get(date)
                    if not row:
                        missing.append(code)
                        continue
                    try:
                        if (row.get("tradestatus") or "").strip() != "1":
                            raise ValueError("daily tradestatus conflicts with historical universe NORMAL")
                        prices = {key: float(row.get(key, "")) for key in ("open", "high", "low", "close")}
                        if any(value <= 0 for value in prices.values()):
                            raise ValueError("non-positive OHLC")
                        volume = float(row.get("volume", ""))
                        amount = float(row.get("amount", ""))
                        if volume < 0 or amount < 0:
                            raise ValueError("invalid volume/amount")
                        output.append({
                            "date": date, "code": code, "name": name,
                            "open": row["open"], "high": row["high"], "low": row["low"],
                            "close": row["close"],
                            "volume": str(int(volume)) if volume.is_integer() else str(volume),
                            "amount": str(amount),
                        })
                    except Exception as exc:
                        invalid.append({"code": code, "error": repr(exc)})
                coverage = len(output) / len(universe) if universe else 1.0
                result = {
                    "board": board, "date": date, "expected": len(universe),
                    "received": len(output), "missing_count": len(missing),
                    "invalid_count": len(invalid),
                    "unknown_status_count": len(unknown_by_board_date[board].get(date, [])),
                    "status_counts": status_counts[board].get(date, {}),
                    "coverage_pct": round(coverage * 100, 4),
                    "missing_sample": missing[:30], "invalid_sample": invalid[:10],
                }
                date_reports.append(result)
                target = board_dirs[board] / (date + ".csv")
                if (not missing and not invalid
                        and not unknown_by_board_date[board].get(date)
                        and not any(x.get("date") == date for x in universe_errors)
                        and not target.exists()):
                    _write_csv(target, output)
                    result["persisted"] = True
                else:
                    result["persisted"] = False
        report["date_results"] = date_reports
        report["fetch_error_count"] = len(fetch_errors)
        report["fetch_error_sample"] = fetch_errors[:50]
        report["complete_dates"] = sum(1 for item in date_reports if item["persisted"])
        report["incomplete_dates"] = sum(1 for item in date_reports if not item["persisted"])
        report["status"] = (
            "PASS" if not universe_errors and not fetch_errors and not report["incomplete_dates"]
            and not any(codes for dates in unknown_by_board_date.values() for codes in dates.values())
            else "PARTIAL"
        )
        return report
    finally:
        try:
            if connection_slot is not None:
                logout_with_slot(api, connection_slot)
            else:
                api.logout()
        except Exception:
            pass
