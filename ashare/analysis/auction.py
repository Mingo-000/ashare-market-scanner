"""Read-only 09:26 auction feature analysis; no strategy thresholds or decisions.

The analysis combines standardized auction rows, prior daily OHLCV, the exact
09:26 market snapshot, and the stock's industry/concept membership context.
It never calls collectors or creates report/chart artifacts.
"""
from __future__ import annotations

import math
from collections.abc import Mapping, Sequence

from ashare.features.daily_price import candle_metrics, moving_average, deviation_pct
from ashare.analysis.contracts import AuctionInput
from ashare.analysis.market_context import analyze_market_context, attach_stock_context


def _number(row: Mapping, key: str) -> float:
    value = float(row[key])
    if not math.isfinite(value):
        raise ValueError(f"{key} must be finite")
    return value


def _optional_number(row: Mapping, key: str):
    try:
        value = float(row.get(key))
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def _range_position(price: float, highs: Sequence[float], lows: Sequence[float]):
    high, low = max(highs), min(lows)
    return (price - low) / (high - low) if high > low else None


def build_prior_day_metrics(daily_rows: Sequence[Mapping]) -> dict:
    """Calculate prior-session OHLCV, moving averages, momentum and stage facts."""
    if len(daily_rows) < 6:
        raise ValueError("need five sessions before the prior-day signal bar")
    sample = list(daily_rows[-60:])
    signal = sample[-1]
    opens = [_number(row, "open") for row in sample]
    highs = [_number(row, "high") for row in sample]
    lows = [_number(row, "low") for row in sample]
    closes = [_number(row, "close") for row in sample]
    volumes = [_number(row, "volume") for row in sample]
    if any(value <= 0 for value in closes + volumes):
        raise ValueError("daily closes and volumes must be positive")
    if any(hi <= lo for hi, lo in zip(highs, lows)):
        raise ValueError("daily high must exceed low")

    candle = candle_metrics(opens[-1], highs[-1], lows[-1], closes[-1])
    previous3_average = sum(volumes[-4:-1]) / 3.0
    if previous3_average <= 0:
        raise ValueError("three-session average volume must be positive")
    result = {
        "signal_open": opens[-1], "signal_high": highs[-1],
        "signal_low": lows[-1], "signal_close": closes[-1],
        "signal_volume_shares": volumes[-1],
        "previous_close": closes[-2],
        "previous_volume_shares": volumes[-2],
        "volume_multiple": volumes[-1] / volumes[-2] if volumes[-2] > 0 else None,
        "previous_volume_shrink": volumes[-2] / previous3_average,
        **candle,
        "prior_closes": closes[:-1], "prior_volumes": volumes[:-1],
        "prior_highs": highs[:-1], "prior_lows": lows[:-1],
        "history_sessions": len(sample),
    }
    for window in (5, 10, 20, 25, 60):
        if len(sample) >= window:
            ma = moving_average(closes, window)
            result[f"ma{window}"] = ma
            result[f"close_vs_ma{window}_pct"] = deviation_pct(closes[-1], ma)
        else:
            result[f"ma{window}"] = None
            result[f"close_vs_ma{window}_pct"] = None
    for window in (5, 10, 20):
        if len(closes) > window and closes[-window-1] > 0:
            result[f"return_{window}d_pct"] = (closes[-1] / closes[-window-1] - 1) * 100
        else:
            result[f"return_{window}d_pct"] = None
    for window in (20, 60):
        if len(sample) >= window:
            result[f"range_position_{window}d"] = _range_position(
                closes[-1], highs[-window:], lows[-window:]
            )
        else:
            result[f"range_position_{window}d"] = None
    result["stage_position"] = {
        "above_ma5": result["close_vs_ma5_pct"] is not None and result["close_vs_ma5_pct"] >= 0,
        "above_ma10": result["close_vs_ma10_pct"] is not None and result["close_vs_ma10_pct"] >= 0,
        "above_ma20": result["close_vs_ma20_pct"] is not None and result["close_vs_ma20_pct"] >= 0,
        "return_20d_pct": result["return_20d_pct"],
        "range_position_20d": result["range_position_20d"],
        "range_position_60d": result["range_position_60d"],
    }
    return result


def analyze_auction_input(
    request: AuctionInput,
    *,
    market_context: dict | None = None,
) -> dict:
    """Return independent per-stock auction/market/sector analysis data."""
    if request.version.snapshot_version != "0926" or request.version.decision_time != "09:26":
        raise ValueError("auction analysis requires the 09:26 source snapshot contract")
    context = market_context if market_context is not None else analyze_market_context(
        request.version.trade_date, "0926"
    )
    metrics, rejected, stocks = {}, {}, []
    for code, rows in request.prior_daily_history_by_code.items():
        try:
            if any(str(row.get("date", ""))[:10] >= request.version.trade_date for row in rows):
                raise ValueError("prior daily history contains a row on or after the auction trade date")
            metrics[str(code)] = build_prior_day_metrics(rows)
        except (KeyError, TypeError, ValueError) as exc:
            rejected[str(code)] = str(exc)

    history_by_code = {str(code).zfill(6): value for code, value in metrics.items()}
    for source in request.auction_records:
        code = str(source.get("code", "")).split(".")[0].zfill(6)
        history = history_by_code.get(code)
        status = str(source.get("row_status", ""))
        item = {
            "trade_date": request.version.trade_date,
            "decision_time": request.version.decision_time,
            "snapshot_version": request.version.snapshot_version,
            "code": code,
            "board": source.get("board", ""),
            "name": source.get("name", ""),
            "source_timestamp": source.get("source_timestamp", ""),
            "business_signal_time": source.get("business_signal_time", ""),
            "record_type": source.get("record_type", ""),
            "row_status": status,
            "data_status": "AVAILABLE" if status == "COMPLETE" else "NOT_EVALUATED",
            "data_error": source.get("error", "") if status != "COMPLETE" else "",
            "auction_price": _optional_number(source, "auction_price"),
            "previous_close": _optional_number(source, "previous_close"),
            "auction_change_pct": _optional_number(source, "auction_change_pct"),
            "auction_volume_lots": _optional_number(source, "auction_volume"),
            "auction_volume_shares": _optional_number(source, "auction_volume_shares"),
            "auction_amount": _optional_number(source, "auction_amount"),
            "auction_amount_unit": source.get("auction_amount_unit", "UNVERIFIED"),
            "auction_volume_to_prevday_pct": _optional_number(source, "auction_volume_to_prevday_pct"),
            "prior_day_features": history,
            "prior_history_status": "AVAILABLE" if history else "MISSING_OR_INVALID",
            "prior_history_error": rejected.get(code, ""),
            "market_environment_status": context.get("status", "MISSING"),
            "market_environment": context.get("summary", {}),
        }
        price, previous_close = item["auction_price"], item["previous_close"]
        if price is not None and previous_close is not None and previous_close > 0:
            item["auction_price_vs_previous_close_pct"] = (price / previous_close - 1) * 100
        else:
            item["auction_price_vs_previous_close_pct"] = None
        if history and price is not None:
            for window in (5, 10, 20, 25, 60):
                ma = history.get(f"ma{window}")
                item[f"auction_price_vs_ma{window}_pct"] = deviation_pct(price, ma) if ma and ma > 0 else None
            item["auction_price_position_20d"] = _range_position(
                price, history["prior_highs"][-20:], history["prior_lows"][-20:]
            ) if len(history["prior_highs"]) >= 20 else None
        else:
            for window in (5, 10, 20, 25, 60):
                item[f"auction_price_vs_ma{window}_pct"] = None
            item["auction_price_position_20d"] = None
        item = attach_stock_context(item, context)
        stocks.append(item)

    return {
        "trade_date": request.version.trade_date,
        "decision_time": request.version.decision_time,
        "snapshot_version": request.version.snapshot_version,
        "source": request.version.source,
        "completeness_status": request.version.completeness_status,
        "market_context_status": context.get("status", "MISSING"),
        "market_context_summary": context.get("summary", {}),
        "stock_analysis": stocks,
        "prior_day_metrics": metrics,
        "rejected_prior_history": rejected,
        "auction_record_count": len(request.auction_records),
        "prior_limit_up_pool_count": len(request.prior_limit_up_pool),
        "prior_ab_candidate_count": len(request.prior_ab_candidates),
    }
