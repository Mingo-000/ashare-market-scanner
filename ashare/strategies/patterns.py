"""Pure A/B pattern qualification, matching the legacy five-session formulas."""
from __future__ import annotations
import math
from collections.abc import Sequence

from ashare.features.daily_price import prior_range_pct as calculate_prior_range_pct


def _finite_sample(values: Sequence[float], name: str) -> list[float]:
    if len(values) != 5:
        raise ValueError(f"{name} must contain exactly five completed sessions")
    result = [float(value) for value in values]
    if not all(math.isfinite(value) for value in result):
        raise ValueError(f"{name} values must be finite")
    return result


def evaluate_ab_patterns(
    *,
    prior_closes: Sequence[float],
    prior_volumes: Sequence[float],
    prior_highs: Sequence[float],
    prior_lows: Sequence[float],
    signal_close: float,
    close_position: float,
    a_close_position_min: float,
    b_close_position_min: float,
    b_range_max_pct: float,
) -> dict[str, float | bool]:
    """Evaluate raw A/B tags on exactly five prior completed sessions.

    A: last prior close < first prior close; mean volume of last two prior
    sessions < mean volume of first three; signal close-position >= A threshold.
    B: prior range / prior mean close <= range threshold; same 2-vs-3 volume
    contraction; signal close >= prior mean close; close-position >= B threshold.
    No task-specific base filters, scoring, limit-up or selection are applied.
    """
    closes = _finite_sample(prior_closes, "prior_closes")
    volumes = _finite_sample(prior_volumes, "prior_volumes")
    highs = _finite_sample(prior_highs, "prior_highs")
    lows = _finite_sample(prior_lows, "prior_lows")
    current, position, a_min, b_min, range_max = map(
        float, (signal_close, close_position, a_close_position_min,
                b_close_position_min, b_range_max_pct)
    )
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
        "pattern_b": bool(
            prior_range_pct <= range_max and contraction
            and current >= mean_close and position >= b_min
        ),
        "prior5_range_pct": prior_range_pct,
        "volume_contraction": contraction,
        "prior_close_weak": closes[-1] < closes[0],
        "prior_mean_close": mean_close,
    }
