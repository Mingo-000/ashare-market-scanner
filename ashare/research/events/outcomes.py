"""Read-only forward outcome tracking, maturity and MFE/MAE classification."""
from __future__ import annotations

import math
from datetime import date
from typing import Any, Iterable, Mapping, Sequence

DEFAULT_HORIZONS = (1, 3, 5, 10)


def _number(row: Mapping[str, Any] | None, key: str) -> float | None:
    if row is None:
        return None
    try:
        value = float(row.get(key))
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def _flag(value: Any) -> bool:
    return value is True or str(value).strip().lower() in {"1", "true", "yes", "y"}


def classify_maturity(*, signal_index: int, last_available_index: int,
                      horizon: int, data_blocked: bool = False,
                      special_status: str | None = None) -> str:
    if data_blocked:
        return "DATA_BLOCKED"
    if special_status:
        return "SPECIAL_OUTCOME"
    if signal_index + horizon > last_available_index:
        return "IN_PROGRESS"
    return "MATURED"


def track_recommendation_outcomes(
    snapshots: Iterable[Mapping[str, Any]],
    bars_by_board_code: Mapping[str, Mapping[str, Mapping[str, Mapping[str, Any]]]],
    trading_dates: Sequence[str], *,
    horizons: Sequence[int] = DEFAULT_HORIZONS,
) -> list[dict[str, Any]]:
    """Attach price-path facts to frozen events using exact persisted trading dates.

    bars_by_board_code[board][code][date] -> normalized daily bar. A missing
    session is DATA_BLOCKED, never silently skipped to the next available bar.
    """
    normalized_dates = [str(day) for day in trading_dates]
    parsed_dates = [date.fromisoformat(day) for day in normalized_dates]
    if len(set(normalized_dates)) != len(normalized_dates):
        raise ValueError("trading_dates must not contain duplicates")
    if parsed_dates != sorted(parsed_dates):
        raise ValueError("trading_dates must be in strictly increasing order")
    if not horizons or any(isinstance(h, bool) or not isinstance(h, int) or h <= 0 for h in horizons):
        raise ValueError("horizons must contain positive integers")
    normalized_horizons = list(horizons)
    if len(set(normalized_horizons)) != len(normalized_horizons):
        raise ValueError("horizons must not contain duplicates")
    date_index = {day: i for i, day in enumerate(normalized_dates)}
    results: list[dict[str, Any]] = []
    for source in snapshots:
        event = dict(source)
        day = str(event.get("signal_date") or "")
        board, code = str(event.get("board") or ""), str(event.get("code") or "")
        if day not in date_index:
            results.append({**event, "outcome_status": "DATA_BLOCKED",
                            "outcome_reason": "signal_date_not_in_trading_calendar"})
            continue
        i = date_index[day]
        bars = bars_by_board_code.get(board, {}).get(code, {})
        signal_bar = bars.get(day)
        close = _number(signal_bar, "close")
        decision_price = _number(event, "decision_price")
        reference_price = decision_price if decision_price is not None and decision_price > 0 else close
        if signal_bar is None or close is None or close <= 0 or reference_price is None or reference_price <= 0:
            results.append({**event, "outcome_status": "DATA_BLOCKED",
                            "outcome_reason": "missing_or_invalid_signal_bar"})
            continue
        record = {**event, "signal_close": close,
                  "outcome_reference_price": reference_price,
                  "outcome_reference_price_source": (
                      "frozen_decision_price" if decision_price is not None and decision_price > 0
                      else "signal_day_close_fallback"
                  ),
                  "signal_bar_date": day,
                  "outcome_source": "persisted_daily_bars_read_only",
                  "price_path_is_not_realized_pnl": True}
        for horizon in horizons:
            h = int(horizon)
            if h <= 0:
                raise ValueError("horizons must be positive")
            end_index = i + h
            if end_index >= len(trading_dates):
                record[f"maturity_{h}d"] = "IN_PROGRESS"
                record[f"close_return_{h}d_pct"] = None
                record[f"mfe_{h}d_pct"] = None
                record[f"mae_{h}d_pct"] = None
                record[f"outcome_date_{h}d"] = None
                continue
            window_dates = [str(x) for x in trading_dates[i + 1:end_index + 1]]
            window_bars = [(date, bars.get(date)) for date in window_dates]
            special = str(event.get("special_status") or "").strip().upper()
            if special in {"NONE", "AVAILABLE", "OK", "NORMAL"}:
                special = ""
            for _, bar in window_bars:
                if bar is None:
                    continue
                status = str(bar.get("status") or "").upper()
                if _flag(bar.get("is_suspended")) or status in {"SUSPENDED", "HALTED"}:
                    special = special or "SUSPENDED"
                elif _flag(bar.get("is_delisted")) or status == "DELISTED":
                    special = special or "DELISTED"
                elif _flag(bar.get("corporate_action")):
                    special = special or "CORPORATE_ACTION_REVIEW_REQUIRED"
            if special:
                record[f"maturity_{h}d"] = "SPECIAL_OUTCOME"
                record[f"outcome_reason_{h}d"] = special
                record[f"close_return_{h}d_pct"] = None
                record[f"mfe_{h}d_pct"] = None
                record[f"mae_{h}d_pct"] = None
                record[f"outcome_date_{h}d"] = None
                continue
            if any(bar is None for _, bar in window_bars):
                record[f"maturity_{h}d"] = "DATA_BLOCKED"
                record[f"outcome_reason_{h}d"] = "missing_daily_bar_within_horizon"
                record[f"close_return_{h}d_pct"] = None
                record[f"mfe_{h}d_pct"] = None
                record[f"mae_{h}d_pct"] = None
                record[f"outcome_date_{h}d"] = None
                continue
            highs = [_number(bar, "high") for _, bar in window_bars]
            lows = [_number(bar, "low") for _, bar in window_bars]
            closes = [_number(bar, "close") for _, bar in window_bars]
            if any(x is None or x <= 0 for x in highs + lows + closes):
                record[f"maturity_{h}d"] = "DATA_BLOCKED"
                record[f"outcome_reason_{h}d"] = "invalid_daily_bar_within_horizon"
                record[f"close_return_{h}d_pct"] = None
                record[f"mfe_{h}d_pct"] = None
                record[f"mae_{h}d_pct"] = None
                record[f"outcome_date_{h}d"] = None
                continue
            record[f"maturity_{h}d"] = "MATURED"
            record[f"close_return_{h}d_pct"] = (closes[-1] / reference_price - 1) * 100
            record[f"mfe_{h}d_pct"] = (max(highs) / reference_price - 1) * 100
            record[f"mae_{h}d_pct"] = (min(lows) / reference_price - 1) * 100
            record[f"mfe_date_{h}d"] = window_bars[highs.index(max(highs))][0]
            record[f"mae_date_{h}d"] = window_bars[lows.index(min(lows))][0]
            record[f"outcome_date_{h}d"] = window_dates[-1]
        statuses = [record.get(f"maturity_{int(h)}d") for h in normalized_horizons]
        record["outcome_status"] = (
            "DATA_BLOCKED" if "DATA_BLOCKED" in statuses else
            "SPECIAL_OUTCOME" if "SPECIAL_OUTCOME" in statuses else
            "IN_PROGRESS" if "IN_PROGRESS" in statuses else "MATURED"
        )
        results.append(record)
    return results


def summarize_maturity(events: Iterable[Mapping[str, Any]], horizons: Sequence[int] = DEFAULT_HORIZONS) -> dict[str, Any]:
    rows = list(events)
    result = {"event_count": len(rows), "horizons": {}}
    for horizon in horizons:
        key = f"maturity_{int(horizon)}d"
        counts = {}
        for row in rows:
            status = str(row.get(key) or "UNCLASSIFIED")
            counts[status] = counts.get(status, 0) + 1
        result["horizons"][key] = counts
    return result
