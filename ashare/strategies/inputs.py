"""Read-only adapters for already-produced analysis-layer outputs.

No filesystem access or feature calculation belongs here. Callers supply the
existing analysis result; this module validates its strategy-specific shape.
"""
from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from collections.abc import Mapping
from typing import Any


_REQUIRED_FIELDS = {
    "intraday_1440": {
        "session_close", "session_open", "session_low", "session_high",
        "yesterday_close", "today_vs_previous_day_volume_multiple",
        "yesterday_vs_previous_3day_avg_multiple", "ma5_deviation_pct",
        "upper_shadow_ratio", "close_position", "name", "board",
        "prior_five_daily_rows",
    },
    "daily_close": {
        "trade_date", "code", "name", "board", "previous_close", "close",
        "open", "low", "volume_ratio", "yesterday_volume_ratio",
        "ma5_deviation_pct", "upper_shadow_ratio", "close_position",
        "prior_five_daily_rows",
    },
    "daily_replay": {
        "open", "high", "low", "close", "previous_close", "volume_ratio",
        "previous_volume_shrink", "ma5_deviation_pct", "upper_shadow_ratio",
        "close_position", "prior_five_rows", "board",
    },
}


@dataclass(frozen=True)
class StrategyInput:
    strategy_id: str
    trade_date: str
    input_contract: str
    snapshot_version: str
    data_status: str
    features: Mapping[str, Any]


def prepare_strategy_input(
    strategy_id: str,
    features: Mapping[str, Any] | None,
    *,
    trade_date: str,
    snapshot_version: str,
    data_status: str = "AVAILABLE",
    input_contract: str | None = None,
) -> StrategyInput:
    if features is None:
        raise ValueError("Analysis features are missing; strategy was not evaluated")
    if data_status not in {"AVAILABLE", "PARTIAL", "MISSING"}:
        raise ValueError(f"Unsupported analysis data status: {data_status}")
    if data_status != "AVAILABLE":
        raise ValueError(f"{strategy_id} cannot execute on {data_status} analysis data")
    required = _REQUIRED_FIELDS.get(strategy_id)
    if required is None:
        raise KeyError(f"No mapping-based feature contract for strategy: {strategy_id}")
    missing = sorted(required.difference(features.keys()))
    if missing:
        raise ValueError(
            f"{strategy_id} analysis output is missing required fields: {', '.join(missing)}"
        )
    expected_snapshot = {"intraday_1440": "1440", "daily_close": "1530", "daily_replay": "daily"}[strategy_id]
    if snapshot_version != expected_snapshot:
        raise ValueError(
            f"{strategy_id} requires snapshot_version={expected_snapshot!r}, got {snapshot_version!r}"
        )
    if not trade_date or not snapshot_version:
        raise ValueError("trade_date and snapshot_version are required")
    history_key = "prior_five_rows" if strategy_id == "daily_replay" else "prior_five_daily_rows"
    if len(features[history_key]) != 5:
        raise ValueError(f"{strategy_id} requires exactly five prior daily rows")
    feature_date = features.get("trade_date", features.get("decision_date"))
    if feature_date and str(feature_date)[:10] != trade_date:
        raise ValueError("Analysis feature date does not match strategy trade_date")
    return StrategyInput(
        strategy_id=strategy_id,
        trade_date=trade_date,
        input_contract=input_contract or f"{strategy_id}_features_v1",
        snapshot_version=snapshot_version,
        data_status=data_status,
        features=MappingProxyType(dict(features)),
    )
