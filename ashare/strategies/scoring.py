"""Task-specific scoring rules; scores rank qualified candidates only."""
from __future__ import annotations

import math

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

def score_replay_daily(
    *,
    close_position: float,
    volume_ratio_today_vs_prev: float,
    ma5_deviation_pct: float,
    previous_volume_shrink: float,
    signal_open: float,
    signal_high: float,
    signal_low: float,
    signal_close: float,
    pattern_a: bool,
    pattern_b: bool,
) -> float:
    """Replay-only score. Keep its legacy 20/15/15/10/10 split independent."""
    vol_score = max(0, 15 - abs(volume_ratio_today_vs_prev - 1.8) * 5)
    dev_score = max(0, 15 - abs(ma5_deviation_pct - 2.5) * 3)
    contraction_score = max(0, min(15, (0.85 - previous_volume_shrink) * 20))
    body_score = max(0, min(10, (signal_close - signal_open) / (signal_high - signal_low) * 10))
    score = (
        close_position * 20
        + vol_score
        + dev_score
        + contraction_score
        + body_score
        + (5 if pattern_a else 0)
        + (5 if pattern_b else 0)
    )
    return round(score, 3)


def score_optimizer_event(event, profile_weights) -> float:
    """Optimizer-only profile score; caller owns profile selection and ranking."""
    def pct(value):
        return max(0.0, min(1.0, value))

    factors = {
        "close": pct(event["close_position"]),
        "volume": pct(1 - abs(event["volume_ratio"] - 1.8) / 3.0),
        "shrink": pct((1.15 - event["prev_volume_shrink"]) / 0.55),
        "dev": pct(1 - abs(event["ma5_deviation_pct"] - 2.5) / 7),
        "shadow": pct(1 - event["upper_shadow"]),
        "ret": pct((event["day_return_pct"] + 1) / 7),
        "board": pct(
            0.45 * event["board_breadth"] / 100
            + 0.20 * (event["board_median_return"] + 3) / 6
            + 0.20 * (event["board_trend5_pct"] + 3) / 6
            + 0.15 * (event["board_amount_change_pct"] + 50) / 100
        ),
        "market": pct(
            0.65 * event["market_breadth"] / 100
            + 0.35 * (event["market_median_return"] + 3) / 6
        ),
        "gap": pct(1 - abs((event["next_gap_pct"] or 0) - 3) / 7),
    }
    return sum(profile_weights[key] * factors[key] for key in profile_weights)
