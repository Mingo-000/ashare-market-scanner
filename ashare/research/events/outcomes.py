"""Read-only forward outcome tracking and maturity classification."""
from __future__ import annotations

import math
from typing import Any, Iterable, Mapping, Sequence

from ashare.research.events.sampling import event_key

DEFAULT_HORIZONS = (1, 3, 5, 10)


def _number(row: Mapping[str, Any] | None, key: str) -> float | None:
    if row is None:
        return None
    try:
        value = float(row.get(key))
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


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
    """Attach price-path facts to frozen events using only supplied persisted bars.

    bars_by_board_code[board][code][date] -> normalized daily bar.
    Missing bars are explicit blockers; this function never fetches or repairs data.
    """
    date_index = {str(day): i for i, day in enumerate(trading_dates)}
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
        if signal_bar is None or close is None or close <= 0:
            results.append({**event, "outcome_status": "DATA_BLOCKED",
                            "outcome_reason": "missing_or_invalid_signal_bar"})
            continue
        future = []
        for date in trading_dates[i + 1:]:
            bar = bars.get(str(date))
            if bar is not None:
                future.append((str(date), bar))
        record = {**event, "signal_close": close, "signal_bar_date": day}
        for horizon in horizons:
            h = int(horizon)
            if h <= 0:
                raise ValueError("horizons must be positive")
            maturity = classify_maturity(signal_index=i, last_available_index=len(trading_dates)-1,
                                          horizon=h)
            selected = future[h-1] if len(future) >= h else None
            if selected is None:
                record[f"maturity_{h}d"] = maturity
                record[f"close_return_{h}d_pct"] = None
                record[f"outcome_date_{h}d"] = None
                continue
            outcome_date, outcome_bar = selected
            exit_close = _number(outcome_bar, "close")
            record[f"maturity_{h}d"] = "MATURED" if exit_close and exit_close > 0 else "DATA_BLOCKED"
            record[f"close_return_{h}d_pct"] = (exit_close / close - 1) * 100 if exit_close and exit_close > 0 else None
            record[f"outcome_date_{h}d"] = outcome_date
        record["outcome_status"] = (
            "MATURED" if all(record.get(f"maturity_{int(h)}d") == "MATURED" for h in horizons)
            else "IN_PROGRESS" if any(record.get(f"maturity_{int(h)}d") == "IN_PROGRESS" for h in horizons)
            else "DATA_BLOCKED"
        )
        record["outcome_source"] = "persisted_daily_bars_read_only"
        record["price_path_is_not_realized_pnl"] = True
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
