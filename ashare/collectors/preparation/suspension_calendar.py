"""Date-effective, officially sourced trading-suspension exclusions for staged universes.

This is a curated exchange-announcement registry, not a market-price provider.
Update it when an official resumption/delisting notice changes an effective interval.
"""
from __future__ import annotations

import csv
import json
import os
import tempfile
from datetime import date
from pathlib import Path

BOARDS = ("main_sh", "main_sz", "chinext", "star")
REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_REGISTRY = REPO_ROOT / "data" / "metadata" / "trading_suspensions.csv"


def normalize_code(value: str) -> str:
    raw = str(value or "").strip().lower()
    if not raw:
        return ""
    if raw.startswith(("sh.", "sz.")):
        return raw
    if raw.endswith((".sh", ".sz")):
        digits, suffix = raw.rsplit(".", 1)
        return f"{suffix}.{digits}"
    digits = "".join(ch for ch in raw if ch.isdigit())
    if len(digits) == 6:
        market = "sh" if digits.startswith(("5", "6", "9")) else "sz"
        return f"{market}.{digits}"
    return raw


def load_suspensions(registry_path: str | Path | None = None) -> list[dict]:
    path = Path(registry_path) if registry_path else DEFAULT_REGISTRY
    if not path.is_file():
        raise FileNotFoundError(f"Trading suspension registry is missing: {path}")
    records = []
    with path.open("r", newline="", encoding="utf-8-sig") as stream:
        for row in csv.DictReader(stream):
            code = normalize_code(row.get("code", ""))
            start = str(row.get("effective_from", "")).strip()
            end = str(row.get("effective_to", "")).strip()
            if not code or not start:
                raise ValueError(f"Invalid trading suspension record: {row!r}")
            date.fromisoformat(start)
            if end:
                date.fromisoformat(end)
                if end < start:
                    raise ValueError(f"Suspension interval ends before it starts: {row!r}")
            records.append({
                **row,
                "code": code,
                "effective_from": start,
                "effective_to": end,
            })
    return records


def suspensions_on(trade_date: str, registry_path: str | Path | None = None) -> dict[str, dict]:
    target = date.fromisoformat(trade_date)
    active = {}
    for row in load_suspensions(registry_path):
        start = date.fromisoformat(row["effective_from"])
        end = date.fromisoformat(row["effective_to"]) if row["effective_to"] else None
        if start <= target and (end is None or target <= end):
            active[row["code"]] = row
    return active


def _filter_csv(path: Path, suspended: dict[str, dict]) -> tuple[int, list[dict]]:
    if not path.is_file():
        raise FileNotFoundError(f"Staged universe file is missing: {path}")
    with path.open("r", newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        fields = list(reader.fieldnames or [])
        if "code" not in fields:
            raise ValueError(f"Staged universe has no 'code' column: {path}")
        rows = list(reader)
    kept, excluded = [], []
    for row in rows:
        code = normalize_code(row.get("code", ""))
        record = suspended.get(code)
        if record:
            excluded.append(record)
        else:
            kept.append(row)
    if excluded:
        fd, tmp_name = tempfile.mkstemp(prefix=f".{path.stem}.", suffix=".tmp", dir=path.parent)
        os.close(fd)
        tmp = Path(tmp_name)
        try:
            with tmp.open("w", newline="", encoding="utf-8-sig") as stream:
                writer = csv.DictWriter(stream, fieldnames=fields)
                writer.writeheader()
                writer.writerows(kept)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(tmp, path)
        finally:
            if tmp.exists():
                tmp.unlink()
    return len(kept), excluded


def _read_universe_codes(path: Path) -> list[dict]:
    with path.open("r", newline="", encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))


def filter_staged_universe(
    universe_root: str | Path,
    trade_date: str,
    snapshot_date: str | None = None,
    registry_path: str | Path | None = None,
    preserve_snapshot: bool = False,
) -> dict:
    """Apply official date-effective exclusions to the selected dated universe snapshot."""
    root = Path(universe_root)
    snapshot_date = snapshot_date or trade_date
    snapshot_manifest_path = root / "universe" / "daily" / snapshot_date / "manifest.json"
    if snapshot_manifest_path.is_file():
        existing_manifest = json.loads(snapshot_manifest_path.read_text(encoding="utf-8"))
        existing_filter = existing_manifest.get("suspension_filter")
        if existing_filter and existing_filter.get("trade_date") == trade_date:
            current_manifest = json.loads((root / "universe" / "current_manifest.json").read_text(encoding="utf-8"))
            for board in BOARDS:
                current_file = root / "boards" / board / "universe.csv"
                current_codes = {normalize_code(row.get("code", "")) for row in _read_universe_codes(current_file)}
                if preserve_snapshot:
                    expected = int((current_manifest.get("files") or {}).get(board, {}).get("stock_count", -1))
                    if len(current_codes) != expected:
                        raise RuntimeError(f"Current universe count disagrees with manifest for {board}")
                else:
                    daily_file = root / "universe" / "daily" / snapshot_date / f"{board}.csv"
                    daily_codes = {normalize_code(row.get("code", "")) for row in _read_universe_codes(daily_file)}
                    if daily_codes != current_codes:
                        raise RuntimeError(f"Current and dated universe disagree for {board}")
            output = root / "universe" / "suspension_exclusions.json"
            output.write_text(json.dumps(existing_filter, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            return existing_filter
    suspended = suspensions_on(trade_date, registry_path)
    snapshot_dir = root / "universe" / "daily" / snapshot_date
    excluded_by_board: dict[str, list[dict]] = {}
    counts_after: dict[str, int] = {}
    for board in BOARDS:
        daily_file = snapshot_dir / f"{board}.csv"
        current_file = root / "boards" / board / "universe.csv"
        if preserve_snapshot:
            current_count, current_excluded = _filter_csv(current_file, suspended)
            daily_excluded = []
            daily_count = current_count
            daily_codes = None
            current_codes = {
                normalize_code(row.get("code", ""))
                for row in _read_universe_codes(current_file)
            }
        else:
            daily_count, daily_excluded = _filter_csv(daily_file, suspended)
            current_count, current_excluded = _filter_csv(current_file, suspended)
            daily_codes = {
                normalize_code(row.get("code", ""))
                for row in _read_universe_codes(daily_file)
            }
            current_codes = {
                normalize_code(row.get("code", ""))
                for row in _read_universe_codes(current_file)
            }
        if not preserve_snapshot and (daily_count != current_count or daily_codes != current_codes):
            raise RuntimeError(
                f"Staged universe files disagree after suspension filtering for {board}: "
                f"daily_count={daily_count}, current_count={current_count}, "
                f"daily_only={sorted(daily_codes - current_codes)}, "
                f"current_only={sorted(current_codes - daily_codes)}"
            )
        # Deduplicate by code because both files represent the same board universe.
        unique = {item["code"]: item for item in daily_excluded + current_excluded}
        excluded_by_board[board] = list(unique.values())
        counts_after[board] = daily_count

    exclusions = {
        "trade_date": trade_date,
        "snapshot_date": snapshot_date,
        "registry": str(Path(registry_path) if registry_path else DEFAULT_REGISTRY),
        "excluded_count": sum(len(items) for items in excluded_by_board.values()),
        "excluded_by_board": {
            board: [
                {
                    "code": item["code"],
                    "effective_from": item["effective_from"],
                    "effective_to": item["effective_to"],
                    "reason": item.get("reason", ""),
                    "source_title": item.get("source_title", ""),
                    "source_url": item.get("source_url", ""),
                }
                for item in items
            ]
            for board, items in excluded_by_board.items()
        },
        "board_counts_after_filter": counts_after,
    }
    snapshot_manifest = snapshot_dir / "manifest.json"
    if snapshot_manifest.is_file() and not preserve_snapshot:
        manifest = json.loads(snapshot_manifest.read_text(encoding="utf-8"))
        manifest["suspension_filter"] = exclusions
        files = manifest.setdefault("files", {})
        for board in BOARDS:
            if board in files:
                files[board]["stock_count"] = counts_after[board]
        snapshot_manifest.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    current_manifest = root / "universe" / "current_manifest.json"
    if current_manifest.is_file():
        manifest = json.loads(current_manifest.read_text(encoding="utf-8"))
        manifest["suspension_filter"] = exclusions
        files = manifest.setdefault("files", {})
        for board in BOARDS:
            if board in files:
                files[board]["stock_count"] = counts_after[board]
        current_manifest.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    output = root / "universe" / "suspension_exclusions.json"
    output.write_text(json.dumps(exclusions, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return exclusions
