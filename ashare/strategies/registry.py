"""Explicit registry for strategy identity, lifecycle and evaluator ownership."""
from __future__ import annotations

import json
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Callable

Evaluator = Callable[..., Any]
_REGISTRY_CONFIG = Path(__file__).with_name("config") / "registry.json"


@dataclass(frozen=True)
class StrategyDefinition:
    strategy_id: str
    version: str
    input_contract: str
    output_contract: str
    parameter_profile: str | None
    lifecycle: str
    enabled: bool
    evaluator: Evaluator


_REGISTRY: dict[str, StrategyDefinition] = {}


def register_strategy(definition: StrategyDefinition, *, replace_existing: bool = False) -> None:
    if not definition.strategy_id or not definition.version:
        raise ValueError("strategy_id and version are required")
    if definition.strategy_id in _REGISTRY and not replace_existing:
        raise ValueError(f"Strategy already registered: {definition.strategy_id}")
    _REGISTRY[definition.strategy_id] = definition


def _load_lifecycle_config() -> dict[str, dict[str, Any]]:
    try:
        payload = json.loads(_REGISTRY_CONFIG.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    if payload.get("schema_version") != 1 or not isinstance(payload.get("strategies"), dict):
        raise ValueError("Invalid strategy registry configuration")
    return payload["strategies"]


def _register_builtins() -> None:
    if _REGISTRY:
        return
    from ashare.strategies.afternoon_1440 import evaluate_intraday_strategy
    from ashare.strategies.auction import evaluate_auction_input
    from ashare.strategies.daily_close import evaluate_daily_close
    from ashare.strategies.daily_replay import evaluate_daily_replay
    from ashare.strategies.opening_0945 import evaluate_opening_0945

    definitions = (
        StrategyDefinition("intraday_1440", "1.0.0", "intraday_features_v1",
            "strategy_result_v1", "intraday_1440", "ACTIVE", True, evaluate_intraday_strategy),
        StrategyDefinition("daily_close", "1.0.0", "daily_close_features_v1",
            "strategy_result_v1", "daily_close", "ACTIVE", True, evaluate_daily_close),
        StrategyDefinition("auction_next_day", "0.1.0", "auction_input_0926_v1",
            "strategy_result_v1", None, "FOUNDATION_ONLY", False, evaluate_auction_input),
        StrategyDefinition("daily_replay", "1.0.0", "historical_replay_features_v1",
            "strategy_result_v1", "daily_replay", "RESEARCH_ONLY", False, evaluate_daily_replay),
        StrategyDefinition("opening_0945", "0.1.0", "opening_0945_features_v1",
            "strategy_result_v1", None, "FOUNDATION_ONLY", True, evaluate_opening_0945),
    )
    configured = _load_lifecycle_config()
    for definition in definitions:
        override = configured.get(definition.strategy_id, {})
        if override:
            definition = replace(
                definition,
                enabled=bool(override.get("enabled", definition.enabled)),
                lifecycle=str(override.get("lifecycle", definition.lifecycle)),
            )
        register_strategy(definition)


def get_strategy(strategy_id: str, *, require_enabled: bool = False) -> StrategyDefinition:
    _register_builtins()
    try:
        definition = _REGISTRY[strategy_id]
    except KeyError as exc:
        raise KeyError(f"Unknown strategy: {strategy_id}") from exc
    if require_enabled and not definition.enabled:
        raise RuntimeError(
            f"Strategy {strategy_id} is not enabled (lifecycle={definition.lifecycle})"
        )
    return definition


def list_strategies() -> tuple[StrategyDefinition, ...]:
    _register_builtins()
    return tuple(_REGISTRY[key] for key in sorted(_REGISTRY))


def set_strategy_enabled(strategy_id: str, enabled: bool) -> StrategyDefinition:
    """Change the process-local switch; persistent changes belong in registry.json."""
    definition = get_strategy(strategy_id)
    updated = replace(
        definition,
        enabled=bool(enabled),
        lifecycle=("ACTIVE" if enabled else "DISABLED"),
    )
    _REGISTRY[strategy_id] = updated
    return updated


def clear_registry_for_tests() -> None:
    """Reset process-local registrations; intended for isolated unit tests only."""
    _REGISTRY.clear()
