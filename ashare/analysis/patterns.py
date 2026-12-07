"""A/B five-session pattern feature identification for analysis and research."""
from __future__ import annotations
import math
from collections.abc import Mapping, Sequence
from ashare.features.daily_price import prior_range_pct as calculate_prior_range_pct

def _finite_sample(values: Sequence[float], name: str) -> list[float]:
    if len(values) != 5:
        raise ValueError(f"{name} must contain exactly five completed sessions")
    result = [float(value) for value in values]
    if not all(math.isfinite(value) for value in result):
        raise ValueError(f"{name} values must be finite")
    return result

def evaluate_ab_patterns(*, prior_closes, prior_volumes, prior_highs, prior_lows,
                         signal_close, close_position, a_close_position_min,
                         b_close_position_min, b_range_max_pct):
    """Return raw A/B tags and intermediate facts; no eligibility or scoring."""
    closes = _finite_sample(prior_closes, "prior_closes")
    volumes = _finite_sample(prior_volumes, "prior_volumes")
    highs = _finite_sample(prior_highs, "prior_highs")
    lows = _finite_sample(prior_lows, "prior_lows")
    current, position, a_min, b_min, range_max = map(
        float, (signal_close, close_position, a_close_position_min,
                b_close_position_min, b_range_max_pct))
    if not all(math.isfinite(v) for v in (current, position, a_min, b_min, range_max)):
        raise ValueError("signal values and pattern thresholds must be finite")
    mean_first3_volume = sum(volumes[:3]) / 3.0
    mean_last2_volume = sum(volumes[-2:]) / 2.0
    contraction = mean_last2_volume < mean_first3_volume
    weak = closes[-1] < closes[0] and contraction
    mean_close = sum(closes) / 5.0
    prior_range_pct = calculate_prior_range_pct(highs, lows, closes)
    return {
        "pattern_a": bool(weak and position >= a_min),
        "pattern_b": bool(prior_range_pct <= range_max and contraction and current >= mean_close and position >= b_min),
        "prior5_range_pct": prior_range_pct, "volume_contraction": contraction,
        "prior_close_weak": closes[-1] < closes[0], "prior_mean_close": mean_close,
    }

def evaluate_ab_daily_rows(prior_rows: list[Mapping], *, signal_close, close_position,
                           a_close_position_min, b_close_position_min, b_range_max_pct):
    """Map five chronological daily rows to A/B facts, retaining legacy edge arithmetic."""
    if len(prior_rows) != 5:
        return evaluate_ab_patterns(
            prior_closes=[row["close"] for row in prior_rows],
            prior_volumes=[row["volume"] for row in prior_rows],
            prior_highs=[row["high"] for row in prior_rows],
            prior_lows=[row["low"] for row in prior_rows],
            signal_close=signal_close, close_position=close_position,
            a_close_position_min=a_close_position_min, b_close_position_min=b_close_position_min,
            b_range_max_pct=b_range_max_pct)
    closes=[float(row["close"]) for row in prior_rows]
    volumes=[float(row["volume"]) for row in prior_rows]
    highs=[float(row["high"]) for row in prior_rows]
    lows=[float(row["low"]) for row in prior_rows]
    try:
        return evaluate_ab_patterns(
            prior_closes=closes, prior_volumes=volumes, prior_highs=highs, prior_lows=lows,
            signal_close=signal_close, close_position=close_position,
            a_close_position_min=a_close_position_min, b_close_position_min=b_close_position_min,
            b_range_max_pct=b_range_max_pct)
    except ValueError:
        mean_first3_volume=sum(volumes[:3])/3.0
        mean_last2_volume=sum(volumes[-2:])/2.0
        contraction=mean_last2_volume<mean_first3_volume
        prior_close_weak=closes[-1]<closes[0]
        prior_mean_close=sum(closes)/5.0
        prior_range_pct=(max(highs)-min(lows))/max(prior_mean_close,0.01)*100.0
        return {
            "pattern_a": bool(prior_close_weak and contraction and close_position>=a_close_position_min),
            "pattern_b": bool(prior_range_pct<=b_range_max_pct and contraction and signal_close>=prior_mean_close and close_position>=b_close_position_min),
            "prior5_range_pct": prior_range_pct, "volume_contraction": contraction,
            "prior_close_weak": prior_close_weak, "prior_mean_close": prior_mean_close,
        }
