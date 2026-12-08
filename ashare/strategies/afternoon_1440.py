"""Intraday strategy filters, A/B classification and ranking."""
from __future__ import annotations

from ashare.strategies.adapters import evaluate_ab_daily_rows, score_afternoon_record
from ashare.strategies.scoring import score_afternoon_1440_fallback


def evaluate_intraday_strategy(features, params):
    """Apply the existing hard filters and A/B pattern rules to collected intraday features."""
    if features is None:
        return None, "missing_analysis_features"
    close = float(features["session_close"])
    open_price = float(features["session_open"])
    low = float(features["session_low"])
    previous_close = float(features["yesterday_close"])
    volume_multiple = features["today_vs_previous_day_volume_multiple"]
    shrink = features["yesterday_vs_previous_3day_avg_multiple"]
    deviation = float(features["ma5_deviation_pct"])
    upper = float(features["upper_shadow_ratio"])
    position = float(features["close_position"])
    is_st = "ST" in str(features["name"]).upper()
    limit_pct = 0.20 if features["board"] in ("star", "chinext") else (0.05 if is_st else 0.10)
    limit_price = round(previous_close * (1 + limit_pct) + 1e-9, 2)
    limit_up = close >= limit_price - 0.011
    decision_time = str(features.get("decision_time") or "采集截止")
    checks = [
        (f"阳线（{decision_time}价格>当日开盘）", close > open_price),
        ("收盘高于昨收", close > previous_close),
        ("当日截至采集时间累计成交量/前一交易日全天成交量1.1–3.5倍",
         volume_multiple is not None and params["today_vs_prevday_min"] <= volume_multiple <= params["today_vs_prevday_max"]),
        ("昨日成交量/此前3个交易日全天均量≤0.85",
         shrink is not None and shrink <= params["yesterday_volume_ratio_max"]),
        ("MA5乖离率0%–6%", params["ma5_deviation_min"] <= deviation <= params["ma5_deviation_max"]),
        ("上影线比例≤45%", upper <= params["upper_shadow_ratio_max"]),
        ("收盘价高于当日最低价", close > low),
    ]
    first_failed = next((label for label, passed in checks if not passed), "")
    base_pass = not first_failed
    ab = evaluate_ab_daily_rows(
        features["prior_five_daily_rows"], signal_close=close,
        close_position=position,
        a_close_position_min=params["close_position_a_min"],
        b_close_position_min=params["close_position_b_min"],
        b_range_max_pct=params["b_range_max_pct"],
    )
    pattern_a = bool(base_pass and ab["pattern_a"])
    pattern_b = bool(base_pass and ab["pattern_b"])
    types = (["A"] if pattern_a else []) + (["B"] if pattern_b else [])
    if limit_up:
        types.append("涨停")
    if base_pass and not (pattern_a or pattern_b):
        first_failed = "A/B形态条件未通过"
    record = {key: value for key, value in features.items() if key != "prior_five_daily_rows"}
    record.update({
        "base_pass": base_pass, "pattern_A_pass": pattern_a, "pattern_B_pass": pattern_b,
        "limit_up_at_target": limit_up, "limit_up_price": limit_price, "limit_pct": limit_pct,
        "final_candidate": bool(pattern_a or pattern_b), "first_failed_filter": first_failed,
        "strategy_status": "PASS" if (pattern_a or pattern_b) else "FAIL", "types": types,
        "pattern": "；".join(
            (["A类：近期走弱缩量后探底回升"] if pattern_a else [])
            + (["B类：区间缩量整理后转强"] if pattern_b else [])
            + ([f"{decision_time}时点处于涨停价"] if limit_up else [])
        ),
    })
    try:
        record.update(score_afternoon_record(record))
    except ValueError:
        record.update(score_record(record))
    return record, "candidate" if (pattern_a or pattern_b) else (first_failed or "base_filter_not_met")


def score_record(record):
    """Legacy function name; implementation is centralized in scoring.py."""
    return score_afternoon_1440_fallback(record)
