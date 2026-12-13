"""Historical daily-bar backfill using each date's own BaoStock stock pool.

Each unique stock is requested at most twice across the entire date range. Coverage and field completeness are
measured independently; a new snapshot replaces the old one when either metric
improves. Prior bytes and SHA256 are retained before atomic replacement.
"""
from __future__ import annotations

import csv
import os
import hashlib
import json
import math
import shutil
import tempfile
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ashare.storage.paths import data_root
from ashare.providers.baostock_concurrency import login_with_slot, logout_with_slot
from ashare.universe.rules import MINIMUMS

BOARDS = ("main_sh", "main_sz", "chinext", "star")
DAILY_FIELDS = "date,code,open,high,low,close,volume,amount"
CSV_FIELDS = ["date", "code", "name", "open", "high", "low", "close", "volume", "amount"]
REQUIRED_DATA_FIELDS = ("open", "high", "low", "close", "volume", "amount")
MAX_REQUEST_ATTEMPTS = 2
BJ = timezone(timedelta(hours=8))


def board_for(code: str):
    if code.startswith(("sh.60", "sh.68")) and len(code) == 9:
        return "star" if code.startswith("sh.68") else "main_sh"
    if code.startswith("sz.00") and len(code) == 9:
        return "main_sz"
    if code.startswith("sz.30") and len(code) == 9:
        return "chinext"
    return None


def _rows(query):
    result = []
    while query.next():
        result.append(dict(zip(query.fields, query.get_row_data())))
    if query.error_code != "0":
        raise RuntimeError(query.error_msg)
    return result


def _valid_daily_row(row, trade_date: str, code: str) -> bool:
    if row.get("date") != trade_date or row.get("code") != code or not (row.get("name") or "").strip():
        return False
    try:
        values = {key: float(row.get(key, "")) for key in REQUIRED_DATA_FIELDS}
    except (TypeError, ValueError):
        return False
    prices = [values[key] for key in ("open", "high", "low", "close")]
    return (
        all(math.isfinite(x) and x > 0 for x in prices)
        and math.isfinite(values["volume"]) and values["volume"] >= 0
        and math.isfinite(values["amount"]) and values["amount"] >= 0
        and prices[1] >= max(prices[0], prices[3])
        and prices[2] <= min(prices[0], prices[3])
        and prices[1] >= prices[2]
    )


def _field_is_valid(field: str, value) -> bool:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return False
    if not math.isfinite(number):
        return False
    if field in ("open", "high", "low", "close"):
        return number > 0
    return number >= 0


def _quality_summary(rows: list[dict], expected_codes: set[str], trade_date: str) -> dict:
    by_code = {}
    duplicates = 0
    for row in rows:
        code = (row.get("code") or "").strip()
        if code not in expected_codes:
            continue
        if code in by_code:
            duplicates += 1
            continue
        by_code[code] = row
    expected = len(expected_codes)
    received = len(by_code)
    cells = len(expected_codes) * len(REQUIRED_DATA_FIELDS)
    filled = sum(
        1 for row in by_code.values()
        for field in REQUIRED_DATA_FIELDS if _field_is_valid(field, row.get(field, ""))
    )
    valid = sum(1 for code, row in by_code.items() if _valid_daily_row(row, trade_date, code))
    return {
        "expected": expected,
        "received": received,
        "valid": valid,
        "invalid": received - valid,
        "coverage": round(received / expected, 6) if expected else 1.0,
        "field_completeness": round(filled / cells, 6) if cells else 1.0,
        "duplicates": duplicates,
    }


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _read_csv(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))


def _atomic_write_daily_snapshot(
    target: Path, rows: list[dict], expected_codes: set[str],
    board: str, trade_date: str,
    source: str = "BaoStock query_all_stock + query_history_k_data_plus",
) -> dict:
    target.parent.mkdir(parents=True, exist_ok=True)
    new_quality = _quality_summary(rows, expected_codes, trade_date)
    old_quality = None
    backup_path = None
    backup_sha256 = None
    if target.exists():
        try:
            old_rows = _read_csv(target)
            old_quality = _quality_summary(old_rows, expected_codes, trade_date)
        except Exception:
            old_rows = []
            old_quality = _quality_summary(old_rows, expected_codes, trade_date)
        improves = (
            new_quality["coverage"] > old_quality["coverage"]
            or new_quality["field_completeness"] > old_quality["field_completeness"]
        )
        if not improves:
            return {
                "replaced": False, "reason": "neither coverage nor field completeness improved",
                "old_quality": old_quality, "new_quality": new_quality,
            }

    version = datetime.now(BJ).strftime("%Y%m%dT%H%M%S%f%z")
    if target.exists():
        versions = target.parent / ".versions"
        versions.mkdir(parents=True, exist_ok=True)
        backup_path = versions / f"{trade_date}.{version}.csv"
        shutil.copy2(target, backup_path)
        backup_sha256 = _file_sha256(backup_path)

    fd, temp_name = tempfile.mkstemp(prefix=f".{trade_date}.", suffix=".tmp", dir=target.parent)
    staged = Path(temp_name)
    manifest_dir = target.parent / "manifests"
    manifest_dir.mkdir(parents=True, exist_ok=True)
    manifest_target = manifest_dir / f"{trade_date}.{version}.json"
    manifest_tmp = None
    replaced = False
    try:
        with os.fdopen(fd, "w", newline="", encoding="utf-8-sig") as stream:
            writer = csv.DictWriter(stream, fieldnames=CSV_FIELDS, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(sorted(rows, key=lambda row: row.get("code", "")))
            stream.flush()
            os.fsync(stream.fileno())
        staged_rows = _read_csv(staged)
        staged_quality = _quality_summary(staged_rows, expected_codes, trade_date)
        if staged_quality != new_quality:
            raise RuntimeError("Staged snapshot quality does not match in-memory quality")
        new_sha256 = _file_sha256(staged)
        manifest = {
            "dataset": "stock_daily", "board": board, "business_date": trade_date,
            "source": source, "collected_at_beijing": datetime.now(BJ).isoformat(),
            "version": version, "quality": new_quality, "sha256": new_sha256,
            "previous_version": {
                "backup_path": str(backup_path) if backup_path else None,
                "sha256": backup_sha256, "quality": old_quality,
            },
        }
        fd_manifest, manifest_name = tempfile.mkstemp(
            prefix=f".{trade_date}.", suffix=".tmp", dir=manifest_dir
        )
        manifest_tmp = Path(manifest_name)
        with os.fdopen(fd_manifest, "w", encoding="utf-8") as stream:
            json.dump(manifest, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(staged, target)
        replaced = True
        os.replace(manifest_tmp, manifest_target)
        return {
            "replaced": True, "path": str(target), "sha256": new_sha256,
            "backup_path": str(backup_path) if backup_path else None,
            "backup_sha256": backup_sha256, "old_quality": old_quality,
            "new_quality": new_quality, "manifest_path": str(manifest_target),
        }
    except Exception:
        if replaced:
            if backup_path and backup_path.exists():
                restore_fd, restore_name = tempfile.mkstemp(
                    prefix=f".{trade_date}.restore.", suffix=".tmp", dir=target.parent
                )
                os.close(restore_fd)
                shutil.copy2(backup_path, restore_name)
                os.replace(restore_name, target)
            else:
                target.unlink(missing_ok=True)
        raise
    finally:
        staged.unlink(missing_ok=True)
        if manifest_tmp:
            manifest_tmp.unlink(missing_ok=True)


def backfill_stock_history(trade_dates: list[str], audit: dict, api=None) -> dict:
    """Use each date's own stock pool, then fetch each unique stock once (retry once)."""
    if api is None:
        import baostock as api
    dates = sorted(set(trade_dates))
    if len(dates) != len(trade_dates):
        raise ValueError("Duplicate historical trade dates supplied")
    for day in dates:
        datetime.strptime(day, "%Y-%m-%d")
    if not dates:
        raise ValueError("No historical trading dates supplied")

    report = audit.setdefault("stock_daily", {})
    report.update({
        "status": "IN_PROGRESS",
        "trade_dates": dates,
        "max_requests_per_stock_day": MAX_REQUEST_ATTEMPTS,
        "pool_policy": "query_all_stock(day=each requested trade date)",
    })
    board_dirs = {board: data_root() / "boards" / board / "daily" for board in BOARDS}
    pools_by_date = {}
    names_by_code = {}
    fetch_errors = []
    persistence_errors = []
    requests = defaultdict(int)
    history_by_code_date = defaultdict(dict)
    duplicate_history = set()

    login, slot = login_with_slot(api)
    if login.error_code != "0":
        raise RuntimeError("BaoStock login failed: " + login.error_msg)
    try:
        # Freeze each historical date's expected universe before requesting any bars.
        for day in dates:
            pool_query = api.query_all_stock(day=day)
            if pool_query.error_code != "0":
                raise RuntimeError(f"BaoStock historical universe failed for {day}: {pool_query.error_msg}")
            required_pool_fields = {"code", "code_name"}
            missing_pool_fields = sorted(required_pool_fields.difference(pool_query.fields))
            if missing_pool_fields:
                raise RuntimeError(
                    f"BaoStock historical pool fields missing for {day}: "
                    + ",".join(missing_pool_fields)
                )
            pool_rows = _rows(pool_query)
            pools = {board: {} for board in BOARDS}
            for item in pool_rows:
                code = (item.get("code") or "").strip()
                name = (item.get("code_name") or "").strip()
                board = board_for(code)
                if board and name and "ST" not in name.upper() and "退" not in name:
                    if code in pools[board]:
                        raise RuntimeError(f"Duplicate stock {code} in {day} historical pool")
                    pools[board][code] = name
                    names_by_code.setdefault(code, name)
            for board, minimum in MINIMUMS.items():
                if len(pools[board]) < minimum:
                    raise RuntimeError(
                        f"Historical {board} pool on {day} is unexpectedly small: "
                        f"{len(pools[board])} < {minimum}"
                    )
            pools_by_date[day] = pools

        # Request one stock for one business date at a time.
        # The two-attempt ceiling applies to each (stock, date) pair.
        for date_index, day in enumerate(dates, 1):
            codes = sorted(
                code for board in BOARDS for code in pools_by_date[day][board]
            )
            for index, code in enumerate(codes, 1):
                last_error = None
                for attempt in range(1, MAX_REQUEST_ATTEMPTS + 1):
                    requests[(code, day)] += 1
                    try:
                        query = api.query_history_k_data_plus(
                            code, DAILY_FIELDS, day, day,
                            frequency="d", adjustflag="3",
                        )
                        if query.error_code != "0":
                            raise RuntimeError(query.error_msg)
                        rows = _rows(query)
                        matched = []
                        for raw in rows:
                            returned_day = (raw.get("date") or "").strip()
                            returned_code = (raw.get("code") or "").strip()
                            if returned_day != day:
                                continue
                            if returned_code != code:
                                raise RuntimeError(
                                    f"BaoStock returned mismatched stock code {returned_code!r} for {code}"
                                )
                            matched.append(raw)
                        if len(matched) > 1:
                            duplicate_history.add((code, day))
                        elif matched:
                            row = {"date": day, "code": code, "name": names_by_code[code]}
                            row.update({
                                field: matched[0].get(field, "")
                                for field in REQUIRED_DATA_FIELDS
                            })
                            history_by_code_date[code][day] = row
                        last_error = None
                        break
                    except Exception as exc:
                        last_error = repr(exc)
                        if attempt < MAX_REQUEST_ATTEMPTS:
                            try:
                                logout_with_slot(api, slot)
                            except Exception:
                                pass
                            login, slot = login_with_slot(api)
                            if login.error_code != "0":
                                last_error += "; relogin failed: " + login.error_msg
                            time.sleep(1)
                if last_error:
                    fetch_errors.append({
                        "code": code, "date": day,
                        "error": last_error, "attempts": requests[(code, day)],
                    })
                if index % 250 == 0:
                    print(
                        f"BaoStock history progress date={day} {index}/{len(codes)}",
                        flush=True,
                    )

    finally:
        try:
            logout_with_slot(api, slot)
        except Exception:
            pass

    date_results = []
    for day in dates:
        for board in BOARDS:
            expected = pools_by_date[day][board]
            output = []
            errors_for_board = []
            for code in sorted(expected):
                if (code, day) in {(item["code"], item["date"]) for item in fetch_errors}:
                    errors_for_board.append(code)
                    continue
                row = history_by_code_date.get(code, {}).get(day)
                if row is None or (code, day) in duplicate_history:
                    continue
                row = dict(row)
                row["name"] = expected[code]
                output.append(row)

            quality = _quality_summary(output, set(expected), day)
            target = board_dirs[board] / f"{day}.csv"
            try:
                persistence = _atomic_write_daily_snapshot(
                    target, output, set(expected), board, day
                )
            except Exception as exc:
                persistence = None
                persistence_errors.append({"date": day, "board": board, "error": repr(exc)})

            date_results.append({
                "date": day, "board": board, "expected": len(expected),
                "received": quality["received"], "valid": quality["valid"],
                "invalid": quality["invalid"], "duplicates": quality["duplicates"],
                "coverage_pct": round(quality["coverage"] * 100, 4),
                "field_completeness_pct": round(quality["field_completeness"] * 100, 4),
                "failed_requests": len(errors_for_board),
                "duplicate_daily_rows": sum(
                    1 for code in expected if (code, day) in duplicate_history
                ),
                "persistence": persistence,
            })

    max_requests = max(requests.values(), default=0)
    unique_codes = {code for pools in pools_by_date.values()
                    for board in BOARDS for code in pools[board]}
    if max_requests > MAX_REQUEST_ATTEMPTS:
        raise RuntimeError("Internal request limit exceeded for a stock/date pair")
    report.update({
        "date_results": date_results,
        "unique_stocks_requested": len(unique_codes),
        "fetch_error_count": len(fetch_errors),
        "fetch_error_sample": fetch_errors[:100],
        "persistence_error_count": len(persistence_errors),
        "persistence_error_sample": persistence_errors[:50],
        "complete_dates": sum(
            1 for item in date_results
            if item["coverage_pct"] == 100.0
            and item["field_completeness_pct"] == 100.0
        ),
        "incomplete_dates": sum(
            1 for item in date_results
            if item["coverage_pct"] < 100.0
            or item["field_completeness_pct"] < 100.0
        ),
        "max_requests_observed": max_requests,
        "max_requests_per_stock_day": max_requests,
        "status": (
            "PASS"
            if not fetch_errors and not persistence_errors
            and all(
                item["coverage_pct"] == 100.0
                and item["field_completeness_pct"] == 100.0
                for item in date_results
            )
            else "PARTIAL"
        ),
    })
    return report

