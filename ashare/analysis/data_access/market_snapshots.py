"""Read-only path resolution and version selection for Sina market snapshots."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd

from ashare.storage.paths import data_root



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
    if not snapshot_version or not str(snapshot_version).replace("_", "").replace("-", "").isalnum():
        raise ValueError("snapshot_version must be a non-empty collection identifier")
    base = Path(context_root) if context_root is not None else (
        data_root() / "market_context" / "sina_sectors"
    )
    master, members, manifest = _latest_membership_snapshot(base)
    daily = base / "daily" / f"{trade_date}_{snapshot_version}.csv"
    if str(snapshot_version).startswith("live_"):
        def seconds_from_version(version):
            live = re.fullmatch(r"live_(\\d{12})", str(version))
            if live:
                value = live.group(1)[:6]
                return int(value[:2]) * 3600 + int(value[2:4]) * 60 + int(value[4:6])
            if re.fullmatch(r"\\d{4}", str(version)):
                return int(version[:2]) * 3600 + int(version[2:]) * 60
            return None

        current_seconds = seconds_from_version(snapshot_version)
        candidates = []
        for path in (base / "daily").glob("*.csv"):
            if len(path.stem) < 16 or path.stem[:10] >= trade_date or path.stem[10:11] != "_":
                continue
            previous_seconds = seconds_from_version(path.stem[11:])
            if previous_seconds is not None:
                candidates.append((path.stem[:10], abs(previous_seconds - current_seconds), path))
        if candidates:
            latest_previous_date = max(item[0] for item in candidates)
            previous = [min(
                (item for item in candidates if item[0] == latest_previous_date),
                key=lambda item: item[1],
            )[2]]
        else:
            previous = []
        previous_policy = "nearest-time-of-day-on-latest-prior-date"
    else:
        previous = sorted(
            path for path in (base / "daily").glob(f"*_{snapshot_version}.csv")
            if len(path.stem) >= 13 and path.stem[:10] < trade_date
        )
        previous_policy = "same-version-latest-prior-date"
    return {
        "root": base,
        "sector_master": master,
        "members": members,
        "membership_manifest": manifest,
        "sector_daily": daily,
        "previous_sector_daily": previous[-1] if previous else None,
        "previous_sector_daily_policy": previous_policy,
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
