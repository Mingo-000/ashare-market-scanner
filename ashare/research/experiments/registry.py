"""Unique, write-once research experiment records."""
from __future__ import annotations
import hashlib, json, os, uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping
from zoneinfo import ZoneInfo
from ashare.storage.paths import research_root, REPO_ROOT
_BEIJING = ZoneInfo("Asia/Shanghai")
def _now(): return datetime.now(timezone.utc).astimezone(_BEIJING).isoformat(timespec="seconds")
def _repository_commit_sha():
    # The bootstrap marker identifies the exact source archive actually executed.
    # Workflow/event SHA is only a fallback because it may differ from the
    # immutable bootstrap source SHA in reusable-workflow execution.
    marker = REPO_ROOT / ".source_sha"
    if marker.is_file():
        value = marker.read_text(encoding="utf-8").strip()
        if value:
            return value
    return os.getenv("ASHARE_CODE_SHA") or os.getenv("GITHUB_SHA") or None
def _write_once(path: Path, payload: Mapping[str, Any]) -> str:
    data = json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2, default=str).encode("utf-8")
    with path.open("xb") as stream:
        stream.write(data); stream.flush(); os.fsync(stream.fileno())
    return hashlib.sha256(data).hexdigest()
def start_experiment(experiment_name: str, *, metadata: Mapping[str, Any], experiment_id: str | None = None) -> dict[str, Any]:
    if not experiment_name.strip(): raise ValueError("experiment_name is required")
    run_id = experiment_id or f"{experiment_name}-{uuid.uuid4().hex}"
    root = research_root(run_id)
    record = {"schema_version": 1, "experiment_id": run_id, "experiment_name": experiment_name, "status": "RUNNING", "created_at_beijing": _now(), "repository_commit_sha": _repository_commit_sha(), "dataset_manifest_sha256": metadata.get("dataset_manifest_sha256"), "strategy_id": metadata.get("strategy_id"), "strategy_version": metadata.get("strategy_version"), "parameter_version": metadata.get("parameter_version"), "parameter_sha256": metadata.get("parameter_sha256"), "score_profile_version": metadata.get("score_profile_version"), "execution_model_version": metadata.get("execution_model_version"), "date_range": metadata.get("date_range"), "train_window": metadata.get("train_window"), "validation_window": metadata.get("validation_window"), "out_of_sample_window": metadata.get("out_of_sample_window"), "random_seed": metadata.get("random_seed"), "objective": metadata.get("objective"), "metadata": dict(metadata)}
    digest = _write_once(root / "experiment.json", record)
    return {"experiment_id": run_id, "output_dir": root, "record_sha256": digest, "record": record}
def finalize_experiment(experiment: Mapping[str, Any], *, status: str, metrics: Mapping[str, Any] | None = None, warnings: list[str] | None = None) -> str:
    if status not in {"SUCCEEDED", "FAILED", "BLOCKED", "CANCELLED"}: raise ValueError(f"Invalid terminal status: {status}")
    root = Path(experiment["output_dir"])
    return _write_once(root / "completion.json", {"schema_version": 1, "experiment_id": str(experiment["experiment_id"]), "status": status, "completed_at_beijing": _now(), "metrics": dict(metrics or {}), "warnings": list(warnings or [])})


def fail_experiment(experiment: Mapping[str, Any], error: BaseException) -> str | None:
    """Write a terminal failure/cancellation record once, without masking the original error."""
    root = Path(experiment["output_dir"])
    if (root / "completion.json").exists():
        return None
    status = "CANCELLED" if isinstance(error, (KeyboardInterrupt, SystemExit)) else "FAILED"
    message = f"{type(error).__name__}: {error}"
    return finalize_experiment(experiment, status=status, warnings=[message])
