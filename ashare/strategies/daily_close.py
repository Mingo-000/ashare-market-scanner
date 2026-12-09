"""15:30 close strategy qualification, separated from market feature extraction."""
from ashare.strategies.adapters import evaluate_ab_daily_rows


def _daily_limit_ratio(board: str, trade_date: str) -> float:
    """Normal daily price-limit ratio for the four supported boards."""
    if board in ("main_sh", "main_sz"):
        return 0.10
    if board == "star":
        return 0.20
    if board == "chinext":
        return 0.20 if trade_date >= "2020-08-24" else 0.10
    raise ValueError(f"Unsupported board for daily-close strategy: {board!r}")


def evaluate_daily_close(features, params):
    """Apply A/B-pattern and board-specific closing-limit-up rules."""
    if features is None:
        return None, "missing_analysis_features"
    name = str(features["name"])
    if "ST" in name.upper() or "退" in name:
        return None, "excluded_st_delisting"
    board = str(features["board"])
    previous_close = float(features["previous_close"])
    close = float(features["close"])
    limit_ratio = _daily_limit_ratio(board, str(features["trade_date"]))
    limit_price = round(previous_close * (1.0 + limit_ratio) + 1e-9, 2)
    if abs(close - limit_price) > 0.011:
        return None, "not_close_limit_up"
    base = (
        close > float(features["open"])
        and close > previous_close
        and params["today_vs_prevday_min"] <= features["volume_ratio"] <= params["today_vs_prevday_max"]
        and features["yesterday_volume_ratio"] is not None
        and features["yesterday_volume_ratio"] <= params["yesterday_volume_ratio_max"]
        and params["ma5_deviation_min"] <= features["ma5_deviation_pct"] <= params["ma5_deviation_max"]
        and features["upper_shadow_ratio"] <= params["upper_shadow_ratio_max"]
        and close > float(features["low"])
    )
    ab = evaluate_ab_daily_rows(
        features["prior_five_daily_rows"], signal_close=close,
        close_position=features["close_position"],
        a_close_position_min=params["close_position_a_min"],
        b_close_position_min=params["close_position_b_min"],
        b_range_max_pct=params["b_range_max_pct"],
    )
    pattern_a = bool(base and ab["pattern_a"])
    pattern_b = bool(base and ab["pattern_b"])
    types = (["A"] if pattern_a else []) + (["B"] if pattern_b else []) + ["涨停"]
    return ({
        "signal_date": features["trade_date"], "board": board,
        "board_name": features["board_name"], "code": features["code"],
        "name": name, "types": types, "pattern_A": pattern_a,
        "pattern_B": pattern_b, "limit_up_close": True,
        "open": features["open"], "high": features["high"], "low": features["low"],
        "close": close, "volume": features["volume"],
        "previous_close": previous_close, "limit_price": limit_price,
        "volume_ratio": features["volume_ratio"],
        "yesterday_volume_ratio": features["yesterday_volume_ratio"],
        "ma5": features["ma5"], "ma5_deviation_pct": features["ma5_deviation_pct"],
        "close_position": features["close_position"],
        "upper_shadow_ratio": features["upper_shadow_ratio"],
        "pattern": "；".join(
            (["A：近期走弱缩量后探底回升"] if pattern_a else [])
            + (["B：区间缩量整理后转强"] if pattern_b else [])
            + ["收盘涨停"]
        ),
    }, "candidate" if pattern_a or pattern_b else "limit_up_only")
