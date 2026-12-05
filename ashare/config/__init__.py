"""Centralized business configuration for the ashare package."""
from __future__ import annotations
import json
from pathlib import Path

_CONFIG_PATH = Path(__file__).with_name("strategy_params.json")

def load_strategy_params() -> dict:
    with _CONFIG_PATH.open("r", encoding="utf-8") as stream:
        payload = json.load(stream)
    params = payload.get("params")
    if not isinstance(params, dict):
        raise ValueError(f"Missing strategy params in {_CONFIG_PATH}")
    return params

__all__ = ["load_strategy_params"]
