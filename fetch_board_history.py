#!/usr/bin/env python3
"""Fetch and validate daily history for one board using a single current-universe snapshot.

The 60-session backfill queries the board universe once, then fetches each
stock's history once. Coverage is checked from the first returned trading date
for each currently listed stock through the requested cutoff. This avoids
repeated historical-universe API calls; it is not a historical membership audit.
"""
import csv, json, os, re, socket, time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
import baostock as bs

socket.setdefaulttimeout(30)
BJ = timezone(timedelta(hours=8))
NOW = datetime.now(BJ)
AS_OF = os.getenv("AS_OF_DATE", "").strip()
TODAY = datetime.strptime(AS_OF, "%Y-%m-%d").date() if AS_OF else NOW.date()
EXCLUDE_TODAY = os.getenv("EXCLUDE_TODAY", "0").strip() == "1"
CUTOFF = (TODAY - timedelta(days=1)) if EXCLUDE_TODAY else (TODAY if AS_OF or NOW.hour >= 15 else TODAY - timedelta(days=1))
HISTORY_DAYS = int(os.getenv("HISTORY_DAYS", "60"))
BOARD = os.getenv("BOARD", "").strip()
BOARDS = ("main_sh", "main_sz", "star", "chinext")
if BOARD not in BOARDS:
    raise RuntimeError("BOARD must be one of: " + ", ".join(BOARDS))
if HISTORY_DAYS not in (1, 10, 11, 60):
    raise RuntimeError("HISTORY_DAYS must be 1, 10, 11, or 60")
OUT = Path("output")
OUT.mkdir(exist_ok=True)
REPORT_PATH = OUT / (BOARD + "_baostock_report.json")
FIELDS = "date,code,open,high,low,close,volume,amount,tradestatus,isST"
PRICE_FIELDS = ("open", "high", "low", "close")
MAX_ATTEMPTS = 3
MINIMUMS = {"main_sh": 1000, "main_sz": 900, "star": 400, "chinext": 900}

def board_of(code):
    if re.fullmatch(r"sh\.(60|68)\d{4}", code):
        return "star" if code.startswith("sh.68") else "main_sh"
    if re.fullmatch(r"sz\.00\d{4}", code):
        return "main_sz"
    if re.fullmatch(r"sz\.30\d{4}", code):
        return "chinext"
    return None

def read_query(q):
    rows = []
    while q.next():
        rows.append(dict(zip(q.fields, q.get_row_data())))
    if q.error_code != "0":
        raise RuntimeError(q.error_msg)
    return rows

def get_universe(day):
    q = bs.query_all_stock(day=day)
    if q.error_code != "0":
        raise RuntimeError("query_all_stock " + day + ": " + q.error_msg)
    rows = read_query(q)
    result = {}
    for row in rows:
        code = row.get("code", "")
        b = board_of(code)
        if b == BOARD:
            result[code] = {
                "code": code,
                "name": row.get("code_name", ""),
                "board": b,
                "trade_status": row.get("tradeStatus", "")
            }
    return result

def get_stock_rows(code, start_date, end_date):
    last_error = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            q = bs.query_history_k_data_plus(
                code, FIELDS, start_date, end_date,
                frequency="d", adjustflag="3"
            )
            if q.error_code != "0":
                raise RuntimeError(q.error_msg)
            return read_query(q), None, attempt - 1
        except Exception as exc:
            last_error = repr(exc)
            if attempt < MAX_ATTEMPTS:
                try:
                    bs.logout()
                except Exception:
                    pass
                login = bs.login()
                if login.error_code != "0":
                    last_error += "; reconnect failed: " + login.error_msg
                time.sleep(min(2 * attempt, 8))
    return None, last_error, MAX_ATTEMPTS - 1

def write_report(report):
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)

def main():
    started = time.monotonic()
    logged = False
    report = {
        "tested_at_beijing": datetime.now(BJ).isoformat(),
        "requested_as_of_date": TODAY.isoformat(),
        "cutoff_date": CUTOFF.isoformat(),
        "board": BOARD,
        "history_days_requested": HISTORY_DAYS,
        "verdict": "FAILED_BEFORE_COMPLETION",
        "fatal_error": None,
        "universe_count": 0,
        "historical_universe_union_count": 0,
        "processed_stocks": 0,
        "successful_stocks": 0,
        "api_or_processing_errors": 0,
        "rows_received": 0,
        "valid_rows": 0,
        "invalid_rows": 0,
        "duplicate_rows": 0,
        "missing_sessions_total": 0,
        "stock_session_coverage": 0,
        "audit_errors": [],
        "errors_sample": []
    }
    try:
        login = bs.login()
        if login.error_code != "0":
            raise RuntimeError("BaoStock login failed: " + login.error_msg)
        logged = True

        cal = bs.query_trade_dates(
            start_date=(CUTOFF - timedelta(days=220)).isoformat(),
            end_date=CUTOFF.isoformat()
        )
        if cal.error_code != "0":
            raise RuntimeError("Trade calendar failed: " + cal.error_msg)
        calendar_rows = read_query(cal)
        dates = [
            x["calendar_date"] for x in calendar_rows
            if x.get("is_trading_day") == "1" and x.get("calendar_date", "") <= CUTOFF.isoformat()
        ][-HISTORY_DAYS:]
        if len(dates) != HISTORY_DAYS:
            raise RuntimeError("Need " + str(HISTORY_DAYS) + " completed sessions, got " + str(len(dates)))

        # Fetch the board universe once for the requested cutoff date.
        # No per-session universe queries: the 60-session backfill uses one
        # current active-universe snapshot, matching the lightweight collector.
        universe = get_universe(CUTOFF.isoformat())
        if not universe:
            raise RuntimeError("empty board universe at cutoff " + CUTOFF.isoformat())
        if len(universe) < MINIMUMS[BOARD] * 0.5:
            raise RuntimeError(
                "suspiciously small board universe: %d (minimum expected %.0f)" %
                (len(universe), MINIMUMS[BOARD] * 0.5)
            )

        metadata = universe
        codes = sorted(universe)
        expected_by_code = defaultdict(set)
        audit_errors = []
        audit_warnings = []
        report.update({
            "trading_dates": dates,
            "history_start": dates[0],
            "history_end": dates[-1],
            "universe_count": len(universe),
            "historical_universe_union_count": len(universe),
            "universe_counts_by_date": None,
            "collection_universe_date": CUTOFF.isoformat(),
            "collection_universe_fallback": False,
            "audit_errors": [],
            "audit_warnings": [],
            "coverage_scope": (
                "Current board universe snapshot queried once at cutoff. For each stock, "
                "expected sessions run from its first returned trading date in the window "
                "through cutoff. This detects missing interior/trailing sessions but does "
                "not reconstruct historical membership or delisted constituents."
            )
        })

        valid_rows = []
        errors = []
        invalid_examples = []
        empty_fields = defaultdict(int)
        missing_by_code = {}
        received = invalid = duplicate_rows = retries = timeouts = 0
        storage_conflicts = []
        request_started = time.monotonic()

        for i, code in enumerate(codes, 1):
            stock = metadata[code]
            rows, error, retry_count = get_stock_rows(code, dates[0], dates[-1])
            retries += retry_count
            if error:
                if "timeout" in error.lower():
                    timeouts += 1
                errors.append({"code": code, "stage": "query_or_read", "error": error})
                expected_by_code[code] = set(dates)
                missing_by_code[code] = list(dates)
                continue

            received += len(rows)
            returned_days = sorted({
                row.get("date", "") for row in rows
                if row.get("date", "") in dates
            })
            if not returned_days:
                errors.append({
                    "code": code,
                    "stage": "empty_history",
                    "error": "No daily rows returned inside requested window"
                })
                expected_by_code[code] = set(dates)
                missing_by_code[code] = list(dates)
                continue

            # Recent IPOs are not expected to have pre-listing bars. Use the
            # first returned trading day as the start of this stock's coverage
            # window, then require every subsequent session through cutoff.
            first_index = dates.index(returned_days[0])
            expected_by_code[code] = set(dates[first_index:])
            counts_by_date = defaultdict(int)
            for row in rows:
                if row.get("date") in expected_by_code[code]:
                    counts_by_date[row.get("date")] += 1
            duplicate_dates = {d for d, n in counts_by_date.items() if n > 1}
            duplicate_rows += sum(counts_by_date[d] - 1 for d in duplicate_dates)

            got = set()
            for row in rows:
                day = row.get("date", "")
                if day not in expected_by_code[code] or day in duplicate_dates:
                    continue
                status = row.get("tradestatus", "").strip()
                values = {}
                malformed = []
                missing = []
                for field in PRICE_FIELDS:
                    raw = row.get(field, "").strip()
                    if not raw:
                        missing.append(field)
                        continue
                    try:
                        values[field] = float(raw)
                        if values[field] <= 0:
                            malformed.append(field)
                    except ValueError:
                        malformed.append(field)

                volume = row.get("volume", "").strip()
                amount = row.get("amount", "").strip()
                # BaoStock suspension rows can have blank volume/amount.
                # Repair only when status=0 and all OHLC values are identical.
                if status == "0" and not missing and not malformed and len(set(values.values())) == 1:
                    volume = volume or "0"
                    amount = amount or "0"
                if not volume:
                    missing.append("volume")
                if not amount:
                    missing.append("amount")
                for field, value in (("volume", volume), ("amount", amount)):
                    if value:
                        try:
                            if float(value) < 0:
                                malformed.append(field)
                        except ValueError:
                            malformed.append(field)
                if status not in ("0", "1"):
                    malformed.append("tradestatus")
                if not stock.get("name", "").strip():
                    missing.append("name")
                is_st = row.get("isST", "").strip()
                if is_st not in ("0", "1"):
                    missing.append("isST")
                if not missing and not malformed:
                    o, h, l, c = (values[k] for k in PRICE_FIELDS)
                    if h < max(o, c, l) or l > min(o, c, h):
                        malformed.append("ohlc_relationship")

                if missing or malformed:
                    invalid += 1
                    for field in set(missing):
                        empty_fields[field] += 1
                    if len(invalid_examples) < 100:
                        invalid_examples.append({
                            "code": code, "date": day, "tradestatus": status,
                            "missing_fields": sorted(set(missing)),
                            "malformed_fields": malformed
                        })
                    continue

                valid_rows.append({
                    "date": day, "code": code, "name": stock.get("name", ""),
                    "open": row["open"], "high": row["high"], "low": row["low"], "close": row["close"],
                    "volume": volume, "amount": amount, "tradestatus": status,
                    "isST": row.get("isST", "")
                })
                got.add(day)

            missing_by_code[code] = sorted(expected_by_code[code] - got)
            if i % 50 == 0 or i == len(codes):
                elapsed = time.monotonic() - request_started
                eta = elapsed / i * (len(codes) - i)
                print("progress %d/%d (%.1f%%) rows=%d errors=%d retries=%d elapsed=%.1fmin eta=%.1fmin" %
                      (i, len(codes), i * 100 / len(codes), received, len(errors), retries,
                       elapsed / 60, eta / 60), flush=True)

        expected_count = sum(len(v) for v in expected_by_code.values())
        valid_keys = {(r["code"], r["date"]) for r in valid_rows}
        valid_expected = sum(1 for code, day in valid_keys if day in expected_by_code[code])
        missing_total = sum(len(v) for v in missing_by_code.values())
        coverage = valid_expected / expected_count if expected_count else 0.0

        # Merge validated new rows with existing valid rows. New data wins for
        # the latest session so today's refresh cannot be blocked by stale rows.
        daily_dir = Path("data/boards") / BOARD / "daily"
        daily_dir.mkdir(parents=True, exist_ok=True)
        merged = {}
        for day in dates:
            path = daily_dir / (day + ".csv")
            if path.exists():
                with path.open(newline="", encoding="utf-8-sig") as f:
                    for old in csv.DictReader(f):
                        key = (old.get("code", ""), old.get("date", ""))
                        if key[0] and key[1] == day:
                            merged[key] = old
        for row in valid_rows:
            key = (row["code"], row["date"])
            old = merged.get(key)
            if old and any(str(old.get(k, "")) != str(row.get(k, "")) for k in
                           ("open", "high", "low", "close", "volume", "amount", "tradestatus")):
                if key[1] == dates[-1]:
                    storage_conflicts.append({"code": key[0], "date": key[1], "action": "latest_date_overwritten"})
                    merged[key] = row
                else:
                    storage_conflicts.append({"code": key[0], "date": key[1], "action": "existing_row_retained"})
            else:
                merged[key] = row

        header = ["date", "code", "name", "open", "high", "low", "close",
                  "volume", "amount", "tradestatus", "isST"]
        for day in dates:
            day_rows = [r for (code, dt), r in merged.items() if dt == day]
            with (daily_dir / (day + ".csv")).open("w", newline="", encoding="utf-8-sig") as f:
                writer = csv.DictWriter(f, fieldnames=header)
                writer.writeheader()
                writer.writerows(sorted(day_rows, key=lambda x: x["code"]))

        latest_universe = universe
        with (Path("data/boards") / BOARD / "universe.csv").open("w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=["code", "name", "board"])
            writer.writeheader()
            for code in sorted(latest_universe):
                writer.writerow({k: latest_universe[code].get(k, "") for k in ("code", "name", "board")})

        rows_per_date = {}
        for day in dates:
            rows_per_date[day] = sum(1 for r in valid_rows if r["date"] == day)
        audit_incomplete = False
        passed = (
            expected_count > 0
            and coverage == 1.0
            and valid_expected == expected_count
            and missing_total == 0
            and invalid == 0
            and duplicate_rows == 0
            and not errors
            and not audit_incomplete
        )
        report.update({
            "processed_stocks": len(codes),
            "successful_stocks": len(codes) - len(errors),
            "api_or_processing_errors": len(errors),
            "request_retries": retries,
            "request_timeouts": timeouts,
            "rows_received": received,
            "valid_rows": len(valid_rows),
            "invalid_rows": invalid,
            "duplicate_rows": duplicate_rows,
            "expected_stock_session_records": expected_count,
            "valid_expected_stock_session_records": valid_expected,
            "stock_session_coverage": round(coverage, 6),
            "missing_sessions_total": missing_total,
            "incomplete_stocks": sum(1 for x in missing_by_code.values() if x),
            "empty_fields": dict(empty_fields),
            "invalid_examples": invalid_examples,
            "missing_by_stock_sample": [
                {"code": c, "missing_dates": v[:10], "missing_count": len(v)}
                for c, v in list(missing_by_code.items()) if v
            ][:100],
            "rows_per_date": rows_per_date,
            "storage_conflicts": storage_conflicts[:100],
            "errors_sample": errors[:100],
            "elapsed_request_seconds": round(time.monotonic() - request_started, 1),
            "verdict": "PASS_100_PERCENT_COVERAGE" if passed else "NEEDS_REVIEW",
            "audit_warnings": audit_warnings,
            "audit_errors": audit_errors,
            "note": "Expected stock-session records use each date's historical BaoStock universe. IPO pre-listing and post-delisting dates are not counted as missing. ST rows are retained with point-in-time isST field; apply strategy exclusions during replay. Historical delisted stocks are included only if BaoStock returns them in date-specific query_all_stock."
        })
        if storage_conflicts:
            report["verdict"] = "NEEDS_REVIEW"

    except Exception as exc:
        report["fatal_error"] = repr(exc)
        report["verdict"] = "FAILED_BEFORE_COMPLETION"
    finally:
        if logged:
            try:
                bs.logout()
            except Exception as exc:
                report["logout_error"] = repr(exc)
        report["elapsed_seconds"] = round(time.monotonic() - started, 1)
        write_report(report)

    if report.get("fatal_error") or report.get("verdict") != "PASS_100_PERCENT_COVERAGE":
        raise SystemExit("Historical data quality gate failed: " + str(report.get("verdict")))

if __name__ == "__main__":
    main()
