"""Centralized cloud-first storage paths for the A-share scanner.

Production cloud runs must explicitly use persistent cloud storage. They never
silently fall back to the GitHub checkout's data/ or output/ directories.
"""
from __future__ import annotations

import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent
DEFAULT_CLOUD_ASSET_ROOT = Path(os.getenv("ASHARE_CLOUD_ASSET_ROOT", "/var/lib/ashare-cloud-assets")).expanduser()
DEFAULT_CLOUD_DATA_ROOT = (
    DEFAULT_CLOUD_ASSET_ROOT / "current" / "branch-assets" / "current" / "data" / "data"
)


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
    """Return the active dataset root; immutable GitHub snapshot is the baseline."""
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


def results_root(namespace: str | None = None) -> Path:
    """Return a persistent cloud result directory, or repo/output for local dev."""
    configured = _absolute_env_path("ASHARE_RESULTS_ROOT")
    if configured is not None:
        base = configured
    elif is_cloud_runtime():
        base = DEFAULT_CLOUD_ASSET_ROOT / "runtime" / "results"
    else:
        base = REPO_ROOT / "output"

    task = (namespace or os.getenv("ASHARE_TASK", "general")).strip()
    if not task or task in {".", ".."} or "/" in task or "\\" in task:
        raise ValueError(f"Invalid result namespace: {task!r}")

    run_id = (
        os.getenv("ASHARE_RUN_ID")
        or os.getenv("GITHUB_RUN_ID")
        or os.getenv("RUN_ID")
        or "local"
    )
    if not run_id or "/" in run_id or "\\" in run_id or run_id in {".", ".."}:
        raise ValueError(f"Invalid run identifier: {run_id!r}")

    path = base / task / run_id
    path.mkdir(parents=True, exist_ok=True)
    return path


def research_root(experiment_id: str | None = None) -> Path:
    """Return an isolated research/optimization result directory."""
    configured = _absolute_env_path("ASHARE_RESEARCH_ROOT")
    if configured is not None:
        base = configured
    elif is_cloud_runtime():
        base = DEFAULT_CLOUD_ASSET_ROOT / "runtime" / "research"
    else:
        base = REPO_ROOT / "output" / "research"

    experiment = experiment_id or os.getenv("ASHARE_EXPERIMENT_ID") or os.getenv("GITHUB_RUN_ID") or "local"
    if not experiment or "/" in experiment or "\\" in experiment or experiment in {".", ".."}:
        raise ValueError(f"Invalid experiment identifier: {experiment!r}")
    path = base / experiment
    path.mkdir(parents=True, exist_ok=True)
    return path


def diagnostics_root(run_id: str | None = None) -> Path:
    """Return an isolated diagnostics directory."""
    configured = _absolute_env_path("ASHARE_DIAGNOSTICS_ROOT")
    if configured is not None:
        base = configured
    elif is_cloud_runtime():
        base = DEFAULT_CLOUD_ASSET_ROOT / "runtime" / "diagnostics"
    else:
        base = REPO_ROOT / "output" / "diagnostics"

    identifier = run_id or os.getenv("ASHARE_RUN_ID") or os.getenv("GITHUB_RUN_ID") or "local"
    if not identifier or "/" in identifier or "\\" in identifier or identifier in {".", ".."}:
        raise ValueError(f"Invalid diagnostics run identifier: {identifier!r}")
    path = base / identifier
    path.mkdir(parents=True, exist_ok=True)
    return path


def data_path(*parts: str) -> Path:
    """Resolve a dataset path beneath the configured data root."""
    root = data_root().resolve()
    path = root.joinpath(*parts)
    resolved = path.resolve()
    if resolved != root and root not in resolved.parents:
        raise ValueError(f"Data path escapes ASHARE_DATA_ROOT: {parts!r}")
    return resolved


def ensure_storage_ready() -> dict[str, str]:
    """Validate active roots and return the resolved storage layout."""
    data = data_root()
    if is_cloud_runtime() and not data.is_dir():
        raise RuntimeError(f"Required cloud data directory is unavailable: {data}")
    return {
        "runtime": "cloud" if is_cloud_runtime() else "local",
        "data_root": str(data),
        "results_base": str(
            _absolute_env_path("ASHARE_RESULTS_ROOT")
            or (DEFAULT_CLOUD_ASSET_ROOT / "runtime" / "results" if is_cloud_runtime() else REPO_ROOT / "output")
        ),
    }


VALID_UNIVERSE_BOARDS = ("main_sh", "main_sz", "chinext", "star")


def universe_path(board: str) -> Path:
    """Canonical current stock-pool file for one A-share board."""
    if board not in VALID_UNIVERSE_BOARDS:
        raise ValueError(f"Unsupported board: {board!r}")
    return data_path("boards", board, "universe.csv")
