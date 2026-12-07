"""Versioned, strategy-owned parameter loading.

This module is the single source of truth for production strategy parameters.
Research experiments never overwrite the active strategy parameter version.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

_CONFIG = Path(__file__).with_name("config") / "strategy_params.json"


def _read_config() -> dict[str, Any]:
    try:
        payload = json.loads(_CONFIG.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise RuntimeError(f"Strategy parameter file is missing: {_CONFIG}") from exc
    if payload.get("schema_version") != 1:
        raise ValueError("Unsupported strategy parameter schema_version")
    if not isinstance(payload.get("strategies"), dict):
        raise ValueError("Strategy parameter file must contain a strategies mapping")
    return payload


def _resolve_version(entry: dict[str, Any], version: str | None):
    active = str(entry.get("active_version", ""))
    versions = entry.get("versions")
    if not isinstance(versions, dict):
        raise ValueError("Strategy parameter entry must contain a versions mapping")
    selected = version or active
    if not selected or selected not in versions:
        raise KeyError(f"Unknown parameter version: {selected!r}")
    version_entry = versions[selected]
    if not isinstance(version_entry, dict) or not isinstance(version_entry.get("parameters"), dict):
        raise ValueError(f"Invalid parameter version: {selected}")
    return selected, version_entry["parameters"]


def load_parameters(strategy_id: str, *, version: str | None = None) -> dict[str, Any]:
    """Return a defensive copy of one active or explicitly requested version."""
    config = _read_config()
    entry = config["strategies"].get(strategy_id)
    if not isinstance(entry, dict):
        raise KeyError(f"No parameter profile registered for strategy: {strategy_id}")
    if entry.get("enabled", True) is not True:
        raise RuntimeError(f"Parameters are disabled for strategy: {strategy_id}")
    _, params = _resolve_version(entry, version)
    return dict(params)


def parameter_metadata(strategy_id: str, *, version: str | None = None) -> dict[str, str]:
    config = _read_config()
    entry = config["strategies"].get(strategy_id)
    if not isinstance(entry, dict):
        raise KeyError(f"No parameter profile registered for strategy: {strategy_id}")
    selected, params = _resolve_version(entry, version)
    canonical = json.dumps(params, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return {
        "parameter_version": selected,
        "parameter_sha256": hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
    }


def available_parameter_versions(strategy_id: str) -> tuple[str, ...]:
    config = _read_config()
    entry = config["strategies"].get(strategy_id)
    if not isinstance(entry, dict):
        raise KeyError(f"No parameter profile registered for strategy: {strategy_id}")
    versions = entry.get("versions")
    if not isinstance(versions, dict):
        raise ValueError("Strategy parameter entry must contain a versions mapping")
    return tuple(sorted(versions))


def load_legacy_default_params() -> dict[str, Any]:
    """Preserve ashare.config.load_strategy_params() while moving ownership here."""
    return load_parameters("intraday_1440")
