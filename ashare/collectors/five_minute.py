"""STAR full-session BaoStock five-minute bar collector.

The legacy script also performed Tencent timestamp comparison. That diagnostic
is intentionally separate; this module owns BaoStock collection and persistence.
"""
from __future__ import annotations

import csv
import json
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ashare.providers.baostock import get_trade_dates
from ashare.storage.paths import data_root, diagnostics_root

BJ = timezone(timedelta(hours=8))
FIELDS = "date,time,code,open,high,low,close,volume,amount,adjustflag"
CSV_FIELDS = FIELDS.split(",") + ["name"]
MAX_RETRIES = 3


def load_star_universe(path: Path | None = None, minimum_count: int = 400) -> list[dict]:
    path = Path(path) if path is not None else data_root() / "boards" / "star" / "universe.csv"
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    result, seen = [], set()
    for row in rows:
        code = (row.get("code") or "").strip()
        name = (row.get("name") or "").strip()
        if re.fullmatch(r"sh\.(688|689)\d{3}", code) and code not in seen:
            result.append({"code": code, "name": name})
            seen.add(code)
    if len(result) < minimum_count:
        raise RuntimeError(f"STAR universe unexpectedly small: {len(result)}")
    return sorted(result, key=lambda item: item["code"])


def get_target_trade_date(today=None, api=None) -> str:
    today = today or datetime.now(BJ).date()
    start = (today - timedelta(days=30)).isoformat()
    end = today.isoformat()
    dates = get_trade_dates(start, end, api=api)
    completed = [date for date in dates if date and date < end]
    if not completed:
        raise RuntimeError("No completed trading date found in BaoStock calendar")
    return max(completed)


def fetch_baostock_one(api, code: str, trade_date: str):
    last_error = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            query = api.query_history_k_data_plus(
                code, FIELDS, start_date=trade_date, end_date=trade_date,
                frequency="5", adjustflag="3",
            )
            if query.error_code != "0":
                raise RuntimeError("query " + query.error_code + ": " + query.error_msg)
            rows = []
            while query.next():
                row = dict(zip(query.fields, query.get_row_data()))
                if row.get("date") == trade_date:
                    rows.append(row)
            if query.error_code != "0":
                raise RuntimeError("read " + query.error_code + ": " + query.error_msg)
            return rows, None, attempt - 1
        except Exception as exc:
            last_error = repr(exc)
            try:
                api.logout()
            except Exception:
                pass
            if attempt < MAX_RETRIES:
                login = api.login()
                if login.error_code != "0":
                    last_error += "; relogin failed: " + login.error_msg
                time.sleep(attempt)
    return [], last_error, MAX_RETRIES - 1


def _write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def inspect_existing_csv(path: Path, stocks: list[dict]) -> dict:
    counts = {}
    total = 0
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            code = (row.get("code") or "").strip()
            if code:
                counts[code] = counts.get(code, 0) + 1
                total += 1
    expected = {stock["code"] for stock in stocks}
    missing = sorted(code for code in expected if counts.get(code, 0) == 0)
    with_48 = sum(1 for code in expected if counts.get(code, 0) >= 48)
    return {
        "baostock_rows_total": total,
        "baostock_stocks_with_any_rows": sum(1 for code in expected if counts.get(code, 0) > 0),
        "baostock_stocks_with_48_or_more_bars": with_48,
        "baostock_stocks_missing_rows": len(missing),
        "baostock_missing_stock_sample": missing[:50],
        "complete": bool(expected) and not missing and with_48 == len(expected),
    }


def collect_star_five_minute(
    trade_date: str | None = None,
    stocks: list[dict] | None = None,
    api=None,
    data_dir: Path | None = None,
    report_dir: Path | None = None,
    now: datetime | None = None,
    minimum_universe_count: int = 400,
) -> dict:
    """Collect BaoStock 5m bars for the existing STAR universe; never replace prior data."""
    if api is None:
        import baostock as api
    now = now or datetime.now(BJ)
    trade_date = trade_date or get_target_trade_date(today=now.date(), api=api)
    stocks = stocks if stocks is not None else load_star_universe()
    if len(stocks) < minimum_universe_count:
        raise RuntimeError(f"STAR universe unexpectedly small: {len(stocks)}")

    target_dir = Path(data_dir) if data_dir is not None else data_root() / "boards" / "star" / "intraday"
    csv_path = target_dir / f"{trade_date}_5min_baostock.csv"
    audit = {
        "tested_at_beijing": now.isoformat(),
        "trade_date_collected": trade_date,
        "universe_count": len(stocks),
        "provider_primary": "BaoStock query_history_k_data_plus frequency=5 adjustflag=3",
        "fields": FIELDS,
        "expected_regular_session_bars_per_stock": 48,
        "existing_data_policy": "Never overwrite or delete an existing date CSV.",
    }

    output_dir = Path(report_dir) if report_dir is not None else diagnostics_root() / "star-5min-collection"
    output_dir.mkdir(parents=True, exist_ok=True)

    if csv_path.exists():
        existing = inspect_existing_csv(csv_path, stocks)
        audit.update(existing)
        audit.update({
            "collection_verdict": (
                "EXISTING_DATA_PRESERVED_FULL" if existing["complete"]
                else "EXISTING_DATA_PRESERVED_INCOMPLETE"
            ),
            "baostock_login_and_queries_completed": False,
            "baostock_query_errors": None,
            "baostock_errors_by_code": {},
            "baostock_data_csv": str(csv_path),
            "baostock_data_csv_bytes": csv_path.stat().st_size,
            "baostock_data_is_canonical": existing["complete"],
        })
    else:
        login = api.login()
        if login.error_code != "0":
            raise RuntimeError("BaoStock login failed: " + login.error_msg)

        all_rows, per_stock, errors = [], {}, []
        retries_total = 0
        persisted_new_file = False
        concurrent_existing_file = False
        try:
            for index, stock in enumerate(stocks, 1):
                rows, error, retries = fetch_baostock_one(api, stock["code"], trade_date)
                retries_total += retries
                per_stock[stock["code"]] = rows
                if error:
                    errors.append({"code": stock["code"], "error": error})
                for row in rows:
                    saved = dict(row)
                    saved["name"] = stock.get("name", "")
                    all_rows.append(saved)
                if index % 50 == 0 or index == len(stocks):
                    print(
                        f"BaoStock progress {index}/{len(stocks)}; "
                        f"accumulated rows={len(all_rows)}; errors={len(errors)}",
                        flush=True,
                    )
        finally:
            try:
                api.logout()
            except Exception:
                pass

        stocks_with_48 = sum(1 for rows in per_stock.values() if len(rows) >= 48)
        is_complete = bool(all_rows) and not errors and stocks_with_48 == len(stocks)
        saved_csv_path = None
        partial_csv_created = False
        if all_rows:
            destination = csv_path if is_complete else output_dir / f"{trade_date}_partial.csv"
            try:
                _write_csv(destination, all_rows)
                if is_complete:
                    persisted_new_file = True
                else:
                    partial_csv_created = True
                saved_csv_path = destination
            except FileExistsError:
                # A concurrent run may have created the immutable destination.
                concurrent_existing_file = True
                saved_csv_path = destination if destination.exists() else None

        audit.update({
            "baostock_login_and_queries_completed": True,
            "baostock_rows_total": len(all_rows),
            "baostock_stocks_with_any_rows": sum(1 for rows in per_stock.values() if rows),
            "baostock_stocks_with_48_or_more_bars": stocks_with_48,
            "baostock_query_errors": len(errors),
            "baostock_retries": retries_total,
            "baostock_data_csv": str(saved_csv_path) if saved_csv_path else None,
            "baostock_data_csv_bytes": saved_csv_path.stat().st_size if saved_csv_path and saved_csv_path.exists() else 0,
            "baostock_errors_sample": errors[:50],
            "baostock_errors_by_code": {item["code"]: item["error"] for item in errors},
            "data_file_created_by_this_run": persisted_new_file,
            "partial_data_file_created_by_this_run": partial_csv_created,
            "baostock_data_is_canonical": persisted_new_file,
            "collection_verdict": (
                "EXISTING_DATA_PRESERVED_INCOMPLETE" if concurrent_existing_file and not is_complete
                else "EXISTING_DATA_PRESERVED_FULL" if concurrent_existing_file and is_complete
                else "BAOSTOCK_FULL_UNIVERSE_COLLECTED" if is_complete
                else "BAOSTOCK_DATA_NOT_YET_AVAILABLE" if len(all_rows) == 0 and not errors
                else "BAOSTOCK_PARTIAL_OR_ERRORS"
            ),
        })

    report_path = output_dir / f"{trade_date}.json"
    audit["report_path"] = str(report_path)
    report_path.write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")
    return audit


def main() -> int:
    report = collect_star_five_minute()
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
    return 0 if report["collection_verdict"] in (
        "BAOSTOCK_FULL_UNIVERSE_COLLECTED", "EXISTING_DATA_PRESERVED_FULL"
    ) else 2


if __name__ == "__main__":
    raise SystemExit(main())
