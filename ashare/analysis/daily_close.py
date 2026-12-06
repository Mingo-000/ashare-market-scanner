"""Pure 15:30 daily-bar feature extraction; no strategy eligibility or scoring."""
import pandas as pd
from ashare.analysis.contracts import DailyCloseInput
from ashare.features.daily_price import candle_metrics, deviation_pct, moving_average_with_signal
from ashare.features.volume import previous_volume_vs_prior3_average as calc_prior3_shrink
from ashare.features.volume import volume_ratio as calc_volume_ratio


def analyze_daily_close(request, stock=None, hist=None, trade_date=None, board_names=None):
    """Build a time-bounded daily feature record for a single stock.

    Production callers pass DailyCloseInput with an explicit decision timestamp.
    """
    if isinstance(request, DailyCloseInput):
        board = request.board
        stock = request.stock
        hist = pd.DataFrame(request.daily_bars_through_decision)
        trade_date = request.version.trade_date
        board_names = board_names or {request.board: request.board}
    else:
        board = request
    if hist is None or hist.empty:
        return None, "missing_daily_history"
    history = hist[pd.to_datetime(hist["date"], errors="coerce") <= pd.Timestamp(trade_date)]
    history = history.sort_values("date").reset_index(drop=True)
    if len(history) < 7 or pd.Timestamp(history.iloc[-1]["date"]).strftime("%Y-%m-%d") != trade_date:
        return None, "missing_target_daily_bar"
    today = history.iloc[-1]
    prior = history.iloc[:-1]
    if len(prior) < 5:
        return None, "insufficient_history"
    previous = prior.iloc[-1]
    values = [float(today[key]) for key in ("low", "high", "open", "close")]
    if min(values) <= 0 or float(today.high) <= float(today.low) or float(previous.volume) <= 0:
        return None, "invalid_daily_bar"
    try:
        volume_multiple = calc_volume_ratio(float(today.volume), float(previous.volume))
    except ValueError:
        volume_multiple = float(today.volume) / float(previous.volume)
    previous3_average = float(prior.volume.iloc[-4:-1].mean())
    if previous3_average > 0:
        try:
            shrink = calc_prior3_shrink(prior.volume.tail(4).tolist())
        except ValueError:
            shrink = float(previous.volume) / previous3_average
    else:
        shrink = None
    try:
        ma5 = moving_average_with_signal(prior.close.tail(4).tolist(), float(today.close), window=5)
        deviation = deviation_pct(float(today.close), ma5) if ma5 > 0 else 999
        candle = candle_metrics(float(today.open), float(today.high), float(today.low), float(today.close))
        close_position = candle["close_position"]
        upper_shadow = candle["upper_shadow_ratio"]
        lower_shadow = candle["lower_shadow_ratio"]
    except ValueError:
        ma5 = (float(prior.close.tail(4).sum()) + float(today.close)) / 5
        deviation = (float(today.close) / ma5 - 1) * 100 if ma5 > 0 else 999
        candle_range = float(today.high) - float(today.low)
        close_position = (float(today.close) - float(today.low)) / candle_range
        upper_shadow = (float(today.high) - max(float(today.open), float(today.close))) / candle_range
        lower_shadow = (min(float(today.open), float(today.close)) - float(today.low)) / candle_range
    return ({
        "trade_date": trade_date, "board": board, "board_name": board_names[board],
        "code": str(stock["code"]).split(".")[-1], "name": str(stock["name"]),
        "open": float(today.open), "high": float(today.high), "low": float(today.low),
        "close": float(today.close), "volume": float(today.volume),
        "previous_close": float(previous.close), "volume_ratio": volume_multiple,
        "yesterday_volume_ratio": shrink, "previous_3day_average_volume": previous3_average,
        "ma5": ma5, "ma5_deviation_pct": deviation,
        "close_position": close_position, "upper_shadow_ratio": upper_shadow,
        "lower_shadow_ratio": lower_shadow,
        "prior_five_daily_rows": prior.tail(5).to_dict(orient="records"),
        "data_status": "OK",
    }, "features_ready")
