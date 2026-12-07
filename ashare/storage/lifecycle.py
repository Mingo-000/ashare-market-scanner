"""Read-only asset classification; this module deliberately never deletes files."""
from __future__ import annotations
from pathlib import PurePosixPath

POLICIES = {
    "protected_permanent": {"automatic_delete": False, "description": "Authoritative data, formal outputs, research results or diagnostics; preserve."},
    "rebuildable_manual_review": {"automatic_delete": False, "description": "Rebuildable cache/snapshot; preserve until exact usage and references are verified."},
    "run_scoped_manual_review": {"automatic_delete": False, "description": "Potentially temporary run-scoped data; require exact run completion and explicit approval."},
    "unknown_protected": {"automatic_delete": False, "description": "Unknown purpose; preserve until identified."},
}


def classify_asset_path(relative_path: str) -> dict[str, object]:
    """Classify a path relative to ASHARE_CLOUD_ASSET_ROOT without touching it."""
    raw = str(relative_path).replace("\\", "/")
    path = PurePosixPath(raw)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError(f"Asset path must be relative and contained: {relative_path!r}")
    parts = path.parts
    normalized = path.as_posix()
    if not parts or normalized == ".":
        policy = "unknown_protected"
    elif parts[0] == "current":
        policy = "protected_permanent"
    elif parts[:2] in (("runtime", "results"), ("runtime", "research"),
                       ("runtime", "diagnostics"), ("runtime", "simulations")):
        policy = "protected_permanent"
    elif parts[:2] in (("runtime", "code"), ("runtime", "cache")):
        policy = "rebuildable_manual_review"
    elif parts[:2] == ("runtime", "tmp") or parts[0].startswith((".stage-", "stage-")):
        policy = "run_scoped_manual_review"
    else:
        policy = "unknown_protected"
    result = dict(POLICIES[policy])
    result.update({"path": normalized, "policy": policy})
    return result


def classify_asset_paths(relative_paths: list[str]) -> list[dict[str, object]]:
    return [classify_asset_path(path) for path in relative_paths]
