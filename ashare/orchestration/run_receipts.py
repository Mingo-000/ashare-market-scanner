"""Run-scoped collection receipts for binding persisted inputs to one Actions attempt."""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ashare.storage.paths import results_root


def current_run_identity() -> dict[str, str]:
    run_id = str(os.getenv("ASHARE_RUN_ID") or os.getenv("GITHUB_RUN_ID") or "local")
    attempt = str(os.getenv("ASHARE_RUN_ATTEMPT") or os.getenv("GITHUB_RUN_ATTEMPT") or "1")
    commit_sha = str(os.getenv("ASHARE_GITHUB_SHA") or os.getenv("GITHUB_SHA") or "unknown")
    return {"run_id": run_id, "run_attempt": attempt, "commit_sha": commit_sha}


def _receipt_path(workflow: str, trade_date: str, component: str) -> Path:
    for label, value in (("workflow", workflow), ("trade_date", trade_date), ("component", component)):
        if not value or value in {".", ".."} or "/" in value or "\\" in value:
            raise ValueError(f"Invalid receipt {label}: {value!r}")
    return results_root("collection-receipts") / workflow / trade_date / f"{component}.json"


def record_collection_receipt(
    workflow: str,
    trade_date: str,
    component: str,
    status: str,
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Atomically write one component receipt under this workflow run and attempt."""
    identity = current_run_identity()
    path = _receipt_path(workflow, trade_date, component)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        **identity,
        "workflow": workflow,
        "trade_date": trade_date,
        "component": component,
        "status": str(status or "UNKNOWN").upper(),
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "details": details or {},
    }
    fd, temp_name = tempfile.mkstemp(prefix=f".{component}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2, default=str)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, path)
    finally:
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass
    payload["receipt_path"] = str(path)
    return payload


def verify_collection_receipt(
    workflow: str,
    trade_date: str,
    component: str,
) -> dict[str, Any]:
    """Verify exact Run ID, Run Attempt and source commit; never accept date-only matches."""
    path = _receipt_path(workflow, trade_date, component)
    if not path.is_file():
        return {"verification_status": "MISSING_RECEIPT", "status": "FAIL", "receipt_path": str(path)}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {"verification_status": "INVALID_RECEIPT", "status": "FAIL",
                "receipt_path": str(path), "error": repr(exc)}
    for field, expected_value in (("workflow", workflow), ("trade_date", trade_date), ("component", component)):
        if str(payload.get(field, "")) != expected_value:
            return {"verification_status": "RECEIPT_SCOPE_MISMATCH", "status": "FAIL",
                    "receipt_path": str(path), "receipt": payload, "mismatched_field": field}
    expected = current_run_identity()
    for field, mismatch in (
        ("run_id", "RUN_ID_MISMATCH"),
        ("run_attempt", "RUN_ATTEMPT_MISMATCH"),
        ("commit_sha", "COMMIT_SHA_MISMATCH"),
    ):
        if str(payload.get(field, "")) != expected[field]:
            return {"verification_status": mismatch, "status": "FAIL",
                    "receipt_path": str(path), "receipt": payload,
                    "expected_identity": expected}
    details = payload.get("details") or {}
    for path_key in ("snapshot_path", "report_path", "bars_path", "failures_path"):
        recorded_path = details.get(path_key)
        expected_hash = details.get(path_key + "_sha256")
        if recorded_path and expected_hash:
            actual_hash = file_sha256(recorded_path)
            if actual_hash is None:
                return {"verification_status": "SNAPSHOT_MISSING", "status": "FAIL",
                        "receipt_path": str(path), "receipt": payload, "missing_path": recorded_path}
            if actual_hash != expected_hash:
                return {"verification_status": "SNAPSHOT_SHA256_MISMATCH", "status": "FAIL",
                        "receipt_path": str(path), "receipt": payload, "snapshot_path": recorded_path,
                        "expected_sha256": expected_hash, "actual_sha256": actual_hash}
    for artifact in details.get("artifacts", []):
        artifact_path = artifact.get("path")
        expected_hash = artifact.get("sha256")
        if artifact_path and expected_hash:
            actual_hash = file_sha256(artifact_path)
            if actual_hash is None or actual_hash != expected_hash:
                return {"verification_status": "ARTIFACT_SHA256_MISMATCH", "status": "FAIL",
                        "receipt_path": str(path), "receipt": payload, "artifact_path": artifact_path,
                        "expected_sha256": expected_hash, "actual_sha256": actual_hash}
    return {
        "verification_status": "VERIFIED",
        "status": str(payload.get("status", "UNKNOWN")).upper(),
        "receipt_path": str(path),
        "receipt": payload,
        "identity": expected,
    }


def file_sha256(path: str | Path) -> str | None:
    candidate = Path(path)
    if not candidate.is_file():
        return None
    digest = hashlib.sha256()
    with candidate.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
