"""Cloud-first storage paths and canonical data locations."""
from __future__ import annotations

import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CLOUD_ASSET_ROOT = Path(
    os.getenv("ASHARE_CLOUD_ASSET_ROOT", "/var/lib/ashare-cloud-assets")
).expanduser()
DEFAULT_CLOUD_DATA_ROOT = (
    DEFAULT_CLOUD_ASSET_ROOT / "current" / "branch-assets" / "current" / "data" / "data"
)

VALID_UNIVERSE_BOARDS = ("main_sh", "main_sz", "chinext", "star")


def is_cloud_runtime() -> bool:
    mode = os.getenv("ASHARE_RUNTIME_MODE", "").strip().lower()
    runner_environment = os.getenv("RUNNER_ENVIRONMENT", "").strip().lower()
    return mode in {"cloud", "production", "prod"} or (
        os.getenv("GITHUB_ACTIONS", "").lower() == "true"
        and runner_environment == "self-hosted"
    )


def _absolute_env_path(name: str) -> Path | None:
    value = os.getenv(name, "").strip()
    if not value:
        return None
    path = Path(value).expanduser()
    if not path.is_absolute():
        raise RuntimeError(f"{name} must be an absolute path, got: {value}")
    return path


def data_root() -> Path:
    configured = _absolute_env_path("ASHARE_DATA_ROOT")
    if configured is not None:
        if is_cloud_runtime() and not configured.is_dir():
            raise RuntimeError(f"Cloud data root does not exist: {configured}")
        return configured
    if is_cloud_runtime():
        if DEFAULT_CLOUD_DATA_ROOT.is_dir():
            return DEFAULT_CLOUD_DATA_ROOT
        raise RuntimeError(
            "Cloud runtime detected but ASHARE_DATA_ROOT is unset and the "
            f"migrated data snapshot was not found at {DEFAULT_CLOUD_DATA_ROOT}. "
            "Refusing to fall back to the GitHub checkout."
        )
    return REPO_ROOT / "data"


def _safe_identifier(value: str, label: str) -> str:
    if not value or value in {".", ".."} or "/" in value or "\\" in value:
        raise ValueError(f"Invalid {label}: {value!r}")
    return value


def results_root(namespace: str | None = None) -> Path:
    configured = _absolute_env_path("ASHARE_RESULTS_ROOT")
    base = configured or (
        DEFAULT_CLOUD_ASSET_ROOT / "runtime" / "results"
        if is_cloud_runtime() else REPO_ROOT / "output"
    )
    task = _safe_identifier(
        (namespace or os.getenv("ASHARE_TASK", "general")).strip(), "result namespace"
    )
    run_id = _safe_identifier(
        os.getenv("ASHARE_RUN_ID") or os.getenv("GITHUB_RUN_ID") or os.getenv("RUN_ID") or "local",
        "run identifier",
    )
    path = base / task / run_id
    path.mkdir(parents=True, exist_ok=True)
    return path


def research_root(experiment_id: str | None = None) -> Path:
    configured = _absolute_env_path("ASHARE_RESEARCH_ROOT")
    base = configured or (
        DEFAULT_CLOUD_ASSET_ROOT / "runtime" / "research"
        if is_cloud_runtime() else REPO_ROOT / "output" / "research"
    )
    experiment = _safe_identifier(
        experiment_id or os.getenv("ASHARE_EXPERIMENT_ID") or os.getenv("GITHUB_RUN_ID") or "local",
        "experiment identifier",
    )
    path = base / experiment
    path.mkdir(parents=True, exist_ok=True)
    return path


def diagnostics_root(run_id: str | None = None) -> Path:
    configured = _absolute_env_path("ASHARE_DIAGNOSTICS_ROOT")
    base = configured or (
        DEFAULT_CLOUD_ASSET_ROOT / "runtime" / "diagnostics"
        if is_cloud_runtime() else REPO_ROOT / "output" / "diagnostics"
    )
    identifier = _safe_identifier(
        run_id or os.getenv("ASHARE_RUN_ID") or os.getenv("GITHUB_RUN_ID") or "local",
        "diagnostics run identifier",
    )
    path = base / identifier
    path.mkdir(parents=True, exist_ok=True)
    return path


def data_path(*parts: str) -> Path:
    root = data_root().resolve()
    resolved = root.joinpath(*parts).resolve()
    if resolved != root and root not in resolved.parents:
        raise ValueError(f"Data path escapes ASHARE_DATA_ROOT: {parts!r}")
    return resolved


def universe_path(board: str) -> Path:
    if board not in VALID_UNIVERSE_BOARDS:
        raise ValueError(f"Unsupported board: {board!r}")
    return data_path("boards", board, "universe.csv")


def ensure_storage_ready() -> dict[str, str]:
    data = data_root()
    if is_cloud_runtime() and not data.is_dir():
        raise RuntimeError(f"Required cloud data directory is unavailable: {data}")
    return {
        "runtime": "cloud" if is_cloud_runtime() else "local",
        "data_root": str(data),
        "results_base": str(
            _absolute_env_path("ASHARE_RESULTS_ROOT")
            or (DEFAULT_CLOUD_ASSET_ROOT / "runtime" / "results"
                if is_cloud_runtime() else REPO_ROOT / "output")
        ),
    }
