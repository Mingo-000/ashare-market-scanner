"""Run-scoped collection receipts for binding persisted inputs to one Actions attempt."""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ashare.storage.paths import results_root


def current_run_identity() -> dict[str, str]:
    run_id = str(os.getenv("ASHARE_RUN_ID") or os.getenv("GITHUB_RUN_ID") or "local")
    attempt = str(os.getenv("ASHARE_RUN_ATTEMPT") or os.getenv("GITHUB_RUN_ATTEMPT") or "")
    commit_sha = str(os.getenv("ASHARE_GITHUB_SHA") or os.getenv("GITHUB_SHA") or "")
    return {"run_id": run_id, "run_attempt": attempt, "commit_sha": commit_sha}


def _receipt_path(workflow: str, trade_date: str, component: str, identity: dict[str, str] | None = None) -> Path:
    for label, value in (("workflow", workflow), ("trade_date", trade_date), ("component", component)):
        if not value or value in {".", ".."} or "/" in value or "\\" in value:
            raise ValueError(f"Invalid receipt {label}: {value!r}")
    identity = identity or current_run_identity()
    run_id = identity["run_id"]
    attempt = identity["run_attempt"]
    if not run_id or run_id == "local" or not run_id.replace("-", "").replace("_", "").isalnum():
        raise ValueError(f"Invalid Actions run_id: {run_id!r}")
    if not attempt.isdigit() or int(attempt) < 1:
        raise ValueError(f"Invalid Actions run_attempt: {attempt!r}")
    commit_sha = identity["commit_sha"]
    if not re.fullmatch(r"[0-9a-fA-F]{40}|[0-9a-fA-F]{64}", commit_sha):
        raise ValueError(f"Invalid Actions commit_sha: {commit_sha!r}")
    return (results_root("collection-receipts") / workflow / trade_date /
            f"{component}-run-{run_id}-attempt-{attempt}.json")


def record_collection_receipt(
    workflow: str,
    trade_date: str,
    component: str,
    status: str,
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Atomically write one component receipt under this workflow run and attempt."""
    identity = current_run_identity()
    path = _receipt_path(workflow, trade_date, component, identity)
    path.parent.mkdir(parents=True, exist_ok=True)
    receipt_details = dict(details or {})
    # Freeze hashes at receipt creation time; never infer them from a later file state.
    for path_key in ("snapshot_path", "manifest_path", "report_path", "bars_path", "failures_path"):
        artifact_path = receipt_details.get(path_key)
        if artifact_path:
            receipt_details[path_key + "_sha256"] = file_sha256(artifact_path)
    if "artifacts" in receipt_details:
        frozen_artifacts = []
        for artifact in receipt_details.get("artifacts", []):
            item = dict(artifact)
            if item.get("path"):
                item["sha256"] = file_sha256(item["path"])
            frozen_artifacts.append(item)
        receipt_details["artifacts"] = frozen_artifacts
    payload = {
        **identity,
        "workflow": workflow,
        "trade_date": trade_date,
        "component": component,
        "status": str(status or "UNKNOWN").upper(),
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "details": receipt_details,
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
    identity = current_run_identity()
    try:
        path = _receipt_path(workflow, trade_date, component, identity)
    except ValueError as exc:
        return {"verification_status": "INVALID_RUN_IDENTITY", "status": "FAIL", "error": str(exc)}
    if not path.is_file():
        sibling_receipts = sorted(path.parent.glob(f"{component}-run-*.json")) if path.parent.is_dir() else []
        for sibling in sibling_receipts:
            try:
                candidate = json.loads(sibling.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if candidate.get("workflow") != workflow or candidate.get("trade_date") != trade_date:
                continue
            if str(candidate.get("run_id", "")) == identity["run_id"] and str(candidate.get("run_attempt", "")) != identity["run_attempt"]:
                return {"verification_status": "RUN_ATTEMPT_MISMATCH", "status": "FAIL",
                        "receipt_path": str(sibling), "receipt": candidate}
            if str(candidate.get("run_id", "")) != identity["run_id"]:
                return {"verification_status": "RUN_ID_MISMATCH", "status": "FAIL",
                        "receipt_path": str(sibling), "receipt": candidate}
            if str(candidate.get("commit_sha", "")) != identity["commit_sha"]:
                return {"verification_status": "COMMIT_SHA_MISMATCH", "status": "FAIL",
                        "receipt_path": str(sibling), "receipt": candidate}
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
    expected = identity
    for field, mismatch in (
        ("run_id", "RUN_ID_MISMATCH"),
        ("run_attempt", "RUN_ATTEMPT_MISMATCH"),
        ("commit_sha", "COMMIT_SHA_MISMATCH"),
    ):
        if str(payload.get(field, "")) != expected[field]:
            return {"verification_status": mismatch, "status": "FAIL",
                    "receipt_path": str(path), "receipt": payload,
                    "expected_identity": expected}
    if str(payload.get("status", "")).upper() not in {"PASS", "PARTIAL", "MISSING"}:
        return {"verification_status": "COLLECTION_STATUS_NOT_USABLE", "status": "FAIL",
                "receipt_path": str(path), "receipt": payload}
    details = payload.get("details") or {}
    artifact_keys = ("snapshot_path", "report_path", "bars_path", "failures_path")
    present_artifacts = [key for key in artifact_keys if details.get(key)]
    if not present_artifacts:
        return {"verification_status": "RECEIPT_HAS_NO_ARTIFACTS", "status": "FAIL",
                "receipt_path": str(path), "receipt": payload}
    for path_key in artifact_keys:
        recorded_path = details.get(path_key)
        expected_hash = details.get(path_key + "_sha256")
        if recorded_path:
            actual_hash = file_sha256(recorded_path)
            if actual_hash is None:
                return {"verification_status": "SNAPSHOT_MISSING", "status": "FAIL",
                        "receipt_path": str(path), "receipt": payload, "missing_path": recorded_path}
            if not expected_hash:
                return {"verification_status": "ARTIFACT_HASH_MISSING", "status": "FAIL",
                        "receipt_path": str(path), "receipt": payload, "artifact_path": recorded_path}
            if actual_hash != expected_hash:
                return {"verification_status": "SNAPSHOT_SHA256_MISMATCH", "status": "FAIL",
                        "receipt_path": str(path), "receipt": payload, "snapshot_path": recorded_path,
                        "expected_sha256": expected_hash, "actual_sha256": actual_hash}
    for artifact in details.get("artifacts", []):
        artifact_path = artifact.get("path")
        expected_hash = artifact.get("sha256")
        if artifact_path:
            actual_hash = file_sha256(artifact_path)
            if actual_hash is None:
                return {"verification_status": "SNAPSHOT_MISSING", "status": "FAIL",
                        "receipt_path": str(path), "receipt": payload, "missing_path": artifact_path}
            if not expected_hash:
                return {"verification_status": "ARTIFACT_HASH_MISSING", "status": "FAIL",
                        "receipt_path": str(path), "receipt": payload, "artifact_path": artifact_path}
            if actual_hash != expected_hash:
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


def verify_market_context_receipt(
    workflow: str,
    trade_date: str,
    snapshot_version: str,
) -> dict[str, Any]:
    """Verify the current-run receipt and the exact sector-daily file analysis will read."""
    component = "market_context_" + str(snapshot_version)
    result = verify_collection_receipt(workflow, trade_date, component)
    if result.get("verification_status") != "VERIFIED":
        return result
    details = (result.get("receipt") or {}).get("details") or {}
    if result.get("status") == "MISSING":
        # A MISSING receipt is usable only as a same-run diagnostic: its audit
        # report has already been identity- and SHA-verified above. It never
        # authorizes reading a market snapshot.
        if details.get("snapshot_path"):
            return {"verification_status": "MISSING_RECEIPT_HAS_SNAPSHOT", "status": "FAIL",
                    "receipt_path": result.get("receipt_path"), "receipt": result.get("receipt")}
        if not details.get("report_path"):
            return {"verification_status": "MISSING_RECEIPT_HAS_NO_AUDIT", "status": "FAIL",
                    "receipt_path": result.get("receipt_path"), "receipt": result.get("receipt")}
        return {**result, "verification_status": "MARKET_SNAPSHOT_MISSING", "status": "MISSING"}
    recorded_path = details.get("snapshot_path")
    if not recorded_path:
        return {"verification_status": "MARKET_SNAPSHOT_PATH_MISSING", "status": "FAIL",
                "receipt_path": result.get("receipt_path"), "receipt": result.get("receipt")}
    try:
        from ashare.analysis.data_access.market_snapshots import resolve_market_context_files
        expected_path = resolve_market_context_files(trade_date, snapshot_version)["sector_daily"]
    except Exception as exc:
        return {"verification_status": "MARKET_SNAPSHOT_PATH_RESOLUTION_FAILED", "status": "FAIL",
                "receipt_path": result.get("receipt_path"), "error": repr(exc)}
    if expected_path is None or Path(recorded_path).resolve() != Path(expected_path).resolve():
        return {"verification_status": "MARKET_SNAPSHOT_PATH_MISMATCH", "status": "FAIL",
                "receipt_path": result.get("receipt_path"), "recorded_path": recorded_path,
                "expected_path": str(expected_path) if expected_path is not None else None}
    return result


def file_sha256(path: str | Path) -> str | None:
    candidate = Path(path)
    if not candidate.is_file():
        return None
    digest = hashlib.sha256()
    with candidate.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
