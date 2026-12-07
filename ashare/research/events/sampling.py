"""Deterministic, point-in-time event cohorts."""
from __future__ import annotations
import hashlib, json
from collections import defaultdict
from typing import Any, Iterable, Mapping

def event_key(row: Mapping[str, Any]) -> str:
    required = (str(row.get("date", row.get("signal_date", ""))), str(row.get("board", "")), str(row.get("code", "")), str(row.get("event_type", "daily_signal")))
    if not all(required[:3]): raise ValueError("event date, board and code are required")
    return hashlib.sha256("|".join(required).encode("utf-8")).hexdigest()

def build_event_cohorts(rows: Iterable[Mapping[str, Any]], *, event_type: str = "daily_signal") -> dict[str, Any]:
    groups = defaultdict(list); seen = set(); output = []
    for source in rows:
        row = dict(source); row.setdefault("event_type", event_type)
        key = event_key(row)
        if key in seen: raise ValueError(f"duplicate event identity: {key}")
        seen.add(key); row["event_id"] = key
        signal_date = str(row.get("signal_date", row.get("date")))
        row["signal_date"] = signal_date
        groups[signal_date].append(row); output.append(row)
    output.sort(key=lambda x: (x["signal_date"], str(x.get("board","")), str(x.get("code","")), x["event_id"]))
    return {"event_count": len(output), "event_type": event_type, "by_signal_date": {d: len(v) for d,v in sorted(groups.items())}, "events": output}
