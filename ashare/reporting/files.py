"""Shared file-writing primitives for report artifacts.

Business callers retain ownership of paths, filenames, schemas and report
content. These helpers only preserve common serialization behavior.
"""
from __future__ import annotations

import csv
import json
from datetime import date, datetime
from pathlib import Path
from collections.abc import Mapping, Sequence
from typing import Any


def write_csv_rows(
    path: Path,
    rows: Sequence[Mapping[str, Any]],
    *,
    exclude_nested: bool = False,
    list_delimiter: str | None = None,
    empty_rows: Sequence[Mapping[str, Any]] | None = None,
    empty_fields: Sequence[str] | None = None,
) -> None:
    """Write CSV while retaining each caller's legacy field/list/empty rules.

    Defaults preserve replay/optimizer behavior: ordered union fields, UTF-8
    BOM, and a plain no_data marker for an empty result.
    """
    output_rows = list(rows)
    if not output_rows:
        if empty_rows is not None:
            output_rows = list(empty_rows)
        elif empty_fields is None:
            path.write_text("no_data\n", encoding="utf-8")
            return
    fields: list[str] = list(empty_fields or []) if not output_rows else []
    for row in output_rows:
        for key, value in row.items():
            if exclude_nested and isinstance(value, (dict, list)):
                continue
            if key not in fields:
                fields.append(key)
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in output_rows:
            normalized = {}
            for key, value in row.items():
                if key not in fields:
                    continue
                if list_delimiter is not None and isinstance(value, list):
                    value = list_delimiter.join(map(str, value))
                normalized[key] = value
            writer.writerow(normalized)

def _json_default(value: Any) -> Any:
    """Normalize common date/path and third-party scalar values for JSON."""
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, Path):
        return str(value)
    item = getattr(value, "item", None)
    if callable(item):
        normalized = item()
        if normalized is not value:
            return normalized
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


def write_json_report(path: Path, report: Any) -> None:
    """Write a UTF-8, non-ASCII-preserving, two-space-indented JSON report."""
    path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2, default=_json_default),
        encoding="utf-8",
    )
