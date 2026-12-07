"""Shared run preparation and source lineage for isolated research experiments."""
from __future__ import annotations
import hashlib
from pathlib import Path
from typing import Any, Mapping, Sequence

from ashare.research.datasets.manifest import build_dataset_manifest
from ashare.research.diagnostics.data_quality import inspect_daily_records
from ashare.research.diagnostics.readiness import assess_readiness


def fingerprint_source_files(files_by_board: Mapping[str, Mapping[str, str | Path]]) -> dict[str, str]:
    """Hash the exact read-only daily CSV inputs used by a research run.

    The digest includes board, session filename, byte length and per-file SHA256.
    It deliberately records content identity rather than a mutable path or "current" label.
    """
    if not files_by_board:
        raise ValueError("source file mapping is required")
    combined = hashlib.sha256()
    total = 0
    result: dict[str, str] = {}
    for board, files in sorted(files_by_board.items()):
        if not files:
            raise ValueError(f"no source files supplied for board {board}")
        board_digest = hashlib.sha256()
        for session, source_path in sorted(files.items()):
            path = Path(source_path)
            if not path.is_file():
                raise FileNotFoundError(path)
            file_digest = hashlib.sha256()
            size = 0
            with path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    size += len(chunk)
                    file_digest.update(chunk)
            record = f"{session}\\0{size}\\0{file_digest.hexdigest()}\\n".encode("utf-8")
            board_digest.update(record)
            combined.update(f"{board}\\0".encode("utf-8"))
            combined.update(record)
            total += 1
        result[f"daily_source_files_{board}_sha256"] = board_digest.hexdigest()
    result["daily_source_files_sha256"] = combined.hexdigest()
    result["daily_source_file_count"] = str(total)
    return result


def prepare_dataset(*, dataset_id: str, board_records: Mapping[str, Sequence[Mapping[str, Any]]],
                    source_versions: Mapping[str, str], start_date: str, end_date: str,
                    data_families: Sequence[str] = ("daily_bars",),
                    point_in_time_policy: str = "signal-date-only") -> dict[str, Any]:
    if not board_records:
        raise ValueError("at least one board dataset is required")
    if not start_date or not end_date or start_date > end_date:
        raise ValueError("valid ordered dataset dates are required")
    diagnostics = []
    coverage = {}
    for board, records in sorted(board_records.items()):
        report = inspect_daily_records(records)
        diagnostics.append({"board": board, **report})
        coverage[board] = {
            "record_count": report["record_count"],
            "stock_count": report["stock_count"],
            "date_min": report["date_min"],
            "date_max": report["date_max"],
        }
    readiness = assess_readiness(
        diagnostics, required_boards=sorted(board_records), minimum_records=1
    )
    manifest = build_dataset_manifest(
        dataset_id=dataset_id, source_versions=source_versions,
        boards=sorted(board_records), start_date=start_date, end_date=end_date,
        data_families=data_families, point_in_time_policy=point_in_time_policy,
        coverage=coverage,
    )
    return {
        "manifest": manifest,
        "manifest_sha256": manifest.sha256(),
        "diagnostics": diagnostics,
        "readiness": readiness,
    }
