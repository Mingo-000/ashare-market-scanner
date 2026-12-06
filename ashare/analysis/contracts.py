"""Strategy-specific analysis input contracts with explicit decision-time metadata."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence


@dataclass(frozen=True)
class DataVersion:
    trade_date: str
    decision_time: str
    snapshot_version: str
    source: str
    completeness_status: str
    missing_sources: tuple[str, ...] = ()
    manifest_id: str | None = None

    def __post_init__(self):
        if not self.trade_date or not self.decision_time or not self.snapshot_version:
            raise ValueError("trade_date, decision_time and snapshot_version are required")
        if self.completeness_status not in {"AVAILABLE", "PARTIAL", "MISSING"}:
            raise ValueError("completeness_status must be AVAILABLE, PARTIAL or MISSING")


@dataclass(frozen=True)
class Intraday1440Input:
    version: DataVersion
    board: str
    stock: Mapping[str, Any]
    intraday_bars: Sequence[Mapping[str, Any]]
    prior_daily_bars: Sequence[Mapping[str, Any]]

    def __post_init__(self):
        if self.version.snapshot_version != "1440":
            raise ValueError("Intraday1440Input requires snapshot_version='1440'")
        if self.version.decision_time != "14:40":
            raise ValueError("Intraday1440Input decision_time must be 14:40")


@dataclass(frozen=True)
class DailyCloseInput:
    version: DataVersion
    board: str
    stock: Mapping[str, Any]
    daily_bars_through_decision: Sequence[Mapping[str, Any]]

    def __post_init__(self):
        if self.version.snapshot_version != "1530":
            raise ValueError("DailyCloseInput requires snapshot_version='1530'")
        if self.version.decision_time != "15:30":
            raise ValueError("DailyCloseInput decision_time must be 15:30")


@dataclass(frozen=True)
class AuctionInput:
    version: DataVersion
    auction_records: Sequence[Mapping[str, Any]]
    prior_limit_up_pool: Sequence[Mapping[str, Any]]
    prior_ab_candidates: Sequence[Mapping[str, Any]]
    prior_daily_history_by_code: Mapping[str, Sequence[Mapping[str, Any]]] = field(default_factory=dict)

    def __post_init__(self):
        if self.version.snapshot_version != "0926":
            raise ValueError("AuctionInput requires snapshot_version='0926'")
        if self.version.decision_time != "09:26":
            raise ValueError("AuctionInput decision_time must be 09:26")


@dataclass(frozen=True)
class HistoricalReplayInput:
    version: DataVersion
    board: str
    decision_date: str
    daily_history_visible_at_decision: Sequence[Mapping[str, Any]]
    evaluation_horizons: tuple[int, ...] = (1, 2, 3, 5)

    def __post_init__(self):
        if self.decision_date != self.version.trade_date:
            raise ValueError("decision_date must match version.trade_date")
        if not self.evaluation_horizons or any(horizon <= 0 for horizon in self.evaluation_horizons):
            raise ValueError("evaluation_horizons must contain positive trading-session counts")
