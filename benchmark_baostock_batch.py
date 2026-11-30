#!/usr/bin/env python3
"""Benchmark BaoStock daily-bar throughput and data completeness on a balanced A-share sample."""
import json
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import baostock as bs

BJ = timezone(timedelta(hours=8))
TODAY = datetime.now(BJ).date()
OUT = Path("output")
OUT.mkdir(exist_ok=True)
REPORT_PATH = OUT / "baostock_batch_benchmark.json"
FIELDS = "date,code,open,high,low,close,volume,amount"
NUMERIC_FIELDS = ("open", "high", "low", "close", "volume", "amount")


def board(code):
    if re.fullmatch(r"sh\.(60|68)\d{4}", code):
        return "star" if code.startswith("sh.68") else "main_sh"
    if re.fullmatch(r"sz\.00\d{4}", code):
        return "main_sz"
    if re.fullmatch(r"sz\.30\d{4}", code):
        return "chinext"
    return None


def write_report(report):
    REPORT_PATH.write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)


def main():
    started = time.monotonic()
    report = {
        "tested_at_beijing": datetime.now(BJ).isoformat(),
        "verdict": "FAILED_BEFORE_COMPLETION",
        "fatal_error": None,
        "universe_count": 0,
        "board_counts": {},
        "sample_count": 0,
        "sample_success": 0,
        "sample_errors": 0,
        "rows_received": 0,
        "valid_rows": 0,
        "invalid_rows": 0,
        "empty_fields": {},
        "invalid_row_examples": [],
        "errors_sample": [],
        "sample_results": [],
        "elapsed_seconds": None,
        "request_elapsed_seconds": None,
        "estimated_full_universe_minutes": None,
        "note": (
            "Blank or malformed numeric fields are recorded as data-quality "
            "exceptions, never silently converted to zero. This is a sample "
            "benchmark, not a full-universe initialization."
        ),
    }
    logged_in = False

    try:
        login = bs.login()
        if login.error_code != "0":
            raise RuntimeError("BaoStock login failed: " + login.error_msg)
        logged_in = True

        cal = bs.query_trade_dates(
            start_date=(TODAY - timedelta(days=40)).isoformat(),
            end_date=TODAY.isoformat(),
        )
        if cal.error_code != "0":
            raise RuntimeError("Trade calendar failed: " + cal.error_msg)

        days = []
        while cal.next():
            item = dict(zip(cal.fields, cal.get_row_data()))
            if (
                item.get("is_trading_day") == "1"
                and item.get("calendar_date", "") < TODAY.isoformat()
            ):
                days.append(item["calendar_date"])
        if cal.error_code != "0":
            raise RuntimeError("Trade calendar read failed: " + cal.error_msg)
        if not days:
            raise RuntimeError("No completed trading date found")

        # Use the exchange calendar, not calendar-day arithmetic. The window
        # contains exactly the latest 10 completed A-share trading sessions.
        trading_dates = days[-10:]
        if len(trading_dates) != 10:
            raise RuntimeError(
                "Trade calendar returned fewer than 10 completed sessions: "
                + str(len(trading_dates))
            )
        start = trading_dates[0]
        end = trading_dates[-1]
        trading_date_set = set(trading_dates)
        report["as_of_date"] = end
        report["history_start"] = start
        report["trading_dates"] = trading_dates

        rs = bs.query_all_stock(day=end)
        if rs.error_code != "0":
            raise RuntimeError("Stock list failed: " + rs.error_msg)

        universe = []
        while rs.next():
            item = dict(zip(rs.fields, rs.get_row_data()))
            code = item.get("code", "")
            name = item.get("code_name", "")
            board_name = board(code)
            if (
                board_name
                and item.get("tradeStatus") == "1"
                and "ST" not in name.upper()
                and "退" not in name
            ):
                universe.append(
                    {"code": code, "name": name, "board": board_name}
                )
        if rs.error_code != "0":
            raise RuntimeError("Stock list read failed: " + rs.error_msg)

        universe.sort(key=lambda item: item["code"])
        board_counts = {
            key: sum(1 for item in universe if item["board"] == key)
            for key in ("main_sh", "star", "main_sz", "chinext")
        }
        sample = []
        for board_name in ("main_sh", "star", "main_sz", "chinext"):
            sample.extend(
                [x for x in universe if x["board"] == board_name][:50]
            )

        report["universe_count"] = len(universe)
        report["board_counts"] = board_counts
        report["sample_count"] = len(sample)
        if len(sample) < 100:
            raise RuntimeError(
                "Sample universe unexpectedly small: " + str(len(sample))
            )

        request_started = time.monotonic()
        results = []
        errors = []
        rows_total = 0
        valid_rows_total = 0
        invalid_rows_total = 0
        empty_fields = {}
        invalid_examples = []

        for index, stock in enumerate(sample, 1):
            stock_valid_rows = 0
            stock_invalid_rows = 0
            stock_empty_fields = {}
            try:
                query = bs.query_history_k_data_plus(
                    stock["code"],
                    FIELDS,
                    start,
                    end,
                    frequency="d",
                    adjustflag="3",
                )
                if query.error_code != "0":
                    errors.append(
                        {"code": stock["code"], "stage": "query",
                         "error": query.error_msg}
                    )
                    continue

                rows = []
                while query.next():
                    rows.append(dict(zip(query.fields, query.get_row_data())))
                if query.error_code != "0":
                    errors.append(
                        {"code": stock["code"], "stage": "read",
                         "error": query.error_msg}
                    )
                    continue

                # Defensively exclude any row outside the official exchange calendar.
                unexpected_dates = [
                    row.get("date", "") for row in rows
                    if row.get("date", "") not in trading_date_set
                ]
                if unexpected_dates:
                    errors.append({
                        "code": stock["code"],
                        "stage": "calendar_validation",
                        "unexpected_dates": unexpected_dates[:10],
                    })
                rows = [
                    row for row in rows
                    if row.get("date", "") in trading_date_set
                ]

                rows_total += len(rows)
                dates = [row.get("date", "") for row in rows]
                duplicate_dates = len(dates) != len(set(dates))

                for row in rows:
                    missing = [
                        field for field in NUMERIC_FIELDS
                        if row.get(field, "").strip() == ""
                    ]
                    malformed = []
                    for field in NUMERIC_FIELDS:
                        value = row.get(field, "").strip()
                        if value:
                            try:
                                number = float(value)
                                if field in ("open", "high", "low", "close") and number <= 0:
                                    malformed.append(field)
                                elif field in ("volume", "amount") and number < 0:
                                    malformed.append(field)
                            except (TypeError, ValueError):
                                malformed.append(field)

                    if missing or malformed:
                        stock_invalid_rows += 1
                        invalid_rows_total += 1
                        for field in missing:
                            stock_empty_fields[field] = stock_empty_fields.get(field, 0) + 1
                            empty_fields[field] = empty_fields.get(field, 0) + 1
                        if len(invalid_examples) < 100:
                            invalid_examples.append({
                                "code": stock["code"],
                                "name": stock["name"],
                                "date": row.get("date"),
                                "empty_fields": missing,
                                "malformed_fields": sorted(set(malformed)),
                            })
                    else:
                        stock_valid_rows += 1
                        valid_rows_total += 1

                stock_result = {
                    "code": stock["code"],
                    "name": stock["name"],
                    "board": stock["board"],
                    "rows": len(rows),
                    "valid_rows": stock_valid_rows,
                    "invalid_rows": stock_invalid_rows,
                    "empty_fields": stock_empty_fields,
                    "first_date": min(dates) if dates else None,
                    "last_date": max(dates) if dates else None,
                    "duplicate_dates": duplicate_dates,
                    "unexpected_calendar_dates": unexpected_dates,
                }
                results.append(stock_result)

            except Exception as exc:
                errors.append({
                    "code": stock["code"],
                    "stage": "processing",
                    "error": repr(exc),
                })

            if index % 25 == 0:
                print(
                    "progress %d/%d processed=%d api_errors=%d "
                    "valid_rows=%d invalid_rows=%d"
                    % (
                        index, len(sample), len(results), len(errors),
                        valid_rows_total, invalid_rows_total,
                    ),
                    flush=True,
                )

        request_elapsed = time.monotonic() - request_started
        success = len(results)
        success_rate = success / len(sample) if sample else 0.0
        seconds_per_stock = request_elapsed / len(sample) if sample else None
        estimated_seconds = (
            seconds_per_stock * len(universe)
            if seconds_per_stock is not None else None
        )

        no_data_stocks = sum(1 for item in results if item["rows"] == 0)
        duplicate_date_stocks = sum(
            1 for item in results if item["duplicate_dates"]
        )
        all_rows_valid = invalid_rows_total == 0 and no_data_stocks == 0
        passed = (
            success_rate >= 0.98
            and not errors
            and all_rows_valid
            and duplicate_date_stocks == 0
        )

        report.update({
            "sample_success": success,
            "sample_errors": len(errors),
            "success_rate": round(success_rate, 4),
            "rows_received": rows_total,
            "valid_rows": valid_rows_total,
            "invalid_rows": invalid_rows_total,
            "empty_fields": empty_fields,
            "invalid_row_examples": invalid_examples,
            "no_data_stocks": no_data_stocks,
            "duplicate_date_stocks": duplicate_date_stocks,
            "errors_sample": errors[:100],
            "sample_results": results,
            "request_elapsed_seconds": round(request_elapsed, 1),
            "seconds_per_stock": round(seconds_per_stock, 3)
                if seconds_per_stock is not None else None,
            "estimated_full_universe_seconds": round(estimated_seconds, 1)
                if estimated_seconds is not None else None,
            "estimated_full_universe_minutes": round(estimated_seconds / 60, 1)
                if estimated_seconds is not None else None,
            "verdict": "PASS_SAMPLE" if passed else "NEEDS_REVIEW",
        })

    except Exception as exc:
        report["fatal_error"] = repr(exc)
        report["verdict"] = "FAILED_BEFORE_COMPLETION"

    finally:
        if logged_in:
            try:
                bs.logout()
            except Exception as exc:
                report["logout_error"] = repr(exc)

        report["elapsed_seconds"] = round(time.monotonic() - started, 1)
        write_report(report)

    if report["verdict"] != "PASS_SAMPLE":
        raise SystemExit("Batch benchmark did not pass: " + report["verdict"])


if __name__ == "__main__":
    main()
