"""Provisional daily-bar event builder for the main-board limit-up relaunch study.

All signal-side features are computed no later than T2. Forward outcomes are stored
as labels in separate columns. The builder does not fetch, repair, or modify source data.
"""
from __future__ import annotations

import hashlib
import math
from decimal import Decimal, ROUND_HALF_UP
from collections import Counter, defaultdict
from typing import Any, Iterable, Mapping

BOARDS = ("main_sh", "main_sz")


def _number(value: Any) -> float | None:
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (TypeError, ValueError):
        return None


def _is_st(name: Any) -> bool:
    normalized = str(name or "").strip().upper()
    return normalized.startswith(("ST", "*ST", "S*ST"))


def _valid_daily_bar(row: Mapping[str, Any]) -> tuple[bool, str]:
    status = str(row.get("tradestatus") or "").strip()
    if status == "-1":
        return False, "PRELISTING_OR_SENTINEL"
    if status == "0":
        return False, "SUSPENDED"
    values = {key: _number(row.get(key)) for key in ("open", "high", "low", "close", "volume")}
    if any(value is None for value in values.values()):
        return False, "INVALID_NUMERIC"
    if any(values[key] <= 0 for key in ("open", "high", "low", "close")) or values["volume"] < 0:
        return False, "INVALID_OR_SENTINEL_OHLCV"
    if values["high"] < max(values["open"], values["close"], values["low"]):
        return False, "INVALID_OHLC"
    if values["low"] > min(values["open"], values["close"], values["high"]):
        return False, "INVALID_OHLC"
    return True, "VALID"


def _limit_price(previous_close: float, is_st: bool) -> float:
    multiplier = Decimal("1.05") if is_st else Decimal("1.10")
    return float((Decimal(str(previous_close)) * multiplier).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _ratio(numerator: float | None, denominator: float | None) -> float | None:
    if numerator is None or denominator is None or denominator <= 0:
        return None
    return numerator / denominator


def _pct(numerator: float | None, denominator: float | None) -> float | None:
    if numerator is None or denominator is None or denominator == 0:
        return None
    return (numerator / denominator - 1.0) * 100.0


def _event_id(board: str, code: str, t0_date: str, streak_start: str) -> str:
    raw = "|".join((board, code, t0_date, streak_start, "limitup_relaunch_v1"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _make_event(
    board: str,
    code: str,
    valid_rows: list[dict[str, Any]],
    streak: list[dict[str, Any]],
    t1_index: int | None,
    calendar_dates: list[str],
) -> dict[str, Any]:
    t0 = streak[-1]
    t1 = valid_rows[t1_index] if t1_index is not None else None
    t2_index = t1_index + 1 if t1_index is not None else None
    t2 = valid_rows[t2_index] if t2_index is not None and t2_index < len(valid_rows) else None
    future_start = (t2_index + 1) if t2_index is not None and t2 is not None else None
    future = valid_rows[future_start:] if future_start is not None else []
    t3, t4, t5 = (future[i] if len(future) > i else None for i in range(3))

    event: dict[str, Any] = {
        "event_id": _event_id(board, code, t0["date"], streak[0]["date"]),
        "event_type": "limitup_relaunch",
        "board": board,
        "code": code,
        "name_at_t0": t0["name"],
        "streak_start_date": streak[0]["date"],
        "t0_date": t0["date"],
        "t0_close": t0["close"],
        "consecutive_limit_up_count": len(streak),
        "left_censored_streak": streak[0]["calendar_index"] <= 5,
        "price_limit_reference": "DERIVED_FROM_PREVIOUS_VALID_CLOSE_UNADJUSTED",
        "price_limit_confidence": "PROVISIONAL_CORPORATE_ACTIONS_UNVERIFIED",
        "t1_date": t1["date"] if t1 else None,
        "t2_date": t2["date"] if t2 else None,
        "t3_date": t3["date"] if t3 else None,
        "t4_date": t4["date"] if t4 else None,
        "t5_date": t5["date"] if t5 else None,
        "t1_gap_calendar_sessions": (
            t1["calendar_index"] - t0["calendar_index"] - 1 if t1 else None
        ),
        "t2_gap_calendar_sessions": (
            t2["calendar_index"] - t1["calendar_index"] - 1 if t1 and t2 else None
        ),
        "setup_status": "READY" if t1 and t2 else ("T1_MISSING_RIGHT_CENSORED" if not t1 else "T2_MISSING_RIGHT_CENSORED"),
        "t1_return_pct": _pct(t1["close"], t0["close"]) if t1 else None,
        "t2_return_pct": _pct(t2["close"], t1["close"]) if t1 and t2 else None,
        "t1_volume": t1["volume"] if t1 else None,
        "t2_volume": t2["volume"] if t2 else None,
        "t1_amount": t1["amount"] if t1 else None,
        "t2_amount": t2["amount"] if t2 else None,
        "t2_t1_volume_ratio": _ratio(t2["volume"], t1["volume"]) if t1 and t2 else None,
        "t2_t1_amount_ratio": _ratio(t2["amount"], t1["amount"]) if t1 and t2 else None,
        "t2_ma5": t2["ma5"] if t2 else None,
        "t2_ma10": t2["ma10"] if t2 else None,
        "t2_low_vs_ma10_pct": _pct(t2["low"], t2["ma10"]) if t2 and t2["ma10"] else None,
        "t2_close_vs_ma10_pct": _pct(t2["close"], t2["ma10"]) if t2 and t2["ma10"] else None,
        "t2_close_vs_ma5_pct": _pct(t2["close"], t2["ma5"]) if t2 and t2["ma5"] else None,
        "t2_amplitude_pct": (
            (t2["high"] - t2["low"]) / t2["previous_close"] * 100.0
            if t2 and t2["previous_close"] else None
        ),
        "t2_close_position": (
            (t2["close"] - t2["low"]) / (t2["high"] - t2["low"])
            if t2 and t2["high"] > t2["low"] else None
        ),
        "t0_to_t2_low_drawdown_pct": (
            _pct(min(t1["low"], t2["low"]), t0["close"]) if t1 and t2 else None
        ),
        "future_valid_stock_sessions": len(future),
        "future_1d_mature": len(future) >= 1,
        "future_3d_mature": len(future) >= 3,
        "future_5d_mature": len(future) >= 5,
        "future_10d_mature": len(future) >= 10,
        "future_20d_mature": len(future) >= 20,
    }

    for horizon in (1, 3, 5, 10, 20):
        path = future[:horizon]
        mature = len(path) == horizon
        event[f"again_limit_up_{horizon}d"] = (
            any(item["is_limit_up"] for item in path) if mature else None
        )
        endpoint = path[-1] if mature else None
        event[f"t2_close_return_{horizon}d_pct"] = (
            _pct(endpoint["close"], t2["close"]) if endpoint and t2 else None
        )
        event[f"mfe_{horizon}d_pct"] = (
            (max(item["high"] for item in path) / t2["close"] - 1.0) * 100.0
            if mature and t2 else None
        )
        event[f"mae_{horizon}d_pct"] = (
            (min(item["low"] for item in path) / t2["close"] - 1.0) * 100.0
            if mature and t2 else None
        )

    setup_window = future[:3]
    if t1 and t2:
        range_high = max(t1["high"], t2["high"])
        for label, predicate in (
            ("first_ma5_reclaim_date", lambda item: item["ma5"] is not None and item["close"] > item["ma5"]),
            ("first_range_breakout_date", lambda item: item["close"] > range_high),
            ("first_repair_date", lambda item: item["ma5"] is not None and item["close"] > item["ma5"] and item["previous_close"] is not None and item["close"] > item["previous_close"]),
            ("first_low_volume_strength_date", lambda item: item["volume"] <= max(t1["volume"], t2["volume"]) and item["previous_close"] is not None and item["close"] >= item["previous_close"]),
            ("first_limit_up_t3_t5_date", lambda item: item["is_limit_up"]),
        ):
            event[label] = next((item["date"] for item in setup_window if predicate(item)), None)
    else:
        for label in ("first_ma5_reclaim_date", "first_range_breakout_date", "first_repair_date", "first_low_volume_strength_date", "first_limit_up_t3_t5_date"):
            event[label] = None
    return event


def build_limitup_relaunch_events(
    records: Iterable[Mapping[str, Any]],
    *,
    min_consecutive_limit_ups: int = 2,
    overlap_window_sessions: int = 5,
) -> dict[str, Any]:
    if min_consecutive_limit_ups < 2:
        raise ValueError("min_consecutive_limit_ups must be at least 2")
    if overlap_window_sessions < 1:
        raise ValueError("overlap_window_sessions must be positive")
    source_rows = [dict(row) for row in records]
    dates = sorted({str(row.get("date", ""))[:10] for row in source_rows if str(row.get("date", ""))})
    date_index = {day: index for index, day in enumerate(dates)}
    by_code: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    exclusions = Counter()
    for row in source_rows:
        board = str(row.get("board", ""))
        code = str(row.get("code", "")).strip()
        day = str(row.get("date", ""))[:10]
        if board not in BOARDS or not code or day not in date_index:
            exclusions["invalid_identity"] += 1
            continue
        by_code[(board, code)].append(row)

    events: list[dict[str, Any]] = []
    board_stats = Counter()
    for (board, code), rows in sorted(by_code.items()):
        rows.sort(key=lambda row: str(row.get("date", ""))[:10])
        valid_rows: list[dict[str, Any]] = []
        previous_close: float | None = None
        valid_session_count = 0
        closes: list[float] = []
        for source in rows:
            day = str(source.get("date", ""))[:10]
            ok, reason = _valid_daily_bar(source)
            if not ok:
                exclusions[reason] += 1
                continue
            op, high, low, close, volume = (
                _number(source.get(key)) for key in ("open", "high", "low", "close", "volume")
            )
            amount = _number(source.get("amount"))
            valid_session_count += 1
            name = str(source.get("name") or "")
            is_st = _is_st(name)
            limit_price = _limit_price(previous_close, is_st) if previous_close else None
            is_limit_up = bool(
                valid_session_count > 5 and limit_price is not None and round(close, 2) == limit_price
            )
            closes.append(close)
            ma5 = sum(closes[-5:]) / 5 if len(closes) >= 5 else None
            ma10 = sum(closes[-10:]) / 10 if len(closes) >= 10 else None
            valid_rows.append({
                "date": day, "calendar_index": date_index[day], "name": name,
                "open": op, "high": high, "low": low, "close": close,
                "volume": volume, "amount": amount, "previous_close": previous_close,
                "is_st": is_st, "limit_price": limit_price, "is_limit_up": is_limit_up,
                "ma5": ma5, "ma10": ma10,
            })
            previous_close = close

        streak: list[dict[str, Any]] = []
        occupied_until_calendar_index = -1
        for index, item in enumerate(valid_rows):
            if item["is_limit_up"]:
                if streak and item["calendar_index"] == streak[-1]["calendar_index"] + 1:
                    streak.append(item)
                else:
                    if len(streak) >= min_consecutive_limit_ups:
                        exclusions["streak_interrupted_then_limitup_without_pullback"] += 1
                    streak = [item]
                continue

            if len(streak) >= min_consecutive_limit_ups:
                if streak[0]["calendar_index"] <= occupied_until_calendar_index:
                    exclusions["overlapping_event_suppressed"] += 1
                else:
                    event = _make_event(board, code, valid_rows, streak, index, dates)
                    event["event_date"] = event["t0_date"]
                    events.append(event)
                    board_stats[board] += 1
                    overlap_end_index = index + overlap_window_sessions - 1
                    t5 = valid_rows[overlap_end_index] if overlap_end_index < len(valid_rows) else None
                    occupied_until_calendar_index = (
                        t5["calendar_index"] if t5 else item["calendar_index"]
                    )
            streak = []

        if len(streak) >= min_consecutive_limit_ups:
            if streak[-1]["calendar_index"] > occupied_until_calendar_index:
                event = _make_event(board, code, valid_rows, streak, None, dates)
                event["event_date"] = event["t0_date"]
                events.append(event)
                board_stats[board] += 1
                exclusions["right_censored_streaks_included"] += 1

    events.sort(key=lambda item: (item["t0_date"], item["board"], item["code"], item["event_id"]))
    return {
        "event_count": len(events),
        "events": events,
        "exclusions": dict(sorted(exclusions.items())),
        "calendar_date_count": len(dates),
        "code_count": len(by_code),
        "by_board": dict(sorted(board_stats.items())),
        "source_row_count": len(source_rows),
        "source_mutated": False,
    }


def summarize_limitup_relaunch_events(result: Mapping[str, Any]) -> dict[str, Any]:
    events = list(result.get("events") or [])
    ready = [item for item in events if item.get("setup_status") == "READY"]
    summary: dict[str, Any] = {
        "event_count": len(events),
        "ready_setup_count": len(ready),
        "incomplete_setup_count": len(events) - len(ready),
        "by_board": dict(result.get("by_board") or {}),
        "by_consecutive_limit_up_count": dict(sorted(Counter(str(item["consecutive_limit_up_count"]) for item in events).items())),
        "left_censored_streak_count": sum(bool(item.get("left_censored_streak")) for item in events),
        "price_limit_reference": "DERIVED_PREVIOUS_VALID_CLOSE_UNADJUSTED",
        "performance_claims_allowed": False,
    }
    for field in ("again_limit_up_1d", "again_limit_up_3d", "again_limit_up_5d"):
        matured = [item[field] for item in ready if item.get(field) is not None]
        summary[field] = {
            "matured_sample_count": len(matured),
            "rate": (sum(bool(value) for value in matured) / len(matured)) if matured else None,
        }
    for field in ("t2_t1_volume_ratio", "t2_low_vs_ma10_pct", "t2_close_vs_ma10_pct",
                  "t2_close_return_5d_pct", "t2_close_return_10d_pct", "t2_close_return_20d_pct"):
        values = sorted(float(item[field]) for item in ready if item.get(field) is not None)
        summary[field] = {
            "sample_count": len(values),
            "median": values[len(values) // 2] if values else None,
        }
    return summary
