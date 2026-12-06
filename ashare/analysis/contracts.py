"""Strategy-specific analysis input contracts.

Each task carries its own decision cutoff and source-version metadata. These
contracts intentionally avoid a universal, oversized input payload.
"""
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


@dataclass(frozen=True)
class Intraday1440Input:
    version: DataVersion
    board: str
    stock: Mapping[str, Any]
    intraday_bars: Sequence[Mapping[str, Any]]
    prior_daily_bars: Sequence[Mapping[str, Any]]


@dataclass(frozen=True)
class DailyCloseInput:
    version: DataVersion
    board: str
    stock: Mapping[str, Any]
    daily_bars_through_decision: Sequence[Mapping[str, Any]]


@dataclass(frozen=True)
class AuctionInput:
    version: DataVersion
    auction_records: Sequence[Mapping[str, Any]]
    prior_limit_up_pool: Sequence[Mapping[str, Any]]
    prior_ab_candidates: Sequence[Mapping[str, Any]]
    prior_daily_history_by_code: Mapping[str, Sequence[Mapping[str, Any]]] = field(default_factory=dict)


@dataclass(frozen=True)
class HistoricalReplayInput:
    version: DataVersion
    board: str
    decision_date: str
    daily_history_visible_at_decision: Sequence[Mapping[str, Any]]
    evaluation_horizons: tuple[int, ...] = (1, 2, 3, 5)
