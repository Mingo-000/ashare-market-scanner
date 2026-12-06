"""Daily-only replay strategy filters, A/B qualification and score."""
from __future__ import annotations

from ashare.strategies.adapters import evaluate_ab_daily_rows


def _limit_pct(row, board):
    is_st = str(row.get("isST", "")).strip() == "1" or "ST" in str(row.get("name", "")).upper()
    if board in ("star", "chinext"):
        return 0.20
    return 0.05 if is_st else 0.10


def evaluate_daily_replay(features: dict | None) -> dict | None:
    if features is None:
        return None
    op, hi, lo, close = (features[key] for key in ("open", "high", "low", "close"))
    previous_close = features["previous_close"]
    volume_multiple = features["volume_ratio"]
    previous_shrink = features["previous_volume_shrink"]
    deviation = features["ma5_deviation_pct"]
    upper = features["upper_shadow_ratio"]
    if not all((
        close > op, close > previous_close, 1.1 <= volume_multiple <= 3.5,
        previous_shrink <= 0.85, 0 <= deviation <= 6, upper <= 0.45, close > lo,
    )):
        return None
    ab = evaluate_ab_daily_rows(
        features["prior_five_rows"], signal_close=close,
        close_position=features["close_position"],
        a_close_position_min=0.60, b_close_position_min=0.70,
        b_range_max_pct=12.0,
    )
    pattern_a, pattern_b = ab["pattern_a"], ab["pattern_b"]
    if not (pattern_a or pattern_b):
        return None
    volume_score = max(0, 15 - abs(volume_multiple - 1.8) * 5)
    deviation_score = max(0, 15 - abs(deviation - 2.5) * 3)
    contraction_score = max(0, min(15, (0.85 - previous_shrink) * 20))
    body_score = max(0, min(10, (close - op) / (hi - lo) * 10))
    score = (
        features["close_position"] * 20 + volume_score + deviation_score
        + contraction_score + body_score + (5 if pattern_a else 0)
        + (5 if pattern_b else 0)
    )
    cap = round(previous_close * (1 + _limit_pct({"name": features.get("name", ""), "isST": features.get("isST", "")}, features["board"])) + 1e-9, 2)
    return {
        "ma5": features["ma5"], "ma5_deviation_pct": deviation,
        "volume_ratio_today_vs_prev": volume_multiple,
        "yesterday_vs_prev3_avg_volume": previous_shrink,
        "close_position": features["close_position"],
        "upper_shadow_ratio": upper, "lower_shadow_ratio": features["lower_shadow_ratio"],
        "prior5_range_pct": ab["prior5_range_pct"],
        "A": pattern_a, "B": pattern_b, "score": round(score, 3),
        "prev_close": previous_close,
        "limit_up": close >= cap - 0.011,
    }
