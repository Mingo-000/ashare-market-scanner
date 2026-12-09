"""Read-only feature analysis for the frozen pool's first three 5-minute bars."""
from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Mapping, Sequence
from typing import Any

EXPECTED_CLOSE_TIMES = ("09:35", "09:40", "09:45")


def _finite(row: Mapping[str, Any], key: str) -> float:
    value = float(row[key])
    if not math.isfinite(value):
        raise ValueError(f"{key} must be finite")
    return value


def analyze_opening_stock(
    rows: Sequence[Mapping[str, Any]],
    prior_daily: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    ordered = sorted(rows, key=lambda item: str(item.get("bar_end", "")))
    close_times = tuple(str(item.get("bar_end", "")) for item in ordered)
    if close_times != EXPECTED_CLOSE_TIMES:
        raise ValueError(f"expected first three close times {EXPECTED_CLOSE_TIMES}, got {close_times}")
    opening_price = _finite(ordered[0], "opening_price")
    opens = [_finite(item, "open") for item in ordered]
    closes = [_finite(item, "close") for item in ordered]
    highs = [_finite(item, "high") for item in ordered]
    lows = [_finite(item, "low") for item in ordered]
    volumes = [_finite(item, "volume") for item in ordered]
    if opening_price <= 0 or any(value <= 0 for value in opens + closes + highs + lows):
        raise ValueError("opening OHLC prices must be positive")
    if any(value < 0 for value in volumes):
        raise ValueError("opening volumes cannot be negative")
    total_volume = sum(volumes)
    prior_close = _finite(prior_daily, "close") if prior_daily else None
    prior_volume = _finite(prior_daily, "volume") if prior_daily else None
    close_direction = (
        "UP" if closes[0] <= closes[1] <= closes[2] and closes[0] < closes[2]
        else ("DOWN" if closes[0] >= closes[1] >= closes[2] and closes[0] > closes[2] else "MIXED")
    )
    high = max(highs)
    low = min(lows)
    result = {
        "trade_date": str(ordered[0].get("trade_date", "")),
        "signal_date": str(ordered[0].get("signal_date", "")),
        "board": str(ordered[0].get("board", "")),
        "code": str(ordered[0].get("code", "")).zfill(6),
        "name": str(ordered[0].get("name", "")),
        "opening_price": opening_price,
        "previous_close": prior_close,
        "opening_gap_pct": (opening_price / prior_close - 1.0) * 100 if prior_close else None,
        "first_bar_return_pct": (closes[0] / opens[0] - 1.0) * 100,
        "three_bar_return_pct": (closes[-1] / opening_price - 1.0) * 100,
        "three_bar_high_pct": (high / opening_price - 1.0) * 100,
        "three_bar_low_pct": (low / opening_price - 1.0) * 100,
        "three_bar_range_pct": (high / low - 1.0) * 100,
        "three_bar_volume": total_volume,
        "first_bar_volume": volumes[0],
        "last_bar_volume": volumes[-1],
        "last_to_first_volume_multiple": volumes[-1] / volumes[0] if volumes[0] > 0 else None,
        "volume_vs_previous_day_pct": total_volume / prior_volume * 100 if prior_volume and prior_volume > 0 else None,
        "close_direction": close_direction,
        "bar_count": len(ordered),
        "bar_close_times": list(close_times),
        "prior_history_status": "AVAILABLE" if prior_daily else "MISSING",
        "data_status": "AVAILABLE" if prior_daily else "PARTIAL",
        "bars": [dict(item) for item in ordered],
    }
    return result


def analyze_opening_pool(
    bars: Sequence[Mapping[str, Any]],
    prior_daily_by_code: Mapping[str, Mapping[str, Any]] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    grouped: dict[tuple[str, str], list[Mapping[str, Any]]] = defaultdict(list)
    for row in bars:
        grouped[(str(row.get("board", "")), str(row.get("code", "")).zfill(6))].append(row)
    prior_daily_by_code = prior_daily_by_code or {}
    analyzed, rejected = [], []
    for (board, code), rows in sorted(grouped.items()):
        try:
            feature = analyze_opening_stock(rows, prior_daily_by_code.get(code))
            feature["board"] = board
            analyzed.append(feature)
        except (KeyError, TypeError, ValueError) as exc:
            rejected.append({"board": board, "code": code, "status": "FAIL", "error": str(exc)})
    return analyzed, rejected
