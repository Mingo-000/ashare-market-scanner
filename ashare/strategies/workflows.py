"""Strategy-layer workflow entry points; no collection or reporting side effects."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ashare.strategies.engine import execute_strategy
from ashare.strategies.registry import list_strategies


def run_strategy(strategy_id: str, payload: Any, *, params: Mapping[str, Any] | None = None):
    """Run one explicitly selected, enabled strategy."""
    return execute_strategy(strategy_id, payload, params=params)


def run_enabled_strategies(payloads: Mapping[str, Any]) -> dict[str, Any]:
    """Run enabled active strategies for which the caller supplied an input."""
    results = {}
    for definition in list_strategies():
        if not definition.enabled or definition.lifecycle != "ACTIVE":
            continue
        if definition.strategy_id not in payloads:
            continue
        results[definition.strategy_id] = run_strategy(
            definition.strategy_id, payloads[definition.strategy_id]
        )
    return results
