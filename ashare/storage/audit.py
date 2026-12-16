"""Append-only local audit records with optional COS replication."""
from __future__ import annotations
import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from .cos import TencentCosStore

def record_audit_event(event_type: str, *, details: dict[str, Any] | None = None,
                       local_root: str | Path | None = None,
                       cos_store: TencentCosStore | None = None) -> dict[str, Any]:
    if not event_type or not event_type.strip():
        raise ValueError("event_type must be non-empty")
    now, event_id = datetime.now(timezone.utc), uuid.uuid4().hex
    event = {"schema_version": 1, "event_id": event_id, "event_type": event_type.strip(),
             "timestamp_utc": now.isoformat(), "details": details or {}}
    root = Path(local_root) if local_root is not None else Path(
        os.getenv("ASHARE_AUDIT_ROOT", "/var/lib/ashare-cloud-assets/runtime/diagnostics/audit"))
    local_file = root / now.strftime("%Y") / now.strftime("%m") / f"{now:%Y%m%d}.jsonl"
    local_file.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(event, ensure_ascii=False, sort_keys=True, default=str)
    with local_file.open("a", encoding="utf-8") as stream:
        stream.write(line + "\n")
        stream.flush()
        os.fsync(stream.fileno())
    event["local_path"] = str(local_file)
    if cos_store is None and os.getenv("ASHARE_AUDIT_COS_ENABLED", "false").strip().lower() in {"1", "true", "yes", "on"}:
        cos_store = TencentCosStore()
    if cos_store is not None:
        key = f"audit/events/{now:%Y/%m/%d}/{event_id}.json"
        event["cos"] = cos_store.put_bytes((line + "\n").encode("utf-8"), key,
                                            content_type="application/x-ndjson")
    return event
