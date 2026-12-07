"""Research-owned scoring for parameter-search experiments."""
from __future__ import annotations


def score_optimizer_event(event, profile_weights) -> float:
    """Optimizer-only profile score; profile selection and ranking remain research-owned."""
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
