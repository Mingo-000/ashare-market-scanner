"""Descriptive evaluation metrics for forward-labeled daily_v3 research events.

This module consumes labels produced by the backtest layer. It does not select
stocks, define strategy thresholds, optimize parameters, or alter event labels.
"""
from __future__ import annotations

import math
from collections import defaultdict
from statistics import median
from typing import Any, Iterable, Mapping, Sequence


def _finite(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _metrics(values: Sequence[float]) -> dict[str, Any]:
    if not values:
        return {
            "count": 0, "win_rate_pct": None, "mean_net_pct": None,
            "median_net_pct": None, "profit_factor": None,
            "event_sequence_compound_return_pct": None, "event_sequence_max_drawdown_pct": None,
        }
    wins = [value for value in values if value > 0]
    losses = [value for value in values if value < 0]
    gross_profit = sum(wins)
    gross_loss = abs(sum(losses))
    nav = peak = 1.0
    max_drawdown = 0.0
    for value in values:
        nav *= max(0.0, 1.0 + value / 100.0)
        peak = max(peak, nav)
        if peak > 0:
            max_drawdown = min(max_drawdown, (nav / peak - 1.0) * 100.0)
    return {
        "count": len(values),
        "win_rate_pct": round(len(wins) / len(values) * 100.0, 4),
        "mean_net_pct": round(sum(values) / len(values), 6),
        "median_net_pct": round(median(values), 6),
        "profit_factor": round(gross_profit / gross_loss, 6) if gross_loss else (None if not gross_profit else None),
        "event_sequence_compound_return_pct": round((nav - 1.0) * 100.0, 6),
        "event_sequence_max_drawdown_pct": round(max_drawdown, 6),
    }


def evaluate_labeled_events(
    events: Iterable[Mapping[str, Any]],
    *,
    horizons: Sequence[int] = (1, 2, 3, 5),
    group_by: Sequence[str] = (),
) -> dict[str, Any]:
    """Summarize net forward returns overall and by caller-selected factual fields."""
    rows = [dict(row) for row in events]
    rows.sort(key=lambda row: (str(row.get("date", "")), str(row.get("board", "")), str(row.get("code", ""))))
    summary: dict[str, Any] = {
        "event_count": len(rows),
        "horizons": {},
        "group_by": list(group_by),
        "groups": {},
        "scope": "descriptive_forward_label_evaluation_no_portfolio_simulation",
    }
    for horizon in horizons:
        key = f"net_{int(horizon)}d_pct"
        values = [value for row in rows if (value := _finite(row.get(key))) is not None]
        summary["horizons"][key] = _metrics(values)

    for field in group_by:
        buckets: dict[str, list[dict]] = defaultdict(list)
        for row in rows:
            value = row.get(field)
            label = "MISSING" if value is None or str(value).strip() == "" else str(value)
            buckets[label].append(row)
        field_result = {}
        for label, bucket in sorted(buckets.items()):
            field_result[label] = {
                f"net_{int(h)}d_pct": _metrics([
                    value for row in bucket if (value := _finite(row.get(f"net_{int(h)}d_pct"))) is not None
                ])
                for h in horizons
            }
        summary["groups"][field] = field_result
    return summary
