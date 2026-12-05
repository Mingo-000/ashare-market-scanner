"""Compatibility adapters for legacy strategy record contracts.

These adapters only translate caller-owned records into pure strategy inputs.
They do not load data, apply qualification filters, or trigger workflows.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ashare.strategies.patterns import evaluate_ab_patterns
from ashare.strategies.scoring import score_afternoon_1440


def score_afternoon_record(record: Mapping[str, Any]) -> dict[str, float | None]:
    """Preserve the legacy 14:40 score_record(record) input/output contract."""
    return score_afternoon_1440(
        pattern_a=bool(record.get("pattern_A_pass")),
        pattern_b=bool(record.get("pattern_B_pass")),
        volume_multiple=record.get("today_vs_previous_day_volume_multiple"),
        ma5_deviation_pct=record.get("ma5_deviation_pct"),
        upper_shadow_ratio=record.get("upper_shadow_ratio"),
        close_position=record.get("close_position"),
        session_close=record.get("session_close", 0),
        session_open=record.get("session_open", 0),
        session_low=record.get("session_low", 0),
        lower_shadow_ratio=record.get("lower_shadow_ratio", 0),
    )


def evaluate_ab_daily_rows(
    prior_rows: list[Mapping[str, Any]],
    *,
    signal_close: float,
    close_position: float,
    a_close_position_min: float,
    b_close_position_min: float,
    b_range_max_pct: float,
) -> dict[str, float | bool]:
    """Adapt five chronological OHLCV rows, retaining legacy invalid-data arithmetic."""
    if len(prior_rows) != 5:
        return evaluate_ab_patterns(
            prior_closes=[row["close"] for row in prior_rows],
            prior_volumes=[row["volume"] for row in prior_rows],
            prior_highs=[row["high"] for row in prior_rows],
            prior_lows=[row["low"] for row in prior_rows],
            signal_close=signal_close,
            close_position=close_position,
            a_close_position_min=a_close_position_min,
            b_close_position_min=b_close_position_min,
            b_range_max_pct=b_range_max_pct,
        )
    closes=[float(row["close"]) for row in prior_rows]
    volumes=[float(row["volume"]) for row in prior_rows]
    highs=[float(row["high"]) for row in prior_rows]
    lows=[float(row["low"]) for row in prior_rows]
    try:
        return evaluate_ab_patterns(
            prior_closes=closes,
            prior_volumes=volumes,
            prior_highs=highs,
            prior_lows=lows,
            signal_close=signal_close,
            close_position=close_position,
            a_close_position_min=a_close_position_min,
            b_close_position_min=b_close_position_min,
            b_range_max_pct=b_range_max_pct,
        )
    except ValueError:
        # The legacy callers performed arithmetic directly and did not reject
        # non-finite values or non-positive mean closes. Keep that edge behavior
        # at this compatibility boundary; the pure strategy function stays strict.
        mean_first3_volume=sum(volumes[:3])/3.0
        mean_last2_volume=sum(volumes[-2:])/2.0
        contraction=mean_last2_volume<mean_first3_volume
        prior_close_weak=closes[-1]<closes[0]
        prior_mean_close=sum(closes)/5.0
        prior_range_pct=(max(highs)-min(lows))/max(prior_mean_close,0.01)*100.0
        return {
            "pattern_a": bool(prior_close_weak and contraction and close_position>=a_close_position_min),
            "pattern_b": bool(prior_range_pct<=b_range_max_pct and contraction
                              and signal_close>=prior_mean_close
                              and close_position>=b_close_position_min),
            "prior5_range_pct": prior_range_pct,
            "volume_contraction": contraction,
            "prior_close_weak": prior_close_weak,
            "prior_mean_close": prior_mean_close,
        }
