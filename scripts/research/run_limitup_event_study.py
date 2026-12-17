"""Build a provisional T0-T5 event library from already-persisted main-board daily bars."""
from __future__ import annotations

import csv
import hashlib
import json
import os
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ashare.research.datasets.manifest import build_dataset_manifest
from ashare.research.events.limitup_relaunch import (
    build_limitup_relaunch_events,
    summarize_limitup_relaunch_events,
)

BOARDS = ("main_sh", "main_sz")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_existing_daily_data(data_root: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    records: list[dict[str, Any]] = []
    input_files: list[dict[str, str]] = []
    board_summary: dict[str, Any] = {}
    global_dates: set[str] = set()
    for board in BOARDS:
        folder = data_root / "boards" / board / "daily"
        files = sorted(folder.glob("*.csv")) if folder.is_dir() else []
        if not files:
            raise FileNotFoundError(f"No existing daily CSV files for {board}: {folder}")
        board_rows = 0
        board_codes: set[str] = set()
        tradestatus = Counter()
        negative_sentinel_rows = 0
        columns_seen: set[str] = set()
        for path in files:
            with path.open("r", encoding="utf-8-sig", newline="") as stream:
                reader = csv.DictReader(stream)
                columns_seen.update(reader.fieldnames or [])
                for row in reader:
                    day = str(row.get("date") or "")[:10]
                    code = str(row.get("code") or "").strip()
                    if not day or not code:
                        continue
                    normalized = {**row, "board": board, "date": day, "code": code}
                    records.append(normalized)
                    board_rows += 1
                    board_codes.add(code)
                    global_dates.add(day)
                    status = str(row.get("tradestatus") or "")
                    tradestatus[status] += 1
                    if status == "-1" and all(
                        str(row.get(field) or "").strip() == "-1"
                        for field in ("open", "high", "low", "close", "volume", "amount", "tradestatus")
                    ):
                        negative_sentinel_rows += 1
            input_files.append({"path": str(path), "sha256": sha256_file(path)})
        board_summary[board] = {
            "daily_file_count": len(files),
            "row_count": board_rows,
            "unique_code_count": len(board_codes),
            "tradestatus_counts": dict(sorted(tradestatus.items())),
            "negative_all_minus_one_sentinel_rows": negative_sentinel_rows,
            "columns": sorted(columns_seen),
            "date_min": min(str(path.stem) for path in files),
            "date_max": max(str(path.stem) for path in files),
        }
    return records, {
        "row_count": len(records),
        "calendar_date_count": len(global_dates),
        "date_min": min(global_dates) if global_dates else None,
        "date_max": max(global_dates) if global_dates else None,
        "boards": board_summary,
        "input_files": input_files,
    }


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if rows:
        fields = sorted({key for row in rows for key in row})
    else:
        fields = ["event_id", "event_date", "board", "code", "setup_status"]
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    data_root = Path(os.getenv("ASHARE_DATA_ROOT", "")).resolve()
    research_root = Path(os.getenv("ASHARE_RESEARCH_ROOT", "")).resolve()
    run_id = os.getenv("ASHARE_RUN_ID") or os.getenv("GITHUB_RUN_ID") or "local"
    code_sha = os.getenv("GITHUB_SHA", "")
    if not data_root.is_dir():
        raise SystemExit(f"ASHARE_DATA_ROOT is missing: {data_root}")
    if not str(research_root) or not research_root.is_dir():
        raise SystemExit(f"ASHARE_RESEARCH_ROOT is missing: {research_root}")

    records, coverage = load_existing_daily_data(data_root)
    built = build_limitup_relaunch_events(records)
    summary = summarize_limitup_relaunch_events(built)
    summary.update({
        "study_status": "EXPLORATORY_PROVISIONAL",
        "date_min": coverage["date_min"],
        "date_max": coverage["date_max"],
        "calendar_date_count": coverage["calendar_date_count"],
        "source_row_count": coverage["row_count"],
        "source_versions_verified": False,
        "historical_st_status_verified": False,
        "historical_delisted_universe_verified": False,
        "corporate_actions_verified": False,
        "price_limit_reference_verified": False,
        "performance_claims_allowed": False,
        "entry_models_executable": False,
        "limitations": [
            "Only the existing 2026-06-01 through 2026-12-14 daily-bar window is used.",
            "The source CSV provenance differs from the current Tencent collector output schema and remains unverified.",
            "No point-in-time ST/listing/delisting reference or corporate-action adjustment factor has been verified.",
            "Previous close is derived from the previous valid close; ex-rights/ex-dividend sessions may be misclassified.",
            "First five valid stock sessions are excluded from limit-up detection as a conservative listing-window guard.",
            "Forward labels are descriptive and do not represent executable fills at any intraday entry time.",
        ],
    })

    manifest = build_dataset_manifest(
        dataset_id=f"limitup-relaunch-daily-provisional-{run_id}",
        source_versions={
            "daily_csv_provenance": "UNVERIFIED_LEGACY_SCHEMA",
            "code_sha": code_sha or "unknown",
            "schema": "date,code,name,open,high,low,close,volume,amount,tradestatus",
        },
        boards=BOARDS,
        start_date=coverage["date_min"] or "",
        end_date=coverage["date_max"] or "",
        data_families=("daily_ohlcv", "security_name", "tradestatus"),
        point_in_time_policy=(
            "T0/T1/T2 features use only records available through T2; forward labels are stored separately. "
            "Previous close is derived from the previous valid close. Historical ST/listing/delisting and "
            "corporate-action adjustment status are not verified; all event outcomes are provisional."
        ),
        coverage={
            "daily": coverage["boards"],
            "row_count": coverage["row_count"],
            "calendar_date_count": coverage["calendar_date_count"],
            "source_file_hashes": coverage["input_files"],
            "historical_state_status": "UNVERIFIED",
        },
        exclusions=(
            "tradestatus=-1 / all-minus-one sentinel rows",
            "tradestatus=0 suspended rows",
            "invalid/non-positive OHLCV rows",
            "first five valid stock sessions excluded from limit-up detection",
        ),
        created_at=datetime.now(timezone.utc).isoformat(),
    )
    safe_run_id = re.sub(r"[^A-Za-z0-9_.-]", "_", str(run_id))
    output_dir = research_root / "r1-event-study" / safe_run_id
    output_dir.mkdir(parents=True, exist_ok=False)

    write_csv(output_dir / "event_candidates.csv", built["events"])
    (output_dir / "event_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (output_dir / "event_exclusions.json").write_text(
        json.dumps(built["exclusions"], ensure_ascii=False, indent=2), encoding="utf-8"
    )
    manifest_payload = manifest.payload()
    manifest_payload["manifest_sha256"] = manifest.sha256()
    (output_dir / "dataset_manifest.json").write_text(
        json.dumps(manifest_payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    run_manifest = {
        "study_id": "limitup-consolidation-relaunch",
        "phase": "R1_EVENT_SAMPLE_BUILD",
        "status": "COMPLETED_EXPLORATORY",
        "run_id": run_id,
        "code_sha": code_sha,
        "dataset_manifest_sha256": manifest.sha256(),
        "event_count": built["event_count"],
        "source_row_count": built["source_row_count"],
        "source_mutated": False,
        "output_dir": str(output_dir),
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    (output_dir / "run_manifest.json").write_text(
        json.dumps(run_manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps({
        "output_dir": str(output_dir),
        "run_manifest": run_manifest,
        "summary": summary,
        "exclusions": built["exclusions"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
