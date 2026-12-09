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

BOARDS = ("main_sh", "main_sz", "star", "chinext")
STOCK_FIELDS = "date,code,open,high,low,close,volume,amount,tradestatus,isST"
CSV_FIELDS = [
    "date", "code", "name", "open", "high", "low", "close",
    "volume", "amount", "tradestatus",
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
    all_missing_dates = set(date for dates in missing_by_board.values() for date in dates)
    report = audit.setdefault("stock_daily", {})
    report["existing_date_files"] = {
        board: len(trade_dates) - len(missing_by_board[board]) for board in BOARDS
    }
    report["missing_dates"] = missing_by_board
    if not all_missing_dates:
        report["status"] = "NO_MISSING_DATES"
        return report

    expected = {board: defaultdict(dict) for board in BOARDS}
    universe_errors = []
    login, connection_slot = login_with_slot(api)
    if login.error_code != "0":
        raise RuntimeError("BaoStock login failed: " + login.error_msg)
    try:
        for date in sorted(all_missing_dates):
            query = api.query_all_stock(day=date)
            if query.error_code != "0":
                universe_errors.append({"date": date, "error": query.error_msg})
                continue
            for item in _rows(query):
                code, name = item.get("code", ""), item.get("code_name", "")
                board = board_for(code)
                if board not in BOARDS or item.get("tradeStatus") != "1":
                    continue
                if "ST" in name.upper() or "退" in name:
                    continue
                expected[board][date][code] = name
        report["universe_errors"] = universe_errors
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
            for attempt in range(3):
                try:
                    query = api.query_history_k_data_plus(
                        code, STOCK_FIELDS, start, end, frequency="d", adjustflag="3"
                    )
                    if query.error_code != "0":
                        raise RuntimeError(query.error_msg)
                    for row in _rows(query):
                        date = row.get("date", "")
                        if date in all_missing_dates:
                            by_code_date[code][date] = row
                    last_error = None
                    break
                except Exception as exc:
                    last_error = repr(exc)
                    if attempt < 2:
                        try:
                            logout_with_slot(api, connection_slot)
                        except Exception:
                            pass
                        connection_slot = None
                        relogin, connection_slot = login_with_slot(api)
                        if relogin.error_code != "0":
                            last_error += "; relogin: " + relogin.error_msg
                        time.sleep(2 * (attempt + 1))
            if last_error:
                fetch_errors.append({"code": code, "error": last_error})
            if index % 250 == 0:
                print(f"BaoStock history progress {index}/{len(codes)}", flush=True)

        date_reports = []
        for board in BOARDS:
            for date in missing_by_board[board]:
                universe = expected[board].get(date, {})
                output, missing, invalid = [], [], []
                for code, name in sorted(universe.items()):
                    row = by_code_date.get(code, {}).get(date)
                    if not row:
                        missing.append(code)
                        continue
                    try:
                        prices = {key: float(row.get(key, "")) for key in ("open", "high", "low", "close")}
                        if any(value <= 0 for value in prices.values()):
                            raise ValueError("non-positive OHLC")
                        volume = float(row.get("volume", ""))
                        amount = float(row.get("amount", ""))
                        status = row.get("tradestatus", "")
                        if volume < 0 or amount < 0 or status not in ("0", "1"):
                            raise ValueError("invalid volume/amount/tradestatus")
                        if status == "0":
                            volume, amount = 0.0, 0.0
                        output.append({
                            "date": date, "code": code, "name": name,
                            "open": row["open"], "high": row["high"], "low": row["low"],
                            "close": row["close"],
                            "volume": str(int(volume)) if volume.is_integer() else str(volume),
                            "amount": str(amount), "tradestatus": status,
                        })
                    except Exception as exc:
                        invalid.append({"code": code, "error": repr(exc)})
                coverage = len(output) / len(universe) if universe else 0.0
                result = {
                    "board": board, "date": date, "expected": len(universe),
                    "received": len(output), "missing_count": len(missing),
                    "invalid_count": len(invalid), "coverage_pct": round(coverage * 100, 4),
                    "missing_sample": missing[:30], "invalid_sample": invalid[:10],
                }
                date_reports.append(result)
                target = board_dirs[board] / (date + ".csv")
                if universe and not missing and not invalid and not target.exists():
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
