"""Three-year BaoStock daily history backfill for the Shanghai/Shenzhen main boards.

BaoStock supplies the point-in-time universe, trading calendar, and unadjusted
OHLCV/amount. Complete snapshots are backed up and atomically replaced; incomplete
 date/board snapshots are never published.
"""
from __future__ import annotations

import concurrent.futures
import csv
import hashlib
import json
import multiprocessing
import os
import tempfile
import time
from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from ashare.collectors.preparation.suspension_calendar import suspensions_on
from ashare.providers.baostock_concurrency import login_with_slot, logout_with_slot
from ashare.storage.paths import data_root, results_root

BOARDS = ("main_sh", "main_sz")
BOARD_MINIMUMS = {"main_sh": 900, "main_sz": 800}
CSV_FIELDS = ["date", "code", "name", "open", "high", "low", "close", "volume", "amount", "is_limit_up"]
DATA_FIELDS = ("open", "high", "low", "close", "volume", "amount")
START_DATE = "2023-12-18"
END_DATE = "2026-12-17"
OVERWRITE_FROM = "2026-06-01"
MAX_WORKERS = 8
BJ_OFFSET = timedelta(hours=8)


def board_for(code: str) -> str | None:
    if code.startswith(("sh.60",)) and len(code) == 9:
        return "main_sh"
    if code.startswith("sz.00") and len(code) == 9:
        return "main_sz"
    return None


def _read_query(query) -> list[dict]:
    rows = []
    while query.next():
        rows.append(dict(zip(query.fields, query.get_row_data())))
    if query.error_code != "0":
        raise RuntimeError(query.error_msg)
    return rows


def _trade_dates(api, start: str, end: str) -> list[str]:
    query = api.query_trade_dates(start_date=start, end_date=end)
    if query.error_code != "0":
        raise RuntimeError("BaoStock trade calendar failed: " + query.error_msg)
    rows = _read_query(query)
    return sorted(row["calendar_date"] for row in rows if row.get("is_trading_day") == "1")


def _stock_metadata(api) -> dict[str, str]:
    query = api.query_stock_basic()
    if query.error_code != "0":
        raise RuntimeError("BaoStock stock-basic query failed: " + query.error_msg)
    required = {"code", "ipoDate"}
    missing = required.difference(query.fields)
    if missing:
        raise RuntimeError("BaoStock stock-basic schema missing: " + ",".join(sorted(missing)))
    return {
        row["code"].strip(): row.get("ipoDate", "").strip()
        for row in _read_query(query) if row.get("code")
    }


def _query_all_stock_chunk(days: list[str]) -> dict[str, dict[str, dict[str, str]]]:
    """Fetch a disjoint set of BaoStock historical universes in one isolated session."""
    import baostock as bs

    login, slot = login_with_slot(bs)
    if login.error_code != "0":
        raise RuntimeError("BaoStock worker login failed: " + login.error_msg)
    result: dict[str, dict[str, dict[str, str]]] = {}
    try:
        for day in days:
            query = bs.query_all_stock(day=day)
            if query.error_code != "0":
                raise RuntimeError(
                    f"BaoStock point-in-time universe failed for {day}: {query.error_msg}"
                )
            by_board = {board: {} for board in BOARDS}
            for item in _read_query(query):
                code = (item.get("code") or "").strip()
                name = (item.get("code_name") or "").strip()
                board = board_for(code)
                if not board:
                    continue
                if not name:
                    raise RuntimeError(
                        f"Point-in-time main-board member has empty name: {code} on {day}"
                    )
                if code in by_board[board]:
                    raise RuntimeError(f"Duplicate point-in-time member {code} on {day}")
                by_board[board][code] = name
            result[day] = by_board
    finally:
        logout_with_slot(bs, slot)
    return result


def _fetch_point_in_time_pools_parallel(
    trade_dates: list[str], workers: int = 5
) -> dict[str, dict[str, dict[str, str]]]:
    """Query dated BaoStock universes concurrently, respecting the five-session host limit."""
    if workers < 1 or workers > 5:
        raise ValueError("BaoStock universe workers must be between 1 and 5")
    chunks = [trade_dates[index::workers] for index in range(workers)]
    chunks = [chunk for chunk in chunks if chunk]
    merged: dict[str, dict[str, dict[str, str]]] = {}
    with concurrent.futures.ProcessPoolExecutor(
        max_workers=len(chunks),
        mp_context=multiprocessing.get_context("spawn"),
    ) as executor:
        futures = [executor.submit(_query_all_stock_chunk, chunk) for chunk in chunks]
        for future in concurrent.futures.as_completed(futures):
            batch = future.result()
            overlap = set(merged).intersection(batch)
            if overlap:
                raise RuntimeError("Duplicate BaoStock date batches: " + ",".join(sorted(overlap)))
            merged.update(batch)
    if set(merged) != set(trade_dates):
        missing = sorted(set(trade_dates).difference(merged))
        raise RuntimeError("BaoStock historical universe dates missing: " + ",".join(missing[:20]))
    return merged


def _point_in_time_pools(
    api, trade_dates: list[str],
    raw_pools_by_day: dict[str, dict[str, dict[str, str]]] | None = None,
) -> tuple[dict, dict, dict]:
    pools = {}
    names = {}
    suspension_exclusions = {}
    for index, day in enumerate(trade_dates, 1):
        if raw_pools_by_day is None:
            query = api.query_all_stock(day=day)
            if query.error_code != "0":
                raise RuntimeError(f"BaoStock point-in-time universe failed for {day}: {query.error_msg}")
            rows = _read_query(query)
            by_board = {board: {} for board in BOARDS}
            for item in rows:
                code = (item.get("code") or "").strip()
                name = (item.get("code_name") or "").strip()
                board = board_for(code)
                if board:
                    if not name:
                        raise RuntimeError(f"Point-in-time main-board member has empty name: {code} on {day}")
                    if code in by_board[board]:
                        raise RuntimeError(f"Duplicate point-in-time member {code} on {day}")
                    by_board[board][code] = name
        else:
            if day not in raw_pools_by_day:
                raise RuntimeError(f"Missing parallel BaoStock universe result for {day}")
            by_board = {
                board: dict(raw_pools_by_day[day].get(board, {})) for board in BOARDS
            }
        for board in BOARDS:
            for code, name in by_board[board].items():
                names.setdefault(code, name)
        suspended = suspensions_on(day)
        excluded_today = []
        for board in BOARDS:
            for code in list(by_board[board]):
                if code in suspended:
                    excluded_today.append(code)
                    del by_board[board][code]
        suspension_exclusions[day] = sorted(excluded_today)
        for board, minimum in BOARD_MINIMUMS.items():
            if len(by_board[board]) < minimum:
                raise RuntimeError(
                    f"Point-in-time {board} pool too small on {day}: "
                    f"{len(by_board[board])} < {minimum}"
                )
        pools[day] = by_board
        if index % 50 == 0:
            print(f"Point-in-time universe progress {index}/{len(trade_dates)}", flush=True)
    return pools, names, suspension_exclusions


def _fetch_baostock_code_history(api, code: str, name: str, start_day: str, end_day: str) -> tuple[list[dict], str | None]:
    """Fetch one security's complete unadjusted daily history in one BaoStock query."""
    query_start = (date.fromisoformat(start_day) - timedelta(days=30)).isoformat()
    fields = "date,code,open,high,low,close,volume,amount,tradestatus"
    last_error = None
    for attempt in range(2):
        try:
            query = api.query_history_k_data_plus(
                code, fields, start_date=query_start, end_date=end_day,
                frequency="d", adjustflag="3",
            )
            if query.error_code != "0":
                raise RuntimeError(query.error_msg)
            if "tradestatus" not in query.fields:
                raise RuntimeError("BaoStock daily response omitted tradestatus")
            raw_rows = _read_query(query)
            rows = []
            for raw in raw_rows:
                day = (raw.get("date") or "").strip()
                returned_code = (raw.get("code") or "").strip()
                if not day or day < query_start or day > end_day:
                    continue
                if returned_code != code:
                    raise RuntimeError(
                        f"BaoStock returned mismatched code {returned_code!r} for {code}"
                    )
                row = {"date": day, "code": code, "name": name}
                row.update({field: (raw.get(field) or "").strip()
                            for field in DATA_FIELDS})
                row["tradestatus"] = (raw.get("tradestatus") or "").strip()
                if row["tradestatus"] not in {"0", "1"}:
                    raise RuntimeError("BaoStock returned invalid tradestatus for " + code + " on " + day)
                rows.append(row)
            rows.sort(key=lambda item: item["date"])
            return rows, None
        except Exception as exc:
            last_error = repr(exc)
            if attempt == 0:
                time.sleep(0.5)
    return [], last_error



def _is_st_name(name: str) -> bool:
    normalized = (name or "").strip().upper().replace(" ", "")
    return "ST" in normalized


def _limit_up_value(row: dict, previous_close: str | None, ipo_date: str,
                    trade_day_index: dict[str, int], previous_name: str | None = None) -> str:
    day = row["date"]
    current_name = (row.get("name") or "").strip()
    if current_name.startswith("退市") and not (previous_name or "").strip().startswith("退市"):
        return "false"
    if ipo_date:
        try:
            ipo = date.fromisoformat(ipo_date)
            ipo_text = ipo.isoformat()
            ipo_index = trade_day_index.get(ipo_text)
            if ipo_index is None:
                later_sessions = [
                    index for session, index in trade_day_index.items() if session >= ipo_text
                ]
                ipo_index = min(later_sessions) if later_sessions else None
            day_index = trade_day_index.get(day)
            if ipo_index is not None and day_index is not None:
                no_limit_sessions = 5 if ipo >= date(2023, 4, 10) else 1
                if ipo_index <= day_index < ipo_index + no_limit_sessions:
                    return "false"
        except ValueError:
            pass
    if not previous_close:
        return "unknown"
    try:
        prior = Decimal(str(previous_close))
        close = Decimal(str(row["close"]))
        is_st = _is_st_name(row.get("name", ""))
        # Main-board ST limits changed from 5% to 10% effective 2026-07-06.
        ratio = (
            Decimal("0.05")
            if is_st and day < "2026-07-06"
            else Decimal("0.10")
        )
        limit_price = (prior * (Decimal("1") + ratio)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        change_ratio = abs(close / prior - Decimal("1"))
        # A move beyond the permitted band usually indicates an ex-right reference
        # price or source anomaly; do not force a false positive/negative label.
        if change_ratio > ratio + Decimal("0.03") or close > limit_price + Decimal("0.01"):
            return "unknown"
        return "true" if close >= limit_price else "false"
    except Exception:
        return "unknown"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _publish_snapshot(target: Path, rows: list[dict], expected_codes: set[str],
                      *, overwrite_existing: bool = True) -> dict:
    by_code = {row["code"]: row for row in rows}
    if len(by_code) != len(rows) or set(by_code) != expected_codes:
        raise RuntimeError("Refusing incomplete or duplicate BaoStock main-board snapshot")
    for row in rows:
        if any(not str(row.get(field, "")).strip() for field in DATA_FIELDS):
            raise RuntimeError(f"Refusing row with missing required field: {row.get('code')}")
        if row.get("is_limit_up") not in {"true", "false", "unknown"}:
            raise RuntimeError(f"Invalid is_limit_up value for {row.get('code')}")
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_file() and not overwrite_existing:
        with target.open(newline="", encoding="utf-8-sig") as stream:
            reader = csv.DictReader(stream)
            existing_fields = set(reader.fieldnames or [])
            existing_rows = list(reader)
        existing_codes = {item.get("code", "") for item in existing_rows}
        if (
            "is_limit_up" in existing_fields
            and len(existing_rows) == len(expected_codes)
            and existing_codes == expected_codes
            and all(item.get("is_limit_up") in {"true", "false", "unknown"} for item in existing_rows)
        ):
            return {
                "path": str(target), "sha256": _sha256(target),
                "preserved_existing": True, "rows": len(existing_rows),
            }
    backup = None
    old_sha = _sha256(target) if target.is_file() else None
    if target.is_file():
        backup_dir = target.parent / ".versions"
        backup_dir.mkdir(parents=True, exist_ok=True)
        backup = backup_dir / f"{target.stem}.{datetime.now().strftime('%Y%m%dT%H%M%S%f')}.csv"
        backup.write_bytes(target.read_bytes())
        if _sha256(backup) != old_sha:
            raise RuntimeError("Existing snapshot backup SHA256 mismatch")
    fd, temp_name = tempfile.mkstemp(prefix=f".{target.stem}.", suffix=".tmp", dir=target.parent)
    staged = Path(temp_name)
    try:
        with os.fdopen(fd, "w", newline="", encoding="utf-8-sig") as stream:
            writer = csv.DictWriter(stream, fieldnames=CSV_FIELDS, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(sorted(rows, key=lambda item: item["code"]))
            stream.flush()
            os.fsync(stream.fileno())
        with staged.open(newline="", encoding="utf-8-sig") as stream:
            check = list(csv.DictReader(stream))
        if len(check) != len(expected_codes) or {row["code"] for row in check} != expected_codes:
            raise RuntimeError("Staged snapshot read-back validation failed")
        os.replace(staged, target)
    except Exception:
        staged.unlink(missing_ok=True)
        raise
    return {
        "path": str(target), "sha256": _sha256(target),
        "previous_sha256": old_sha, "backup_path": str(backup) if backup else None,
        "backup_sha256": _sha256(backup) if backup else None, "rows": len(rows),
    }


def run(start_date: str = START_DATE, end_date: str = END_DATE,
        overwrite_from: str = OVERWRITE_FROM, *, api=None, fetcher=None,
        workers: int = MAX_WORKERS) -> dict:
    start = date.fromisoformat(start_date)
    end = date.fromisoformat(end_date)
    overwrite = date.fromisoformat(overwrite_from)
    if start > end or overwrite < start or overwrite > end or workers < 1 or workers > 16:
        raise ValueError("Invalid date range, overwrite boundary, or worker count")
    if api is None:
        import baostock as api
    report = {
        "dataset": "BaoStock main-board three-year daily bars",
        "source": "BaoStock query_history_k_data_plus (adjustflag=3)",
        "membership_source": "BaoStock query_all_stock(day=trade_date)",
        "start_date": start.isoformat(), "end_date": end.isoformat(),
        "overwrite_from": overwrite.isoformat(),
        "status": "IN_PROGRESS", "date_board_results": [],
    }
    # Use one authenticated BaoStock session for both historical membership and
    # per-security daily bars. The prior parallel-session experiment was unstable.
    login, slot = login_with_slot(api)
    if login.error_code != "0":
        raise RuntimeError("BaoStock login failed: " + login.error_msg)
    try:
        calendar_dates = _trade_dates(api, (start - timedelta(days=30)).isoformat(), end.isoformat())
        trade_dates = [day for day in calendar_dates if start.isoformat() <= day <= end.isoformat()]
        if not trade_dates:
            raise RuntimeError("No trading dates in requested period")
        ipo_dates = _stock_metadata(api)
        pools, _, suspension_exclusions = _point_in_time_pools(api, calendar_dates)
        all_codes = sorted({
            code for day in trade_dates for board in BOARDS for code in pools[day][board]
        })
        canonical_names = {
            code: next(pools[day][board][code] for day in reversed(trade_dates)
                       for board in BOARDS if code in pools[day][board])
            for code in all_codes
        }
        histories = {}
        fetch_errors = []
        for index, code in enumerate(all_codes, 1):
            rows, error = _fetch_baostock_code_history(
                api, code, canonical_names[code], start.isoformat(), end.isoformat()
            )
            histories[code] = rows
            if error:
                fetch_errors.append({
                    "code": code, "source": "BaoStock",
                    "start_date": (start - timedelta(days=30)).isoformat(),
                    "end_date": end.isoformat(), "error": error,
                })
            if index % 100 == 0:
                print(f"BaoStock history progress {index}/{len(all_codes)}", flush=True)
    finally:
        logout_with_slot(api, slot)

    trade_day_index = {day: index for index, day in enumerate(calendar_dates)}
    rows_by_code_date = {}
    for code, rows in histories.items():
        previous_close = None
        previous_name = None
        for row in rows:
            if row["date"] < start.isoformat() or row["date"] > end.isoformat():
                if row.get("tradestatus") != "0" and row.get("close"):
                    previous_close = row["close"]
                code_board = board_for(code)
                previous_name = pools.get(row["date"], {}).get(code_board, {}).get(code, previous_name)
                continue
            row = dict(row)
            code_board = board_for(code)
            point_name = pools.get(row["date"], {}).get(code_board, {}).get(code)
            if point_name:
                row["name"] = point_name
            if row.get("tradestatus") == "0":
                rows_by_code_date[(code, row["date"])] = row
                continue
            row["is_limit_up"] = _limit_up_value(
                row, previous_close, ipo_dates.get(code, ""), trade_day_index, previous_name
            )
            rows_by_code_date[(code, row["date"])] = row
            if row.get("close"):
                previous_close = row["close"]
            previous_name = point_name or previous_name

    date_results = []
    persistence_errors = []
    invalid_bar_samples = []
    invalid_bar_count = 0
    suspension_exclusions_from_baostock = {day: [] for day in trade_dates}
    for day_index, day in enumerate(trade_dates, 1):
        for board in BOARDS:
            point_in_time_expected = pools[day][board]
            expected = {}
            rows = []
            missing = []
            suspended_today = []
            for code, name in point_in_time_expected.items():
                row = rows_by_code_date.get((code, day))
                if row is not None and row.get("tradestatus") == "0":
                    suspended_today.append(code)
                    suspension_exclusions_from_baostock[day].append(code)
                    continue
                if row is None:
                    missing.append(code)
                    continue
                invalid_fields = [field for field in DATA_FIELDS
                                  if not str(row.get(field, "")).strip()]
                if invalid_fields:
                    missing.append(code)
                    invalid_bar_count += 1
                    if len(invalid_bar_samples) < 200:
                        invalid_bar_samples.append({
                            "date": day, "board": board, "code": code,
                            "tradestatus": row.get("tradestatus"),
                            "missing_fields": invalid_fields,
                        })
                    continue
                expected[code] = name
                rows.append({**row, "name": name})
            result = {
                "date": day, "board": board,
                "point_in_time_member_count": len(point_in_time_expected),
                "suspension_excluded_count": len(suspended_today),
                "expected": len(expected),
                "received": len(rows), "missing_count": len(missing),
                "coverage": round(len(rows) / len(expected), 6) if expected else 1.0,
                "published": False,
            }
            if not missing:
                target = data_root() / "boards" / board / "daily" / f"{day}.csv"
                try:
                    result["persistence"] = _publish_snapshot(
                        target, rows, set(expected),
                        overwrite_existing=day >= overwrite.isoformat(),
                    )
                    result["published"] = True
                except Exception as exc:
                    persistence_errors.append({"date": day, "board": board, "error": repr(exc)})
                    result["persistence_error"] = repr(exc)
            else:
                result["missing_codes_sample"] = missing[:50]
            date_results.append(result)
        if day_index % 50 == 0:
            print(f"Snapshot publication progress {day_index}/{len(trade_dates)}", flush=True)

    incomplete = [item for item in date_results if not item["published"]]
    report.update({
        "trade_dates": trade_dates, "trade_date_count": len(trade_dates),
        "unique_stock_count": len(all_codes), "fetched_stock_count": len(histories),
        "verified_suspension_exclusions": (
            sum(len(items) for items in suspension_exclusions.values())
            + sum(len(items) for items in suspension_exclusions_from_baostock.values())
        ),
        "suspension_exclusions_by_date": {
            day: sorted(set(suspension_exclusions.get(day, []))
                        | set(suspension_exclusions_from_baostock.get(day, [])))
            for day in trade_dates
        },
        "baostock_tradestatus_suspension_exclusions": sum(
            len(items) for items in suspension_exclusions_from_baostock.values()
        ),
        "invalid_bar_count": invalid_bar_count,
        "invalid_bar_sample": invalid_bar_samples,
        "fetch_error_count": len(fetch_errors), "fetch_error_sample": fetch_errors[:100],
        "persistence_error_count": len(persistence_errors),
        "persistence_error_sample": persistence_errors[:50],
        "published_date_board_count": sum(item["published"] for item in date_results),
        "incomplete_date_board_count": len(incomplete),
        "overwritten_date_board_count": sum(
            1 for item in date_results if item["published"] and item["date"] >= overwrite.isoformat()
            and item.get("persistence", {}).get("previous_sha256")
        ),
        "legacy_schema_migration_count": sum(
            1 for item in date_results if item["published"]
            and item.get("persistence", {}).get("previous_sha256")
            and item["date"] < overwrite.isoformat()
        ),
        "date_board_results": date_results,
        "status": "PASS" if not fetch_errors and not persistence_errors and not incomplete else "PARTIAL",
    })
    report_root = results_root("baostock-main-board-backfill")
    report_root.mkdir(parents=True, exist_ok=True)
    report_path = report_root / f"baostock_main_board_{start.isoformat()}_{end.isoformat()}.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report["report_path"] = str(report_path)
    print(json.dumps({k: v for k, v in report.items() if k != "date_board_results"}, ensure_ascii=False, indent=2))
    return report


if __name__ == "__main__":
    outcome = run(
        os.getenv("START_DATE", START_DATE),
        os.getenv("END_DATE", END_DATE),
        os.getenv("OVERWRITE_FROM", OVERWRITE_FROM),
        workers=int(os.getenv("BAOSTOCK_BACKFILL_WORKERS", str(MAX_WORKERS))),
    )
    if outcome["status"] != "PASS":
        raise SystemExit("BaoStock main-board three-year backfill incomplete")
