"""Read-only path resolution and version selection for Sina market snapshots."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from ashare.storage.paths import data_root

VALID_SNAPSHOT_VERSIONS = ("0926", "1030", "1045", "1440", "1530")


def _latest_membership_snapshot(base: Path):
    root = base / "members" / "snapshots"
    if not root.is_dir():
        return None, None, {}
    candidates = [
        path for path in root.iterdir()
        if path.is_dir() and (path / "manifest.json").is_file()
        and (path / "sector_master.csv").is_file()
        and (path / "members.csv").is_file()
    ]
    if not candidates:
        return None, None, {}
    selected = sorted(candidates, key=lambda path: path.name)[-1]
    manifest = json.loads((selected / "manifest.json").read_text(encoding="utf-8"))
    return selected / "sector_master.csv", selected / "members.csv", manifest


def resolve_market_context_files(
    trade_date: str,
    snapshot_version: str,
    *,
    context_root: Path | None = None,
) -> dict:
    """Resolve exact requested date/version and latest completed membership snapshot.

    No silent fallback to another intraday snapshot is allowed. Previous daily
    context is the latest same-version snapshot strictly earlier than trade_date.
    """
    if snapshot_version not in VALID_SNAPSHOT_VERSIONS:
        raise ValueError(f"snapshot_version must be one of {VALID_SNAPSHOT_VERSIONS}")
    base = Path(context_root) if context_root is not None else (
        data_root() / "market_context" / "sina_sectors"
    )
    master, members, manifest = _latest_membership_snapshot(base)
    daily = base / "daily" / f"{trade_date}_{snapshot_version}.csv"
    previous = sorted(
        path for path in (base / "daily").glob(f"*_{snapshot_version}.csv")
        if len(path.stem) >= 13 and path.stem[:10] < trade_date
    )
    return {
        "root": base,
        "sector_master": master,
        "members": members,
        "membership_manifest": manifest,
        "sector_daily": daily,
        "previous_sector_daily": previous[-1] if previous else None,
        "trade_date": trade_date,
        "snapshot_version": snapshot_version,
        "membership_policy": "latest-completed-snapshot",
        "daily_policy": "exact-date-and-version-no-fallback",
    }


def read_market_context_csv(path: Path) -> pd.DataFrame:
    if not path.is_file():
        raise FileNotFoundError(str(path))
    return pd.read_csv(
        path, dtype={"sector_code": str, "stock_code": str},
        encoding="utf-8-sig",
    )
