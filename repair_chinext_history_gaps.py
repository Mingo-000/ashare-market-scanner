#!/usr/bin/env python3
"""Repair missing ChiNext daily bars without fabricating non-trading records."""
import csv, json, os, re, time, socket
from datetime import datetime, timedelta, timezone
from pathlib import Path
import baostock as bs
from storage_paths import data_root, universe_path, results_root

socket.setdefaulttimeout(30)
ROOT = Path(__file__).resolve().parent
BOARD = "chinext"
DATA = data_root() / "boards" / BOARD
DAILY = DATA / "daily"
OUT = results_root("chinext-gap-repair")
REPORT_PATH = OUT / "chinext_gap_repair_report.json"
FIELDS = "date,code,open,high,low,close,volume,amount,tradestatus,isST"
PRICE_FIELDS = ("open", "high", "low", "close")
MAX_ATTEMPTS = 3
BJ = timezone(timedelta(hours=8))

def read_rows(path):
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

def valid_row(row):
    try:
        prices = [float(row[k]) for k in PRICE_FIELDS]
        volume = float(row["volume"])
        amount = float(row["amount"])
        status = str(row.get("tradestatus", "")).strip()
        return (all(x > 0 for x in prices) and
                prices[1] >= max(prices[0], prices[3]) and
                prices[2] <= min(prices[0], prices[3]) and
                volume >= 0 and amount >= 0 and status in ("0", "1"))
    except (KeyError, TypeError, ValueError):
        return False

def query_rows(code, start_date, end_date):
    last_error = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            rs = bs.query_history_k_data_plus(
                code, FIELDS, start_date, end_date,
                frequency="d", adjustflag="3"
            )
            if rs.error_code != "0":
                raise RuntimeError(rs.error_msg)
            rows = []
            while rs.next():
                rows.append(dict(zip(rs.fields, rs.get_row_data())))
            if rs.error_code != "0":
                raise RuntimeError(rs.error_msg)
            return rows, None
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
                time.sleep(attempt * 2)
    return [], last_error

def stock_basic(code):
    rs = bs.query_stock_basic(code=code)
    if rs.error_code != "0":
        raise RuntimeError("query_stock_basic " + code + ": " + rs.error_msg)
    rows = []
    while rs.next():
        rows.append(dict(zip(rs.fields, rs.get_row_data())))
    if rs.error_code != "0":
        raise RuntimeError("read stock_basic " + code + ": " + rs.error_msg)
    return rows[0] if rows else {}

def all_stock_on(date_text):
    rs = bs.query_all_stock(day=date_text)
    if rs.error_code != "0":
        raise RuntimeError("query_all_stock " + date_text + ": " + rs.error_msg)
    found = {}
    while rs.next():
        row = dict(zip(rs.fields, rs.get_row_data()))
        found[row.get("code", "")] = row
    if rs.error_code != "0":
        raise RuntimeError("read all_stock " + date_text + ": " + rs.error_msg)
    return found

def main():
    started = time.monotonic()
    login = bs.login()
    if login.error_code != "0":
        raise RuntimeError("BaoStock login failed: " + login.error_msg)
    try:
        universe_rows = read_rows(universe_path(BOARD))
        universe = {x["code"]: x.get("name", "") for x in universe_rows if x.get("code")}
        date_files = sorted(DAILY.glob("*.csv"))
        dates = [p.stem for p in date_files if re.fullmatch(r"\d{4}-\d{2}-\d{2}", p.stem)]
        if len(dates) < 55:
            raise RuntimeError("Expected at least 55 daily files; found " + str(len(dates)))
        dates = dates[-60:]
        existing = {}
        for date_text in dates:
            for row in read_rows(DAILY / (date_text + ".csv")):
                code = row.get("code", "")
                if code and row.get("date") == date_text and valid_row(row):
                    existing[(code, date_text)] = row

        gaps_by_code = {}
        for code in universe:
            missing = [d for d in dates if (code, d) not in existing]
            if missing:
                gaps_by_code[code] = missing

        report = {
            "board": BOARD, "repair_started_beijing": datetime.now(BJ).isoformat(),
            "date_range": {"start": dates[0], "end": dates[-1], "sessions": len(dates)},
            "universe_count": len(universe), "stocks_with_gaps_before": len(gaps_by_code),
            "missing_pairs_before": sum(len(v) for v in gaps_by_code.values()),
            "requeried_stocks": 0, "recovered_rows": 0, "invalid_source_rows": 0,
            "query_errors": [], "classification_counts": {},
            "eligible_missing_after_repair": 0, "unresolved_examples": [],
            "coverage_after_repair_pct": None, "quality_status": "RUNNING"
        }

        new_rows = {}
        for index, code in enumerate(sorted(gaps_by_code), 1):
            rows, error = query_rows(code, dates[0], dates[-1])
            report["requeried_stocks"] += 1
            if error:
                report["query_errors"].append({"code": code, "error": error})
                continue
            for row in rows:
                date_text = row.get("date", "")
                if date_text not in dates or (code, date_text) in existing:
                    continue
                if not valid_row(row):
                    # BaoStock documents suspended rows with identical OHLC and zero volume/amount.
                    try:
                        status = str(row.get("tradestatus", "")).strip()
                        vals = [float(row[k]) for k in PRICE_FIELDS]
                        if status == "0" and len(set(vals)) == 1:
                            row["volume"] = row.get("volume") or "0"
                            row["amount"] = row.get("amount") or "0"
                    except Exception:
                        pass
                if valid_row(row):
                    row["name"] = universe.get(code, "")
                    new_rows[(code, date_text)] = row
                else:
                    report["invalid_source_rows"] += 1
            if index % 10 == 0 or index == len(gaps_by_code):
                print("requeried %d/%d stocks; recovered=%d" %
                      (index, len(gaps_by_code), len(new_rows)), flush=True)

        # Persist only genuinely returned, validated rows. Existing valid bars are never overwritten.
        recovered_by_date = {d: [] for d in dates}
        for (code, date_text), row in new_rows.items():
            recovered_by_date[date_text].append(row)
        header = ["date", "code", "name", "open", "high", "low", "close",
                  "volume", "amount", "tradestatus"]
        for date_text in dates:
            path = DAILY / (date_text + ".csv")
            merged = {}
            for row in read_rows(path):
                key = (row.get("code", ""), row.get("date", ""))
                if key[0] and key[1] == date_text:
                    merged[key] = row
            for row in recovered_by_date[date_text]:
                key = (row["code"], date_text)
                if key not in merged:
                    merged[key] = row
            with path.open("w", encoding="utf-8-sig", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=header)
                writer.writeheader()
                writer.writerows(sorted(merged.values(), key=lambda x: x.get("code", "")))

        report["recovered_rows"] = len(new_rows)

        # Use the historical daily stock list to distinguish active trading days from
        # pre-IPO dates and explicitly suspended sessions; never infer a price for them.
        all_stock_cache = {}
        basics = {}
        for code in gaps_by_code:
            try:
                basics[code] = stock_basic(code)
            except Exception as exc:
                report["query_errors"].append({"code": code, "stage": "stock_basic", "error": repr(exc)})

        for date_text in dates:
            try:
                all_stock_cache[date_text] = all_stock_on(date_text)
            except Exception as exc:
                report["query_errors"].append({"date": date_text, "stage": "all_stock", "error": repr(exc)})

        classifications = {}
        eligible_expected = 0
        eligible_present = 0
        unresolved = []
        for code, missing_dates in gaps_by_code.items():
            basic = basics.get(code, {})
            ipo = basic.get("ipoDate", "")
            out_date = basic.get("outDate", "")
            for date_text in missing_dates:
                if (code, date_text) in new_rows or (code, date_text) in existing:
                    continue
                if ipo and date_text < ipo:
                    category = "NOT_LISTED_YET"
                elif out_date and out_date != "0000-00-00" and date_text > out_date:
                    category = "AFTER_DELIST_DATE"
                else:
                    day_list = all_stock_cache.get(date_text)
                    if day_list is None:
                        category = "UNVERIFIED_CALENDAR"
                    else:
                        item = day_list.get(code)
                        if item is None:
                            category = "NOT_IN_DAILY_UNIVERSE"
                        elif str(item.get("tradeStatus", "")) == "0":
                            category = "SUSPENDED"
                        elif str(item.get("tradeStatus", "")) == "1":
                            category = "ELIGIBLE_BUT_NO_VALID_BAR"
                            eligible_expected += 1
                            unresolved.append({"code": code, "name": universe.get(code, ""), "date": date_text,
                                               "reason": category})
                        else:
                            category = "UNKNOWN_TRADE_STATUS"
                            unresolved.append({"code": code, "date": date_text, "reason": category})
                classifications[category] = classifications.get(category, 0) + 1

        # Count present valid records only for the current stock universe on the 60-session dates.
        # Market-wide sessions before IPO and explicitly suspended dates are not missing bars.
        for code in universe:
            for date_text in dates:
                if (code, date_text) in existing or (code, date_text) in new_rows:
                    eligible_present += 1
        total_expected = eligible_present + eligible_expected
        report["classification_counts"] = classifications
        report["eligible_missing_after_repair"] = eligible_expected
        report["unresolved_examples"] = unresolved[:100]
        report["coverage_after_repair_pct"] = round(eligible_present / total_expected * 100, 4) if total_expected else 100.0
        if report["query_errors"] or eligible_expected:
            report["quality_status"] = "NEEDS_REVIEW"
        else:
            report["quality_status"] = "COMPLETE_NO_UNRESOLVED_ELIGIBLE_GAPS"
        report["repair_finished_beijing"] = datetime.now(BJ).isoformat()
        report["elapsed_seconds"] = round(time.monotonic() - started, 1)
        report["note"] = (
            "Only validated BaoStock rows were added. Existing valid rows were preserved. "
            "Pre-IPO, explicitly suspended, post-delisting, and not-in-daily-universe dates "
            "were classified separately and were not filled with synthetic prices. "
            "Current universe is used; this is not a historical membership reconstruction."
        )
        REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
    finally:
        try:
            bs.logout()
        except Exception:
            pass

if __name__ == "__main__":
    main()
