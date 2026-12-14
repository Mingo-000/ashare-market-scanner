"""Cloud-first storage roots and canonical data locations."""
from __future__ import annotations

import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CLOUD_ASSET_ROOT = Path("/var/lib/ashare-cloud-assets")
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


def _truthy_env(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None or not value.strip():
        return default
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise RuntimeError(f"{name} must be a boolean value, got: {value!r}")


def storage_backend() -> str:
    backend = os.getenv("ASHARE_STORAGE_BACKEND", "filesystem").strip().lower()
    if backend != "filesystem":
        if backend == "cos":
            raise RuntimeError(
                "COS backend is reserved but not implemented. Do not use a cos:// URI "
                "as a filesystem path; implement and verify the object-storage adapter first."
            )
        raise RuntimeError(f"Unsupported ASHARE_STORAGE_BACKEND: {backend!r}")
    return backend


def cloud_asset_root() -> Path:
    """Resolve the configured cloud asset root and fail closed if required mount is absent."""
    storage_backend()
    root = _absolute_env_path("ASHARE_CLOUD_ASSET_ROOT") or DEFAULT_CLOUD_ASSET_ROOT
    if is_cloud_runtime() and not root.is_dir():
        raise RuntimeError(f"Cloud asset root is unavailable: {root}")
    if is_cloud_runtime() and _truthy_env("ASHARE_STORAGE_REQUIRE_MOUNT", False):
        if not root.is_mount():
            raise RuntimeError(
                f"ASHARE_STORAGE_REQUIRE_MOUNT is enabled but asset root is not a "
                f"mounted filesystem: {root}"
            )
    return root


def _cloud_path(*parts: str) -> Path:
    return cloud_asset_root().joinpath(*parts)


def _safe_identifier(value: str, label: str) -> str:
    if not value or value in {".", ".."} or "/" in value or "\\" in value:
        raise ValueError(f"Invalid {label}: {value!r}")
    return value


def data_root() -> Path:
    if is_cloud_runtime():
        cloud_asset_root()
    configured = _absolute_env_path("ASHARE_DATA_ROOT")
    if configured is not None:
        if is_cloud_runtime() and not configured.is_dir():
            raise RuntimeError(f"Cloud data root does not exist: {configured}")
        return configured
    if is_cloud_runtime():
        candidate = _cloud_path("current", "branch-assets", "current", "data", "data")
        if candidate.is_dir():
            return candidate
        raise RuntimeError(
            "Cloud runtime detected but ASHARE_DATA_ROOT is unset and the canonical "
            f"data directory was not found at {candidate}. Refusing GitHub/local fallback."
        )
    return REPO_ROOT / "data"


def results_root(namespace: str | None = None) -> Path:
    if is_cloud_runtime():
        cloud_asset_root()
    configured = _absolute_env_path("ASHARE_RESULTS_ROOT")
    base = configured or (
        _cloud_path("runtime", "results") if is_cloud_runtime() else REPO_ROOT / "output"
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
    if is_cloud_runtime():
        cloud_asset_root()
    configured = _absolute_env_path("ASHARE_RESEARCH_ROOT")
    base = configured or (
        _cloud_path("runtime", "research") if is_cloud_runtime()
        else REPO_ROOT / "output" / "research"
    )
    experiment = _safe_identifier(
        experiment_id or os.getenv("ASHARE_EXPERIMENT_ID") or os.getenv("GITHUB_RUN_ID") or "local",
        "experiment identifier",
    )
    path = base / experiment
    path.mkdir(parents=True, exist_ok=True)
    return path


def simulations_root(simulation_id: str | None = None) -> Path:
    """Return a unique, persistent root for research backtest/simulation artifacts."""
    if is_cloud_runtime():
        cloud_asset_root()
    configured = _absolute_env_path("ASHARE_SIMULATIONS_ROOT")
    base = configured or (
        _cloud_path("runtime", "simulations") if is_cloud_runtime()
        else REPO_ROOT / "output" / "simulations"
    )
    identifier = _safe_identifier(
        simulation_id or os.getenv("ASHARE_SIMULATION_ID") or os.getenv("GITHUB_RUN_ID") or "local",
        "simulation identifier",
    )
    path = base / identifier
    path.mkdir(parents=True, exist_ok=True)
    return path


def diagnostics_root(run_id: str | None = None) -> Path:
    if is_cloud_runtime():
        cloud_asset_root()
    configured = _absolute_env_path("ASHARE_DIAGNOSTICS_ROOT")
    base = configured or (
        _cloud_path("runtime", "diagnostics") if is_cloud_runtime()
        else REPO_ROOT / "output" / "diagnostics"
    )
    identifier = _safe_identifier(
        run_id or os.getenv("ASHARE_RUN_ID") or os.getenv("GITHUB_RUN_ID") or "local",
        "diagnostics run identifier",
    )
    path = base / identifier
    path.mkdir(parents=True, exist_ok=True)
    return path


def code_cache_root() -> Path:
    return _cloud_path("runtime", "code")


def data_path(*parts: str) -> Path:
    root = data_root().resolve()
    resolved = root.joinpath(*parts).resolve()
    if resolved != root and root not in resolved.parents:
        raise ValueError(f"Data path escapes ASHARE_DATA_ROOT: {parts!r}")
    return resolved


def universe_data_root() -> Path:
    """Read-only source root for canonical universe files, separate from run-isolated outputs."""
    configured = _absolute_env_path("ASHARE_UNIVERSE_DATA_ROOT")
    if configured is None:
        return data_root()
    if is_cloud_runtime() and not configured.is_dir():
        raise RuntimeError(f"Canonical universe data root does not exist: {configured}")
    return configured


def universe_path(board: str) -> Path:
    if board not in VALID_UNIVERSE_BOARDS:
        raise ValueError(f"Unsupported board: {board!r}")
    return universe_data_root() / "boards" / board / "universe.csv"


def ensure_storage_ready() -> dict[str, str]:
    asset_root = cloud_asset_root() if is_cloud_runtime() else None
    data = data_root()
    if is_cloud_runtime() and not data.is_dir():
        raise RuntimeError(f"Required cloud data directory is unavailable: {data}")
    results = _absolute_env_path("ASHARE_RESULTS_ROOT") or (
        _cloud_path("runtime", "results") if is_cloud_runtime() else REPO_ROOT / "output"
    )
    research = _absolute_env_path("ASHARE_RESEARCH_ROOT") or (
        _cloud_path("runtime", "research") if is_cloud_runtime()
        else REPO_ROOT / "output" / "research"
    )
    diagnostics = _absolute_env_path("ASHARE_DIAGNOSTICS_ROOT") or (
        _cloud_path("runtime", "diagnostics") if is_cloud_runtime()
        else REPO_ROOT / "output" / "diagnostics"
    )
    simulations = _absolute_env_path("ASHARE_SIMULATIONS_ROOT") or (
        _cloud_path("runtime", "simulations") if is_cloud_runtime()
        else REPO_ROOT / "output" / "simulations"
    )
    return {
        "runtime": "cloud" if is_cloud_runtime() else "local",
        "backend": storage_backend(),
        "asset_root": str(asset_root) if asset_root is not None else "",
        "asset_root_is_mount": str(asset_root.is_mount()) if asset_root is not None else "false",
        "data_root": str(data),
        "results_base": str(results),
        "research_base": str(research),
        "simulations_base": str(simulations),
        "diagnostics_base": str(diagnostics),
    }
