"""Daily-bar close-price research models for limit-up consolidation relaunch.

Research-only. A same-day close is a theoretical benchmark when signals use the
completed daily bar; next-session open is the executable proxy for a signal
confirmed after the close. Neither result is production advice.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from statistics import mean, median
from typing import Any, Mapping, Sequence


@dataclass(frozen=True)
class DailyCloseModelSpec:
    model_id: str
    objective: str
    horizons: tuple[int, ...]
    signal_candidates: tuple[str, ...]
    exit_candidates: tuple[str, ...]
    entry_benchmarks: tuple[str, ...] = ("same_day_close_proxy", "next_session_open")


DAILY_CLOSE_MODEL_MATRIX = (
    DailyCloseModelSpec(
        "A_CLOSE", "再次涨停：入场后1/3/5个有效股票交易日内再次收盘涨停",
        (1, 3, 5),
        ("low_volume_strength", "ma5_reclaim", "price_repair", "range_breakout"),
        ("first_limit_up", "ma5_close_break", "ma10_close_break", "fixed_1_3_5"),
    ),
    DailyCloseModelSpec(
        "B_CLOSE", "短线延续：入场后2/3/5日收益、正收益率、MFE和MAE",
        (2, 3, 5),
        ("low_volume_strength", "ma5_reclaim", "price_repair", "range_breakout"),
        ("fixed_2_3_5", "ma5_close_break", "ma10_close_break", "trailing_close_stop"),
    ),
    DailyCloseModelSpec(
        "C_CLOSE", "二波趋势：10/20日趋势延续及期间最大回撤",
        (10, 20),
        ("low_volume_strength", "ma5_reclaim", "range_breakout"),
        ("ma5_close_break", "ma10_close_break", "t2_low_close_break", "trailing_close_stop"),
    ),
)

# Conservative, explicit placeholders; replace only with verified account/market fee rules.
DEFAULT_COST_BPS = {"commission_bps": 3.0, "stamp_duty_bps": 5.0, "slippage_bps": 10.0}


def model_matrix() -> list[dict[str, Any]]:
    return [asdict(spec) for spec in DAILY_CLOSE_MODEL_MATRIX]


def _net_return_pct(exit_price: float, entry_price: float, costs_bps: Mapping[str, float]) -> float:
    total_bps = sum(float(value) for value in costs_bps.values())
    gross = (exit_price / entry_price - 1.0) * 100.0
    return gross - total_bps / 100.0


def evaluate_daily_entry(
    signal_bar: Mapping[str, Any],
    following_bars: Sequence[Mapping[str, Any]],
    *,
    costs_bps: Mapping[str, float] | None = None,
) -> dict[str, Any]:
    """Evaluate close proxy and next-open executable proxy without intraday data.

    following_bars must contain subsequent valid stock sessions in chronological
    order. The next-open benchmark is marked unfilled on a one-price limit-up
    open because daily OHLC cannot prove queue execution.
    """
    costs = dict(DEFAULT_COST_BPS if costs_bps is None else costs_bps)
    close_entry = float(signal_bar["close"])
    result: dict[str, Any] = {
        "signal_date": signal_bar.get("date"),
        "same_day_close_entry": close_entry,
        "same_day_close_is_executable": False,
        "next_session_open_entry": None,
        "next_session_open_fill_status": "NO_FOLLOWING_SESSION",
        "costs_bps": costs,
        "horizons": {},
    }
    if not following_bars:
        return result

    first = following_bars[0]
    open_price = float(first["open"])
    locked_up = bool(first.get("one_price_limit_up_open", False)) or (
        bool(first.get("is_limit_up", False))
        and float(first.get("high", open_price)) == float(first.get("low", open_price)) == open_price
    )
    result["next_session_open_fill_status"] = "UNFILLABLE_ONE_PRICE_LIMIT_UP" if locked_up else "OPEN_PROXY"
    if not locked_up:
        result["next_session_open_entry"] = open_price

    for horizon in (1, 2, 3, 5, 10, 20):
        path = list(following_bars[:horizon])
        mature = len(path) == horizon
        if not mature:
            result["horizons"][str(horizon)] = {"mature": False}
            continue
        endpoint = float(path[-1]["close"])
        close_gross = (endpoint / close_entry - 1.0) * 100.0
        item: dict[str, Any] = {
            "mature": True,
            "close_proxy_gross_return_pct": close_gross,
            "close_proxy_net_return_pct": _net_return_pct(endpoint, close_entry, costs),
            "close_proxy_mfe_pct": (max(float(row["high"]) for row in path) / close_entry - 1.0) * 100.0,
            "close_proxy_mae_pct": (min(float(row["low"]) for row in path) / close_entry - 1.0) * 100.0,
        }
        if not locked_up:
            item["next_open_gross_return_pct"] = (endpoint / open_price - 1.0) * 100.0
            item["next_open_net_return_pct"] = _net_return_pct(endpoint, open_price, costs)
        result["horizons"][str(horizon)] = item
    return result


def summarize_returns(rows: Sequence[Mapping[str, Any]], field: str) -> dict[str, Any]:
    values = [float(row[field]) for row in rows if row.get(field) is not None]
    return {
        "n": len(values),
        "mean_pct": mean(values) if values else None,
        "median_pct": median(values) if values else None,
        "positive_rate": sum(value > 0 for value in values) / len(values) if values else None,
    }
