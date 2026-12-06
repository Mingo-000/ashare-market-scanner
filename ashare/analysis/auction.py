"""Daily-bar context features used by next-session auction strategies.

Inputs are chronological daily OHLCV rows ending on the prior trading day.
BaoStock daily volume is in shares; AKShare auction volume is normalized from
lots to shares by the strategy adapter before ratios are calculated.
"""
from __future__ import annotations

import math
from collections.abc import Mapping, Sequence

from ashare.features.daily_price import candle_metrics, moving_average_with_signal, deviation_pct
from ashare.analysis.contracts import AuctionInput


def _number(row: Mapping, key: str) -> float:
    value = float(row[key])
    if not math.isfinite(value):
        raise ValueError(f"{key} must be finite")
    return value


def build_prior_day_metrics(daily_rows: Sequence[Mapping]) -> dict:
    """Calculate prior-day A/B inputs and base-filter metrics from six bars."""
    if len(daily_rows) < 6:
        raise ValueError("need five sessions before the prior-day signal bar")
    sample = list(daily_rows[-6:])
    prior, signal = sample[:-1], sample[-1]
    opens = [_number(row, "open") for row in sample]
    highs = [_number(row, "high") for row in sample]
    lows = [_number(row, "low") for row in sample]
    closes = [_number(row, "close") for row in sample]
    volumes = [_number(row, "volume") for row in sample]
    if any(value <= 0 for value in closes + volumes):
        raise ValueError("daily closes and volumes must be positive")
    if any(hi <= lo for hi, lo in zip(highs, lows)):
        raise ValueError("daily high must exceed low")

    candle = candle_metrics(opens[-1], highs[-1], lows[-1], closes[-1])
    ma5 = moving_average_with_signal(closes[:-1][-4:], closes[-1], window=5)
    if ma5 <= 0:
        raise ValueError("prior-day MA5 must be positive")
    previous3_average = sum(volumes[-4:-1]) / 3.0
    if previous3_average <= 0:
        raise ValueError("three-session average volume must be positive")
    return {
        "signal_open": opens[-1],
        "signal_high": highs[-1],
        "signal_low": lows[-1],
        "signal_close": closes[-1],
        "signal_volume_shares": volumes[-1],
        "previous_close": closes[-2],
        "volume_multiple": volumes[-1] / volumes[-2],
        "previous_volume_shrink": volumes[-2] / previous3_average,
        "ma5": ma5,
        "ma5_deviation_pct": deviation_pct(closes[-1], ma5),
        **candle,
        "prior_closes": closes[:-1],
        "prior_volumes": volumes[:-1],
        "prior_highs": highs[:-1],
        "prior_lows": lows[:-1],
    }


def analyze_auction_input(request: AuctionInput) -> dict:
    """Build prior-session daily features for each stock in a 09:26 auction request."""
    if request.version.snapshot_version != "0926" or request.version.decision_time != "09:26":
        raise ValueError("auction analysis requires the 09:26 source snapshot contract")
    metrics = {}
    rejected = {}
    for code, rows in request.prior_daily_history_by_code.items():
        try:
            if any(str(row.get("date", ""))[:10] >= request.version.trade_date for row in rows):
                raise ValueError("prior daily history contains a row on or after the auction trade date")
            metrics[str(code)] = build_prior_day_metrics(rows)
        except (KeyError, TypeError, ValueError) as exc:
            rejected[str(code)] = str(exc)
    return {
        "trade_date": request.version.trade_date,
        "decision_time": request.version.decision_time,
        "snapshot_version": request.version.snapshot_version,
        "source": request.version.source,
        "completeness_status": request.version.completeness_status,
        "prior_day_metrics": metrics,
        "rejected_prior_history": rejected,
        "auction_record_count": len(request.auction_records),
        "prior_limit_up_pool_count": len(request.prior_limit_up_pool),
        "prior_ab_candidate_count": len(request.prior_ab_candidates),
    }
