"""Daily-only replay strategy filters, A/B qualification and score."""
from __future__ import annotations

from ashare.strategies.adapters import evaluate_ab_daily_rows
from ashare.strategies.parameters import load_parameters
from ashare.strategies.scoring import score_replay_daily


def _limit_pct(row, board):
    is_st = str(row.get("isST", "")).strip() == "1" or "ST" in str(row.get("name", "")).upper()
    if board in ("star", "chinext"):
        return 0.20
    return 0.05 if is_st else 0.10


def evaluate_daily_replay(features: dict | None, params=None) -> dict | None:
    if features is None:
        return None
    params = dict(params) if params is not None else load_parameters("daily_replay")
    op, hi, lo, close = (features[key] for key in ("open", "high", "low", "close"))
    previous_close = features["previous_close"]
    volume_multiple = features["volume_ratio"]
    previous_shrink = features["previous_volume_shrink"]
    deviation = features["ma5_deviation_pct"]
    upper = features["upper_shadow_ratio"]
    if not all((
        close > op, close > previous_close,
        params["today_vs_prevday_min"] <= volume_multiple <= params["today_vs_prevday_max"],
        previous_shrink <= params["previous_volume_shrink_max"],
        params["ma5_deviation_min"] <= deviation <= params["ma5_deviation_max"],
        upper <= params["upper_shadow_ratio_max"], close > lo,
    )):
        return None
    ab = evaluate_ab_daily_rows(
        features["prior_five_rows"], signal_close=close,
        close_position=features["close_position"],
        a_close_position_min=params["close_position_a_min"],
        b_close_position_min=params["close_position_b_min"],
        b_range_max_pct=params["b_range_max_pct"],
    )
    pattern_a, pattern_b = ab["pattern_a"], ab["pattern_b"]
    if not (pattern_a or pattern_b):
        return None
    score = score_replay_daily(
        close_position=features["close_position"],
        volume_ratio_today_vs_prev=volume_multiple,
        ma5_deviation_pct=deviation,
        previous_volume_shrink=previous_shrink,
        signal_open=op, signal_high=hi, signal_low=lo, signal_close=close,
        pattern_a=pattern_a, pattern_b=pattern_b,
    )
    cap = round(previous_close * (1 + _limit_pct({"name": features.get("name", ""), "isST": features.get("isST", "")}, features["board"])) + 1e-9, 2)
    return {
        "ma5": features["ma5"], "ma5_deviation_pct": deviation,
        "volume_ratio_today_vs_prev": volume_multiple,
        "yesterday_vs_prev3_avg_volume": previous_shrink,
        "close_position": features["close_position"],
        "upper_shadow_ratio": upper, "lower_shadow_ratio": features["lower_shadow_ratio"],
        "prior5_range_pct": ab["prior5_range_pct"],
        "A": pattern_a, "B": pattern_b, "score": score,
        "prev_close": previous_close, "limit_up": close >= cap - 0.011,
    }
