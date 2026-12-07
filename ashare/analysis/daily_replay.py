"""Decision-date-only daily features for historical strategy replay."""
from __future__ import annotations

import math
from ashare.analysis.contracts import HistoricalReplayInput
from ashare.features.daily_price import candle_metrics, deviation_pct, moving_average_with_signal
from ashare.features.volume import previous_volume_vs_prior3_average, volume_ratio


def analyze_daily_replay(request: HistoricalReplayInput) -> tuple[dict | None, str]:
    rows = [
        row for row in request.daily_history_visible_at_decision
        if str(row.get("date", ""))[:10] <= request.decision_date
    ]
    if not rows or str(rows[-1].get("date", ""))[:10] != request.decision_date:
        return None, "missing_decision_date_bar"
    if len(rows) < 6:
        return None, "insufficient_history"
    prior, signal = rows[-6:-1], rows[-1]
    def number(row, key):
        try:
            value = float(row[key])
            return value if math.isfinite(value) else None
        except (KeyError, TypeError, ValueError):
            return None
    op, hi, lo, close, volume = (number(signal, key) for key in ("open", "high", "low", "close", "volume"))
    closes = [number(row, "close") for row in prior]
    volumes = [number(row, "volume") for row in prior]
    highs = [number(row, "high") for row in prior]
    lows = [number(row, "low") for row in prior]
    previous_close, previous_volume = closes[-1], volumes[-1]
    if any(value is None for value in (op, hi, lo, close, volume, previous_close, previous_volume) + tuple(closes + volumes + highs + lows)):
        return None, "invalid_ohlcv"
    if hi <= lo or volume <= 0 or previous_volume <= 0:
        return None, "invalid_ohlcv"
    previous3_average = sum(volumes[-4:-1]) / 3
    try:
        volume_multiple = volume_ratio(volume, previous_volume)
    except ValueError:
        volume_multiple = volume / previous_volume
    if previous3_average > 0:
        try:
            previous_shrink = previous_volume_vs_prior3_average(volumes[-4:])
        except ValueError:
            previous_shrink = previous_volume / previous3_average
    else:
        previous_shrink = 999
    try:
        ma5 = moving_average_with_signal(closes[-4:], close, window=5)
        deviation = deviation_pct(close, ma5) if ma5 > 0 else 999
        candle = candle_metrics(op, hi, lo, close)
        close_position = candle["close_position"]
        upper = candle["upper_shadow_ratio"]
        lower = candle["lower_shadow_ratio"]
    except ValueError:
        ma5 = (sum(closes[-4:]) + close) / 5
        deviation = (close / ma5 - 1) * 100 if ma5 > 0 else 999
        close_position = (close - lo) / (hi - lo)
        upper = (hi - max(op, close)) / (hi - lo)
        lower = (min(op, close) - lo) / (hi - lo)
    return ({
        "board": request.board,
        "decision_date": request.decision_date,
        "name": str(signal.get("name", "")),
        "isST": str(signal.get("isST", "")),
        "open": op, "high": hi, "low": lo, "close": close, "volume": volume,
        "previous_close": previous_close, "volume_ratio": volume_multiple,
        "previous_volume_shrink": previous_shrink,
        "ma5": ma5, "ma5_deviation_pct": deviation,
        "close_position": close_position, "upper_shadow_ratio": upper,
        "lower_shadow_ratio": lower, "prior_five_rows": prior,
    }, "features_ready")
