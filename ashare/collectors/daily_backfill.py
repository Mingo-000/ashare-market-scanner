"""Historical stock daily-bar backfill with strict status and quality gates.

The collector builds each date's historical stock/state matrix, retrieves daily
bars only for normal trading sessions, and replaces a daily snapshot only after
100% validation, prior-version backup, SHA256 capture, and atomic staging.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import os
import re
import shutil
import tempfile
import time
from collections import defaultdict
from datetime import date as date_type, datetime, timedelta, timezone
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


BJ = timezone(timedelta(hours=8))


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _valid_daily_row(row: dict, trade_date: str, code: str) -> bool:
    if row.get("date") != trade_date or row.get("code") != code or not (row.get("name") or "").strip():
        return False
    try:
        prices = {key: float(row.get(key, "")) for key in ("open", "high", "low", "close")}
        volume = float(row.get("volume", ""))
        amount = float(row.get("amount", ""))
    except (TypeError, ValueError):
        return False
    return (
        all(math.isfinite(value) and value > 0 for value in prices.values())
        and math.isfinite(volume) and math.isfinite(amount)
        and prices["high"] >= max(prices["open"], prices["close"])
        and prices["low"] <= min(prices["open"], prices["close"])
        and prices["high"] >= prices["low"]
        and volume >= 0 and amount >= 0
    )


def _quality_summary(rows: list[dict], expected_codes: set[str], trade_date: str) -> dict:
    seen = set()
    valid = set()
    invalid = 0
    duplicates = 0
    for row in rows:
        code = (row.get("code") or "").strip()
        if code not in expected_codes:
            continue
        if code in seen:
            duplicates += 1
            continue
        seen.add(code)
        if _valid_daily_row(row, trade_date, code):
            valid.add(code)
        else:
            invalid += 1
    expected = len(expected_codes)
    coverage = len(valid) / expected if expected else 1.0
    return {
        "expected": expected, "valid": len(valid), "invalid": invalid,
        "duplicates": duplicates, "coverage": round(coverage, 6),
    }


def _atomic_write_daily_snapshot(
    target: Path, rows: list[dict], expected_codes: set[str],
    board: str, trade_date: str, status_counts: dict,
    source: str = "BaoStock query_stock_basic + query_all_stock + query_history_k_data_plus",
) -> dict:
    """Stage, validate, preserve the prior version, then atomically replace one daily file."""
    target.parent.mkdir(parents=True, exist_ok=True)
    new_quality = _quality_summary(rows, expected_codes, trade_date)
    if new_quality["coverage"] != 1.0 or new_quality["invalid"] or new_quality["duplicates"]:
        raise RuntimeError("Refusing to persist a daily snapshot below 100% validated coverage")

    old_rows = []
    old_quality = None
    backup_path = None
    backup_sha256 = None
    if target.exists():
        try:
            with target.open(newline="", encoding="utf-8-sig") as stream:
                old_rows = list(csv.DictReader(stream))
        except Exception:
            old_rows = []
        old_quality = _quality_summary(old_rows, expected_codes, trade_date)
        old_score = (
            old_quality["coverage"], -old_quality["invalid"], -old_quality["duplicates"]
        )
        new_score = (
            new_quality["coverage"], -new_quality["invalid"], -new_quality["duplicates"]
        )
        if new_score < old_score:
            raise RuntimeError("Refusing to replace a higher-quality existing daily file")

    version = datetime.now(BJ).strftime("%Y%m%dT%H%M%S%f%z")
    if target.exists():
        versions_dir = target.parent / ".versions"
        versions_dir.mkdir(parents=True, exist_ok=True)
        backup_path = versions_dir / f"{trade_date}.{version}.csv"
        shutil.copy2(target, backup_path)
        backup_sha256 = _file_sha256(backup_path)

    fd, staged_name = tempfile.mkstemp(prefix=f".{trade_date}.", suffix=".tmp", dir=target.parent)
    staged_path = Path(staged_name)
    manifest_dir = target.parent / "manifests"
    manifest_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = manifest_dir / f"{trade_date}.{version}.json"
    manifest_tmp = None
    replaced = False
    try:
        with os.fdopen(fd, "w", newline="", encoding="utf-8-sig") as stream:
            writer = csv.DictWriter(stream, fieldnames=CSV_FIELDS, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(sorted(rows, key=lambda item: item["code"]))
            stream.flush()
            os.fsync(stream.fileno())
        with staged_path.open(newline="", encoding="utf-8-sig") as staged_stream:
            staged_rows = list(csv.DictReader(staged_stream))
        staged_quality = _quality_summary(staged_rows, expected_codes, trade_date)
        if staged_quality != new_quality:
            raise RuntimeError("Staged daily file quality differs from validated in-memory rows")
        if staged_quality["coverage"] != 1.0 or staged_quality["invalid"] or staged_quality["duplicates"]:
            raise RuntimeError("Staged daily file failed 100% validation")
        new_sha256 = _file_sha256(staged_path)
        manifest = {
            "dataset": "stock_daily",
            "board": board,
            "business_date": trade_date,
            "source": source,
            "collected_at_beijing": datetime.now(BJ).isoformat(),
            "version": version,
            "coverage": new_quality["coverage"],
            "quality": new_quality,
            "historical_status_counts": status_counts,
            "sha256": new_sha256,
            "previous_version": {
                "backup_path": str(backup_path) if backup_path else None,
                "sha256": backup_sha256,
                "quality": old_quality,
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
        os.replace(staged_path, target)
        replaced = True
        os.replace(manifest_tmp, manifest_path)
        return {
            "path": str(target), "sha256": new_sha256, "version": version,
            "backup_path": str(backup_path) if backup_path else None,
            "backup_sha256": backup_sha256, "old_quality": old_quality,
            "new_quality": new_quality, "manifest_path": str(manifest_path),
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
        staged_path.unlink(missing_ok=True)
        if manifest_tmp is not None:
            manifest_tmp.unlink(missing_ok=True)


def backfill_stock_history(trade_dates: list[str], audit: dict, api=None) -> dict:
    """Backfill requested dates using date-specific listing and trading states.

    Trading dates must be supplied by the caller. Suspensions are status records,
    not OHLC bars. Unknown states and incomplete/invalid normal bars block writes.
    Existing files are replaced only when the new snapshot passes quality gates;
    the old bytes and SHA256 are retained before atomic replacement.
    """
    if api is None:
        import baostock as api
    if len(set(trade_dates)) != len(trade_dates):
        raise ValueError("Duplicate historical trade dates supplied")
    for day in trade_dates:
        date_type.fromisoformat(day)
    trade_dates = sorted(trade_dates)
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
        start, end = min(all_missing_dates), max(all_missing_dates)
        by_code_date = defaultdict(dict)
        duplicate_history_keys = set()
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
                            if (row.get("code") or "").strip() != code:
                                raise RuntimeError("BaoStock history returned a mismatched stock code")
                            if date in by_code_date[code]:
                                duplicate_history_keys.add((code, date))
                            else:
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
        persistence_errors = []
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
                        if (code, date) in duplicate_history_keys:
                            raise ValueError("duplicate daily rows for stock/date")
                        if (row.get("tradestatus") or "").strip() != "1":
                            raise ValueError("daily tradestatus conflicts with historical universe NORMAL")
                        candidate = {
                            "date": date, "code": code, "name": name,
                            "open": row.get("open", ""), "high": row.get("high", ""),
                            "low": row.get("low", ""), "close": row.get("close", ""),
                            "volume": row.get("volume", ""), "amount": row.get("amount", ""),
                        }
                        if not _valid_daily_row(candidate, date, code):
                            raise ValueError("invalid or incomplete daily fields/OHLC geometry")
                        volume = float(candidate["volume"])
                        candidate["volume"] = str(int(volume)) if volume.is_integer() else str(volume)
                        output.append(candidate)
                    except Exception as exc:
                        invalid.append({"code": code, "error": repr(exc)})
                coverage = len(output) / len(universe) if universe else 1.0
                result = {
                    "board": board, "date": date, "expected": len(universe),
                    "received": len(output), "missing_count": len(missing),
                    "invalid_count": len(invalid),
                    "unknown_status_count": (
                        None if any(item.get("date") == date for item in universe_errors)
                        else len(unknown_by_board_date[board].get(date, []))
                    ),
                    "status_counts": status_counts[board].get(date, {}),
                    "coverage_pct": round(coverage * 100, 4),
                    "missing_sample": missing[:30], "invalid_sample": invalid[:10],
                }
                date_reports.append(result)
                target = board_dirs[board] / (date + ".csv")
                if (not missing and not invalid
                        and not unknown_by_board_date[board].get(date)
                        and not any(x.get("date") == date for x in universe_errors)):
                    try:
                        persisted = _atomic_write_daily_snapshot(
                            target, output, set(universe), board, date,
                            status_counts[board].get(date, {}),
                        )
                        result["persisted"] = True
                        result["persistence"] = persisted
                    except Exception as exc:
                        result["persisted"] = False
                        result["persistence_error"] = repr(exc)
                        persistence_errors.append({"board": board, "date": date, "error": repr(exc)})
                else:
                    result["persisted"] = False
        report["date_results"] = date_reports
        report["persistence_error_count"] = len(persistence_errors)
        report["persistence_error_sample"] = persistence_errors[:30]
        report["fetch_error_count"] = len(fetch_errors)
        report["fetch_error_sample"] = fetch_errors[:50]
        report["complete_dates"] = sum(1 for item in date_reports if item["persisted"])
        report["incomplete_dates"] = sum(1 for item in date_reports if not item["persisted"])
        report["status"] = (
            "PASS" if not universe_errors and not fetch_errors and not report["incomplete_dates"]
            and not any(codes for dates in unknown_by_board_date.values() for codes in dates.values())
            and not persistence_errors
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
