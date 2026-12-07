"""Centralized runtime configuration with strategy parameters owned by strategies."""
from __future__ import annotations


def load_strategy_params() -> dict:
    """Legacy API retained; parameter ownership is ashare.strategies.parameters."""
    from ashare.strategies.parameters import load_legacy_default_params
    return load_legacy_default_params()


__all__ = ["load_strategy_params"]
