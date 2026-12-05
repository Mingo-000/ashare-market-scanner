"""Pure price and candlestick features.

Functions in this module do not load data, infer dates, or apply strategy rules.
Callers must pass an explicit window ending at the intended signal timestamp.
"""
from __future__ import annotations

import math
from collections.abc import Sequence


def _finite(value: float, name: str) -> float:
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{name} must be finite")
    return result


def candle_metrics(open_price: float, high: float, low: float, close: float) -> dict[str, float]:
    """Return range, body, upper/lower shadow and close-position ratios for one bar."""
    op = _finite(open_price, "open")
    hi = _finite(high, "high")
    lo = _finite(low, "low")
    cl = _finite(close, "close")
    span = hi - lo
    if span <= 0:
        raise ValueError("high must be greater than low")
    return {
        "range": span,
        "body_ratio": abs(cl - op) / span,
        "upper_shadow_ratio": (hi - max(op, cl)) / span,
        "lower_shadow_ratio": (min(op, cl) - lo) / span,
        "close_position": (cl - lo) / span,
    }


def moving_average(values: Sequence[float], window: int) -> float:
    """Arithmetic moving average; requires exactly the requested trailing window."""
    if not isinstance(window, int) or window <= 0:
        raise ValueError("window must be a positive integer")
    if len(values) < window:
        raise ValueError(f"need {window} values, received {len(values)}")
    sample = [_finite(value, "moving-average input") for value in values[-window:]]
    return sum(sample) / window


def moving_average_with_signal(
    prior_closes: Sequence[float], signal_price: float, window: int = 5
) -> float:
    """MA ending at a signal-time price, using only the preceding window-1 closes."""
    if not isinstance(window, int) or window <= 0:
        raise ValueError("window must be a positive integer")
    needed = window - 1
    if len(prior_closes) < needed:
        raise ValueError(f"need {needed} prior closes, received {len(prior_closes)}")
    sample = [_finite(value, "prior close") for value in prior_closes[-needed:]] if needed else []
    sample.append(_finite(signal_price, "signal price"))
    return sum(sample) / window


def deviation_pct(price: float, reference: float) -> float:
    """Percentage deviation of price from a positive reference value."""
    value = _finite(price, "price")
    base = _finite(reference, "reference")
    if base <= 0:
        raise ValueError("reference must be positive")
    return (value / base - 1.0) * 100.0


def prior_range_pct(highs: Sequence[float], lows: Sequence[float], closes: Sequence[float]) -> float:
    """Range percentage: (max(high)-min(low))/mean(close)*100."""
    if not highs or len(highs) != len(lows) or len(highs) != len(closes):
        raise ValueError("highs, lows and closes must have the same non-zero length")
    hi = [_finite(value, "high") for value in highs]
    lo = [_finite(value, "low") for value in lows]
    cl = [_finite(value, "close") for value in closes]
    mean_close = sum(cl) / len(cl)
    if mean_close <= 0:
        raise ValueError("mean close must be positive")
    return (max(hi) - min(lo)) / mean_close * 100.0


def daily_return_pct(close: float, previous_close: float) -> float:
    """Simple close-to-close percentage return."""
    current = _finite(close, "close")
    previous = _finite(previous_close, "previous_close")
    if previous <= 0:
        raise ValueError("previous_close must be positive")
    return (current / previous - 1.0) * 100.0
