"""14:40 intraday feature extraction only; no candidate rules, A/B tags or scoring."""
from __future__ import annotations

import pandas as pd
from ashare.analysis.contracts import Intraday1440Input
from ashare.features.daily_price import candle_metrics, deviation_pct, moving_average_with_signal
from ashare.features.volume import previous_volume_vs_prior3_average, volume_ratio

BOARDS = {"main_sh": "沪市主板", "main_sz": "深市主板", "chinext": "创业板", "star": "科创板"}


def extract_intraday_features(request, bars=None, hist=None, trade_date=None, target_time="14:40"):
    """Return the 14:40 data feature snapshot, strictly excluding future bars.

    Production callers pass Intraday1440Input; positional arguments remain
    available for isolated legacy unit fixtures during this staged migration.
    """
    if isinstance(request, Intraday1440Input):
        stock = request.stock
        bars = request.intraday_bars
        hist = pd.DataFrame(request.prior_daily_bars)
        trade_date = request.version.trade_date
        target_time = request.version.decision_time
    else:
        stock = request
    day = [
        bar for bar in bars
        if bar["dt"].strftime("%Y-%m-%d") == trade_date
        and bar["dt"].strftime("%H:%M") <= target_time
    ]
    target = [bar for bar in day if bar["dt"].strftime("%H:%M") == target_time]
    if not target:
        return None, "missing_target_bar"
    if hist is None or hist.empty:
        return None, "insufficient_daily_history"
    history = hist[pd.to_datetime(hist["date"], errors="coerce") < pd.Timestamp(trade_date)].copy()
    if len(history) < 25:
        return None, "insufficient_daily_history_for_ma25"
    history = history.sort_values("date").reset_index(drop=True)
    previous = history.iloc[-1]
    signal_bar = target[-1]
    session_open = float(day[0]["open"])
    session_high = max(float(item["high"]) for item in day)
    session_low = min(float(item["low"]) for item in day)
    session_close = float(signal_bar["close"])
    today_volume_raw = sum(float(item["volume"]) for item in day)
    volume_factor = 1 if stock["board"] == "star" else 100
    today_volume = today_volume_raw * volume_factor
    if session_high <= session_low:
        return None, "invalid_intraday_range"
    previous_volume = float(previous["volume"])
    previous3_average = float(history["volume"].iloc[:-1].tail(3).mean())
    if previous_volume <= 0 or previous3_average <= 0 or today_volume <= 0:
        volume_multiple = None
        previous_shrink = None
    else:
        try:
            volume_multiple = volume_ratio(today_volume, previous_volume)
        except ValueError:
            volume_multiple = today_volume / previous_volume
        try:
            previous_shrink = previous_volume_vs_prior3_average(history["volume"].tail(4).tolist())
        except ValueError:
            previous_shrink = previous_volume / previous3_average
    try:
        prior_closes = history["close"].tolist()
        ma5 = moving_average_with_signal(prior_closes, session_close, window=5)
        ma10 = moving_average_with_signal(prior_closes, session_close, window=10)
        ma25 = moving_average_with_signal(prior_closes, session_close, window=25)
        deviation = deviation_pct(session_close, ma5) if ma5 > 0 else 999
        candle = candle_metrics(session_open, session_high, session_low, session_close)
        close_position = candle["close_position"]
        lower_shadow = candle["lower_shadow_ratio"]
        upper_shadow = candle["upper_shadow_ratio"]
    except ValueError:
        prior_closes = history["close"].tolist()
        ma5 = (float(history["close"].tail(4).sum()) + session_close) / 5
        ma10 = (float(history["close"].tail(9).sum()) + session_close) / 10
        ma25 = (float(history["close"].tail(24).sum()) + session_close) / 25
        deviation = (session_close / ma5 - 1) * 100 if ma5 > 0 else 999
        candle_range = session_high - session_low
        close_position = (session_close - session_low) / candle_range
        lower_shadow = (min(session_open, session_close) - session_low) / candle_range
        upper_shadow = (session_high - max(session_open, session_close)) / candle_range
    return ({
        "trade_date": trade_date,
        "decision_time": target_time,
        "board": stock["board"],
        "board_name": BOARDS[stock["board"]],
        "code": stock["code"],
        "name": stock["name"],
        "bar_time": trade_date + " " + target_time,
        "bar_open": signal_bar["open"], "bar_high": signal_bar["high"],
        "bar_low": signal_bar["low"], "bar_close": signal_bar["close"],
        "bar_volume": signal_bar["volume"] * volume_factor,
        "bar_volume_raw": signal_bar["volume"],
        "intraday_volume_factor": volume_factor,
        "session_open": session_open, "session_high": session_high,
        "session_low": session_low, "session_close": session_close,
        "today_cum_volume_to_1440": today_volume,
        "today_cum_volume_raw": today_volume_raw,
        "today_vs_previous_day_volume_multiple": volume_multiple,
        "previous_day_full_volume": previous_volume,
        "yesterday_close": float(previous["close"]),
        "previous_3day_avg_volume": previous3_average,
        "yesterday_vs_previous_3day_avg_multiple": previous_shrink,
        "ma5": ma5, "ma10": ma10, "ma25": ma25,
        "ma5_deviation_pct": deviation,
        "lower_shadow_ratio": lower_shadow,
        "upper_shadow_ratio": upper_shadow,
        "close_position": close_position,
        "prior_five_daily_rows": history.tail(5).to_dict("records"),
        "prior_twentyfive_daily_rows": history.tail(25).to_dict("records"),
        "data_status": "OK",
    }, "features_ready")
