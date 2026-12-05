"""Shared file-writing primitives for report artifacts.

Business callers retain ownership of paths, filenames, schemas and report
content. These helpers only preserve common serialization behavior.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path
from collections.abc import Mapping, Sequence
from typing import Any


def write_csv_rows(path: Path, rows: Sequence[Mapping[str, Any]]) -> None:
    """Write legacy research CSV rows with ordered union fields and empty marker."""
    if not rows:
        path.write_text("no_data\n", encoding="utf-8")
        return
    fields: list[str] = []
    for row in rows:
        for key in row:
            if key not in fields:
                fields.append(key)
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def write_json_report(path: Path, report: Any) -> None:
    """Write a UTF-8, non-ASCII-preserving, two-space-indented JSON report."""
    path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
