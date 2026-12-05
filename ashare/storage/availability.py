"""Append-only provenance for when daily bars became available to this system."""
from __future__ import annotations

import csv
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable, Mapping

BJ = timezone(timedelta(hours=8))
FIELDS = ("trade_date", "code", "board", "available_at", "source", "collection_id")


def write_daily_availability_manifest(
    board: str,
    rows: Iterable[Mapping],
    *,
    data_dir: Path,
    available_at: str | None = None,
    collection_id: str | None = None,
) -> dict:
    """Persist an immutable per-collection availability manifest; never rewrite bars."""
    if board not in {"main_sh", "main_sz", "star", "chinext"}:
        raise ValueError(f"Unsupported board: {board}")
    stamp = available_at or datetime.now(BJ).isoformat()
    parsed = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("available_at must be timezone-aware")
    run_id = re.sub(r"[^A-Za-z0-9_.-]", "_", collection_id or "local")
    token = parsed.astimezone(BJ).strftime("%Y%m%dT%H%M%S%f")
    path = Path(data_dir) / "boards" / board / "availability" / f"collection_{token}_{run_id}.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    output = []
    seen = set()
    for row in rows:
        date = str(row.get("date", row.get("trade_date", ""))).strip()
        code = str(row.get("code", "")).strip().split(".")[0].zfill(6)
        if not date or not code or (date, code) in seen:
            continue
        seen.add((date, code))
        output.append({
            "trade_date": date, "code": code, "board": board,
            "available_at": parsed.astimezone(BJ).isoformat(),
            "source": "baostock_daily_collector",
            "collection_id": run_id,
        })
    if not output:
        return {"path": None, "rows": 0, "available_at": parsed.astimezone(BJ).isoformat()}
    with path.open("x", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(output)
    return {"path": str(path), "rows": len(output), "available_at": parsed.astimezone(BJ).isoformat()}
