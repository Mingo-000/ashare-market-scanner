"""Pure cross-sectional market and board features.

These functions reproduce the current optimize_daily_v3.py semantics.
They do not load market data, align stock universes, or apply strategy filters.
"""
from __future__ import annotations

import math
from collections.abc import Sequence


def _finite(value: float, name: str) -> float:
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{name} must be finite")
    return result


def _positive(value: float, name: str) -> float:
    result = _finite(value, name)
    if result <= 0:
        raise ValueError(f"{name} must be positive")
    return result


def breadth_pct(returns_pct: Sequence[float]) -> float:
    """Percentage of valid stock returns strictly greater than zero; empty -> 0."""
    values = [_finite(value, "return") for value in returns_pct]
    return 100.0 * sum(value > 0 for value in values) / len(values) if values else 0.0


def upper_median(values: Sequence[float]) -> float:
    """Legacy median: sorted[len(values)//2], i.e. upper middle for even N."""
    sample = sorted(_finite(value, "sample") for value in values)
    if not sample:
        return 0.0
    return sample[len(sample) // 2]


def arithmetic_mean(values: Sequence[float], *, empty_default: float = 0.0) -> float:
    """Arithmetic mean with an explicit legacy-compatible empty default."""
    default = _finite(empty_default, "empty_default")
    sample = [_finite(value, "sample") for value in values]
    return sum(sample) / len(sample) if sample else default


def mean_volume_ratio(ratios: Sequence[float], *, empty_default: float = 1.0) -> float:
    """Arithmetic mean of valid individual stock volume ratios; empty -> 1."""
    default = _positive(empty_default, "empty_default")
    sample = [_positive(value, "volume_ratio") for value in ratios]
    return sum(sample) / len(sample) if sample else default


def legacy_amount_change_pct(
    current_amounts: Sequence[float], previous_amounts: Sequence[float]
) -> float:
    """Reproduce v3's amount-change calculation without claiming matched cohorts.

    The caller supplies the current-day sum inputs and previous-day sum inputs
    separately. In the legacy builder, current amounts include all stocks with
    a valid current row, while previous amounts include only those also having
    a previous-day row. This function intentionally does not reconcile them.
    """
    current = sum(_finite(value, "current_amount") for value in current_amounts)
    previous = sum(_finite(value, "previous_amount") for value in previous_amounts)
    if previous <= 0:
        return 0.0
    return (current / previous - 1.0) * 100.0


def legacy_five_session_trend(daily_returns: Sequence[Sequence[float]]) -> float:
    """Mean of available daily upper medians over the latest five sessions.

    A session with no valid returns is skipped. Fewer than five supplied
    sessions returns 0, matching optimize_daily_v3.py's i < 4 behavior.
    """
    if len(daily_returns) < 5:
        return 0.0
    medians = []
    for session in daily_returns[-5:]:
        values = [_finite(value, "daily_return") for value in session]
        if values:
            medians.append(upper_median(values))
    return arithmetic_mean(medians, empty_default=0.0)


def market_return_summary(returns_pct: Sequence[float]) -> dict[str, float | int]:
    """Return legacy breadth, upper median, arithmetic mean and valid count."""
    values = [_finite(value, "return") for value in returns_pct]
    return {
        "breadth_pct": breadth_pct(values),
        "median_return_pct": upper_median(values),
        "mean_return_pct": arithmetic_mean(values),
        "valid_stock_count": len(values),
    }
