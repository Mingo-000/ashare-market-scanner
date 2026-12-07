"""Strategy-specific scoring rules; scores rank qualified candidates only."""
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
    """Existing provisional 100-point 14:40 score; never changes qualification."""
    required = (volume_multiple, ma5_deviation_pct, upper_shadow_ratio, close_position)
    keys = ("score_shape", "score_volume", "score_ma5", "score_candle", "score_price", "score_total")
    if any(value is None for value in required):
        return {key: None for key in keys}
    vol, dev, upper, position = map(float, required)
    close, op, low, lower = map(float, (session_close, session_open, session_low, lower_shadow_ratio))
    if not all(math.isfinite(value) for value in (vol, dev, upper, position, close, op, low, lower)):
        raise ValueError("score inputs must be finite")
    shape = 30.0 if pattern_a and pattern_b else (26.0 if pattern_a else (24.0 if pattern_b else 0.0))
    volume = 25.0 * max(0.0, 1.0 - abs(vol - 2.0) / 1.5)
    ma5 = 20.0 * max(0.0, 1.0 - abs(dev - 2.0) / 4.0)
    candle = (5.0 if close > op else 0.0) + 5.0 * max(0.0, 1.0 - upper / 0.45)
    candle += (2.5 if close > low else 0.0) + 2.5 * max(0.0, 1.0 - lower / 0.5)
    price = 10.0 * min(1.0, max(0.0, position))
    parts = [round(value, 2) for value in (shape, volume, ma5, candle, price)]
    return {
        "score_shape": parts[0], "score_volume": parts[1], "score_ma5": parts[2],
        "score_candle": parts[3], "score_price": parts[4],
        "score_total": round(sum(parts), 2),
    }


def score_afternoon_1440_fallback(record) -> dict[str, float | None]:
    """Legacy fallback formula retained in one strategy-owned location."""
    volume = record.get("today_vs_previous_day_volume_multiple")
    deviation = record.get("ma5_deviation_pct")
    upper = record.get("upper_shadow_ratio")
    position = record.get("close_position")
    keys = ("score_shape", "score_volume", "score_ma5", "score_candle", "score_price", "score_total")
    if any(value is None for value in (volume, deviation, upper, position)):
        return {key: None for key in keys}
    shape = 30.0 if record.get("pattern_A_pass") and record.get("pattern_B_pass") else (
        26.0 if record.get("pattern_A_pass") else (24.0 if record.get("pattern_B_pass") else 0.0)
    )
    volume_score = 25.0 * max(0.0, 1.0 - abs(float(volume) - 2.0) / 1.5)
    ma5_score = 20.0 * max(0.0, 1.0 - abs(float(deviation) - 2.0) / 4.0)
    bullish = 5.0 if record.get("session_close", 0) > record.get("session_open", 0) else 0.0
    upper_score = 5.0 * max(0.0, 1.0 - float(upper) / 0.45)
    rebound = 2.5 if record.get("session_close", 0) > record.get("session_low", 0) else 0.0
    lower_score = 2.5 * max(0.0, 1.0 - float(record.get("lower_shadow_ratio", 0)) / 0.5)
    candle_score = bullish + upper_score + rebound + lower_score
    price_score = 10.0 * min(1.0, max(0.0, float(position)))
    parts = [round(value, 2) for value in (shape, volume_score, ma5_score, candle_score, price_score)]
    return dict(zip(keys, parts + [round(sum(parts), 2)]))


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
    """Replay-only score; remains independent of the live 14:40 score."""
    vol_score = max(0, 15 - abs(volume_ratio_today_vs_prev - 1.8) * 5)
    dev_score = max(0, 15 - abs(ma5_deviation_pct - 2.5) * 3)
    contraction_score = max(0, min(15, (0.85 - previous_volume_shrink) * 20))
    body_score = max(0, min(10, (signal_close - signal_open) / (signal_high - signal_low) * 10))
    score = close_position * 20 + vol_score + dev_score + contraction_score + body_score
    score += (5 if pattern_a else 0) + (5 if pattern_b else 0)
    return round(score, 3)
