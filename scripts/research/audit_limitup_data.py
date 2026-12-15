"""Read-only R0 inventory and quality audit for the limit-up relaunch study.

The script never repairs or writes source data. It writes one JSON report only beneath
ASHARE_RESEARCH_ROOT (or an explicit --output-root).
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import re
from collections import Counter
from datetime import date, datetime
from pathlib import Path
from typing import Any

BOARDS = ("main_sh", "main_sz")
REQUIRED = ("date", "code", "open", "high", "low", "close", "volume")
STATE_TOKENS = ("universe", "listing", "delist", "status", "suspension", "corporate", "security", "instrument")
MINUTE_TOKENS = ("minute", "intraday", "1min", "5min", "1m", "5m")


def _date(value: Any) -> date | None:
    raw = str(value or "").strip()[:10]
    try:
        return date.fromisoformat(raw)
    except ValueError:
        return None


def _num(value: Any) -> float | None:
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (TypeError, ValueError):
        return None


def audit_daily_board(root: Path, board: str) -> dict[str, Any]:
    folder = root / "boards" / board / "daily"
    files = sorted(folder.glob("*.csv")) if folder.is_dir() else []
    result: dict[str, Any] = {
        "board": board, "directory": str(folder), "directory_exists": folder.is_dir(),
        "file_count": len(files), "row_count": 0, "unique_codes": 0,
        "unique_dates": 0, "date_min": None, "date_max": None,
        "missing_required_columns": {}, "optional_columns": [],
        "quality": {"blank_code_or_date": 0, "invalid_dates": 0, "invalid_numeric": Counter(),
                    "invalid_ohlc": 0, "negative_volume": 0, "duplicate_code_date_within_file": 0,
                    "filename_date_mismatch": 0},
        "status_columns": [], "negative_volume_samples": [], "errors": [],
    }
    codes: set[str] = set()
    dates: set[str] = set()
    all_columns: set[str] = set()
    for path in files:
        try:
            with path.open("r", encoding="utf-8-sig", newline="") as stream:
                reader = csv.DictReader(stream)
                columns = set(reader.fieldnames or [])
                all_columns.update(columns)
                missing = sorted(set(REQUIRED) - columns)
                if missing:
                    result["missing_required_columns"][path.name] = missing
                    continue
                seen: set[tuple[str, str]] = set()
                filename_day = _date(path.stem)
                for row in reader:
                    result["row_count"] += 1
                    code = str(row.get("code") or "").strip()
                    raw_day = str(row.get("date") or "").strip()[:10]
                    parsed_day = _date(raw_day)
                    if not code or not raw_day:
                        result["quality"]["blank_code_or_date"] += 1
                    if parsed_day is None:
                        result["quality"]["invalid_dates"] += 1
                    else:
                        dates.add(parsed_day.isoformat())
                        if filename_day and filename_day != parsed_day:
                            result["quality"]["filename_date_mismatch"] += 1
                    if code:
                        codes.add(code)
                    key = (code, raw_day)
                    if code and raw_day and key in seen:
                        result["quality"]["duplicate_code_date_within_file"] += 1
                    seen.add(key)
                    values = {name: _num(row.get(name)) for name in ("open", "high", "low", "close", "volume")}
                    for name, value in values.items():
                        if value is None:
                            result["quality"]["invalid_numeric"][name] += 1
                    if values["volume"] is not None and values["volume"] < 0:
                        result["quality"]["negative_volume"] += 1
                        if len(result["negative_volume_samples"]) < 10:
                            result["negative_volume_samples"].append({
                                "date": raw_day, "code": code, "name": row.get("name"),
                                "open": row.get("open"), "high": row.get("high"),
                                "low": row.get("low"), "close": row.get("close"),
                                "volume": row.get("volume"), "amount": row.get("amount"),
                                "tradestatus": row.get("tradestatus"),
                            })
                    if all(values[name] is not None for name in ("open", "high", "low", "close")):
                        op, hi, lo, cl = (values[name] for name in ("open", "high", "low", "close"))
                        if hi < max(op, cl, lo) or lo > min(op, cl, hi):
                            result["quality"]["invalid_ohlc"] += 1
        except Exception as exc:
            result["errors"].append({"file": path.name, "error": f"{type(exc).__name__}: {exc}"})
    result["unique_codes"] = len(codes)
    result["unique_dates"] = len(dates)
    result["date_min"] = min(dates) if dates else None
    result["date_max"] = max(dates) if dates else None
    result["optional_columns"] = sorted(all_columns - set(REQUIRED))
    result["status_columns"] = sorted(
        column for column in all_columns
        if any(token in column.lower() for token in ("st", "status", "list", "delist", "suspend", "name"))
    )
    result["quality"]["invalid_numeric"] = dict(sorted(result["quality"]["invalid_numeric"].items()))
    result["read_only"] = True
    result["rows_modified"] = 0
    return result


def discover_auxiliary_assets(root: Path) -> dict[str, Any]:
    state_files: list[str] = []
    minute_dirs: list[dict[str, Any]] = []
    walk_errors: list[str] = []
    for current, dirs, files in os.walk(root):
        current_path = Path(current)
        depth = len(current_path.relative_to(root).parts)
        dirs[:] = [d for d in dirs if d not in {".git", "__pycache__", "daily"} and depth < 7]
        for name in files:
            lower = name.lower()
            if lower.endswith((".csv", ".json", ".parquet", ".feather")) and any(t in lower for t in STATE_TOKENS):
                state_files.append(str(current_path / name))
        if current_path != root and any(t in current_path.name.lower() for t in MINUTE_TOKENS):
            try:
                nested_files = []
                nested_dirs = []
                for nested_root, nested_names, nested_names_files in os.walk(current_path):
                    nested_dirs.extend(str(Path(nested_root) / name) for name in nested_names)
                    nested_files.extend(str(Path(nested_root) / name) for name in nested_names_files)
                minute_dirs.append({
                    "path": str(current_path),
                    "direct_file_count": sum(1 for p in current_path.iterdir() if p.is_file()),
                    "recursive_file_count": len(nested_files),
                    "subdirectory_count": len(nested_dirs),
                    "sample_files": sorted(nested_files)[:5],
                })
            except OSError as exc:
                walk_errors.append(f"{current_path}: {exc}")
    universe_files = []
    for board in BOARDS:
        p = root / "boards" / board / "universe.csv"
        if p.is_file():
            universe_files.append(str(p))
    return {
        "historical_state_candidate_files": sorted(set(state_files)),
        "current_universe_files": universe_files,
        "minute_data_candidate_directories": sorted(minute_dirs, key=lambda x: x["path"]),
        "scan_errors": walk_errors,
    }


def run_audit(data_root: Path) -> dict[str, Any]:
    boards = {board: audit_daily_board(data_root, board) for board in BOARDS}
    auxiliary = discover_auxiliary_assets(data_root)
    daily_ready = all(
        item["directory_exists"] and item["file_count"] > 0 and not item["missing_required_columns"] and not item["errors"]
        for item in boards.values()
    )
    return {
        "schema_version": 1,
        "study_id": "limitup-consolidation-relaunch",
        "audit_type": "R0_READ_ONLY_DATA_INVENTORY",
        "source_data_root": str(data_root),
        "source_mutated": False,
        "daily_bars": boards,
        "auxiliary_assets": auxiliary,
        "data_root_top_level_entries": sorted([{"name": p.name, "is_dir": p.is_dir()} for p in data_root.iterdir()], key=lambda item: item["name"]),
        "readiness": {
            "daily_bars_present_for_both_main_boards": daily_ready,
            "minute_data_candidates_found": bool(auxiliary["minute_data_candidate_directories"]),
            "current_universe_files_found": len(auxiliary["current_universe_files"]),
            "historical_state_candidates_found": len(auxiliary["historical_state_candidate_files"]),
            "intraday_models_verified": False,
            "historical_universe_integrity_verified": False,
            "delisted_and_historical_st_status_verified": False,
            "overall": "REVIEW_REQUIRED",
        },
        "limitations": [
            "File presence and OHLCV quality do not prove historical point-in-time universe membership.",
            "Candidate minute directories require schema, date coverage, adjustment and timestamp semantics validation.",
            "Historical ST/delisting/suspension/corporate-action fields require source and effective-date verification.",
            "No data is downloaded, repaired, moved, or overwritten by this audit.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-root", default=os.getenv("ASHARE_DATA_ROOT", ""))
    parser.add_argument("--output-root", default=os.getenv("ASHARE_RESEARCH_ROOT", ""))
    parser.add_argument("--run-id", default=os.getenv("ASHARE_RUN_ID", "local"))
    args = parser.parse_args()
    if not args.data_root:
        raise SystemExit("ASHARE_DATA_ROOT or --data-root is required")
    source = Path(args.data_root).resolve()
    if not source.is_dir():
        raise SystemExit(f"source data root does not exist: {source}")
    if not args.output_root:
        raise SystemExit("ASHARE_RESEARCH_ROOT or --output-root is required")
    output_root = Path(args.output_root).resolve()
    output_dir = output_root / "r0-data-audit" / re.sub(r"[^A-Za-z0-9_.-]", "_", args.run_id)
    output_dir.mkdir(parents=True, exist_ok=False)
    report = run_audit(source)
    report["output_dir"] = str(output_dir)
    report["run_id"] = args.run_id
    report_path = output_dir / "data-readiness.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"report": str(report_path), "readiness": report["readiness"],
                      "daily_bars": {k: {"files": v["file_count"], "rows": v["row_count"],
                                         "date_min": v["date_min"], "date_max": v["date_max"]}
                                     for k, v in report["daily_bars"].items()}},
                     ensure_ascii=False, indent=2))
    detail = {
        "daily_bars": {
            board: {
                "file_count": item["file_count"],
                "row_count": item["row_count"],
                "unique_codes": item["unique_codes"],
                "unique_dates": item["unique_dates"],
                "date_min": item["date_min"],
                "date_max": item["date_max"],
                "optional_columns": item["optional_columns"],
                "status_columns": item["status_columns"],
                "quality": item["quality"],
                "negative_volume_samples": item["negative_volume_samples"],
                "missing_required_columns": item["missing_required_columns"],
                "errors": item["errors"],
            }
            for board, item in report["daily_bars"].items()
        },
        "auxiliary_assets": report["auxiliary_assets"],
        "data_root_top_level_entries": report["data_root_top_level_entries"],
    }
    print("R0_DETAIL_BEGIN")
    print(json.dumps(detail, ensure_ascii=False, indent=2))
    print("R0_DETAIL_END")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
