"""Task-specific scoring rules; scores rank qualified candidates only."""
from __future__ import annotations

import math
from typing import Any


def score_afternoon_1440(
    *,
    pattern_a: bool,
    pattern_b: bool,
    volume_multiple: float | None,
    ma5_deviation_pct: float | None,
    upper_shadow_ratio: float | None,
    close_position: float | None,
    session_close: float = 0.0,
    session_open: float = 0.0,
    session_low: float = 0.0,
    lower_shadow_ratio: float = 0.0,
) -> dict[str, float | None]:
    """Reproduce the 14:40 strategy's provisional 100-point score.

    This score never changes hard-filter or A/B qualification. Its component
    weights and calculation are intentionally task-specific and must not be
    reused for daily replay or parameter optimization.
    """
    required = (volume_multiple, ma5_deviation_pct, upper_shadow_ratio, close_position)
    keys = ("score_shape", "score_volume", "score_ma5", "score_candle",
            "score_price", "score_total")
    if any(value is None for value in required):
        return {key: None for key in keys}

    vol, dev, upper, position = map(float, required)
    close, op, low, lower = map(
        float, (session_close, session_open, session_low, lower_shadow_ratio)
    )
    values = (vol, dev, upper, position, close, op, low, lower)
    if not all(math.isfinite(value) for value in values):
        raise ValueError("score inputs must be finite")

    shape = 30.0 if pattern_a and pattern_b else (
        26.0 if pattern_a else (24.0 if pattern_b else 0.0)
    )
    volume = 25.0 * max(0.0, 1.0 - abs(vol - 2.0) / 1.5)
    ma5 = 20.0 * max(0.0, 1.0 - abs(dev - 2.0) / 4.0)
    bullish = 5.0 if close > op else 0.0
    upper_score = 5.0 * max(0.0, 1.0 - upper / 0.45)
    rebound = 2.5 if close > low else 0.0
    lower_score = 2.5 * max(0.0, 1.0 - lower / 0.5)
    candle = bullish + upper_score + rebound + lower_score
    price = 10.0 * min(1.0, max(0.0, position))

    parts = [round(value, 2) for value in (shape, volume, ma5, candle, price)]
    return {
        "score_shape": parts[0],
        "score_volume": parts[1],
        "score_ma5": parts[2],
        "score_candle": parts[3],
        "score_price": parts[4],
        "score_total": round(sum(parts), 2),
    }
