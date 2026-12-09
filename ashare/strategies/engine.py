"""Strategy execution boundary: validated inputs -> registered rules -> stable results."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ashare.strategies.inputs import StrategyInput
from ashare.strategies.outputs import build_strategy_result
from ashare.strategies.parameters import load_parameters, parameter_metadata
from ashare.strategies.registry import get_strategy


def execute_strategy(
    strategy_id: str,
    payload: StrategyInput | Mapping[str, Any] | Any,
    *,
    params: Mapping[str, Any] | None = None,
    allow_disabled: bool = False,
    parameter_version: str | None = None,
) -> dict[str, Any] | list[dict[str, Any]]:
    """Execute one registered strategy without reading or mutating source data."""
    definition = get_strategy(strategy_id, require_enabled=not allow_disabled)
    if isinstance(payload, StrategyInput):
        if payload.strategy_id != strategy_id:
            raise ValueError("StrategyInput strategy_id does not match requested strategy")
        features = payload.features
        trade_date = payload.trade_date
        data_status = payload.data_status
    else:
        features = payload
        trade_date = str(payload.get("trade_date", payload.get("decision_date", ""))) if isinstance(payload, Mapping) else ""
        data_status = "AVAILABLE"

    if definition.parameter_profile:
        effective_params = (
            dict(params) if params is not None
            else load_parameters(definition.parameter_profile, version=parameter_version)
        )
        metadata = parameter_metadata(definition.parameter_profile, version=parameter_version)
        parameter_version_used = metadata["parameter_version"]
        parameter_sha256 = metadata["parameter_sha256"]
    else:
        effective_params = None
        parameter_version_used = None
        parameter_sha256 = None

    if strategy_id == "auction_next_day":
        rows = definition.evaluator(payload)
        return [
            build_strategy_result(
                strategy_id=strategy_id,
                strategy_version=definition.version,
                trade_date=str(row.get("trade_date", trade_date)),
                payload=row,
                reason=str(row.get("strategy_reason", row.get("buy_decision", ""))),
                parameter_version=parameter_version_used,
                parameter_sha256=parameter_sha256,
                data_status=str(row.get("strategy_input_status", data_status)),
            )
            for row in rows
        ]

    if strategy_id in {"intraday_1440", "daily_close", "opening_0945"}:
        record, reason = definition.evaluator(features, effective_params)
    elif strategy_id == "daily_replay":
        record = definition.evaluator(features, effective_params)
        reason = "candidate" if record is not None else "replay_filter_not_met"
    else:
        raise NotImplementedError(f"No execution adapter for strategy: {strategy_id}")

    return build_strategy_result(
        strategy_id=strategy_id,
        strategy_version=definition.version,
        trade_date=trade_date,
        payload=record,
        reason=str(reason),
        parameter_version=parameter_version_used,
        parameter_sha256=parameter_sha256,
        data_status=data_status,
    )
