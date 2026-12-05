"""Point-in-time sector context features for next-session auction evaluation.

Only sector rows and membership snapshots dated on the prior signal session are
accepted. Current membership is never backfilled to an earlier date. This module
does not assign scores or buy decisions; it produces auditable features.
"""
from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Iterable, Mapping
from datetime import datetime


def _num(value):
    try:
        if value is None or str(value).strip() in {"", "-", "None", "nan"}:
            return None
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def _timestamp(value):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed


def _compound_pct(values):
    if not values or any(value is None or value <= -100 for value in values):
        return None
    factor = 1.0
    for value in values:
        factor *= 1.0 + value / 100.0
    return (factor - 1.0) * 100.0




def _candle_features(current, previous):
    """Describe a completed signal-day candle and a conservative reversal pattern."""
    if not current:
        return {
            "direction": None, "close_position_pct": None,
            "lower_shadow_pct_range": None, "upper_shadow_pct_range": None,
            "reversal_signal": "INSUFFICIENT_OHLC",
        }
    open_price = _num(current.get("open"))
    high = _num(current.get("high"))
    low = _num(current.get("low"))
    close = _num(current.get("close"))
    if (any(value is None for value in (open_price, high, low, close))
            or high < low or high <= 0 or low < 0
            or not (low <= open_price <= high and low <= close <= high)):
        return {
            "direction": None, "close_position_pct": None,
            "lower_shadow_pct_range": None, "upper_shadow_pct_range": None,
            "reversal_signal": "INSUFFICIENT_OHLC",
        }
    span = high - low
    direction = "BULLISH" if close > open_price else "BEARISH" if close < open_price else "FLAT"
    close_position = (close - low) / span * 100.0 if span > 0 else 50.0
    lower_shadow = (min(open_price, close) - low) / span * 100.0 if span > 0 else 0.0
    upper_shadow = (high - max(open_price, close)) / span * 100.0 if span > 0 else 0.0
    reversal = "NO_CLEAR_REVERSAL"
    if previous:
        prev_open, prev_close = _num(previous.get("open")), _num(previous.get("close"))
        if prev_open is not None and prev_close is not None:
            if prev_close < prev_open and direction == "BULLISH" and (
                close >= prev_open or (close > prev_close and close_position >= 70 and lower_shadow >= 25)
            ):
                reversal = "BULLISH_REVERSAL"
            elif prev_close > prev_open and direction == "BEARISH" and (
                close <= prev_open or (close < prev_close and close_position <= 30 and upper_shadow >= 25)
            ):
                reversal = "BEARISH_REVERSAL"
    return {
        "direction": direction,
        "close_position_pct": close_position,
        "lower_shadow_pct_range": lower_shadow,
        "upper_shadow_pct_range": upper_shadow,
        "reversal_signal": reversal,
    }


def _volume_features(rows, volume_key="volume", amount_key="amount"):
    """Compare signal-day volume/amount with the prior session and prior five sessions."""
    if not rows:
        return {
            "volume_change_1d_pct": None, "volume_vs_prev5_avg_pct": None,
            "amount_change_1d_pct": None, "amount_vs_prev5_avg_pct": None,
        }
    current_volume = _num(rows[-1].get(volume_key))
    current_amount = _num(rows[-1].get(amount_key))
    previous_volume = _num(rows[-2].get(volume_key)) if len(rows) >= 2 else None
    previous_amount = _num(rows[-2].get(amount_key)) if len(rows) >= 2 else None
    prior_volumes = [_num(item.get(volume_key)) for item in rows[-6:-1]]
    prior_amounts = [_num(item.get(amount_key)) for item in rows[-6:-1]]

    def pct_change(current, baseline):
        return (current / baseline - 1.0) * 100.0 if (
            current is not None and current >= 0 and baseline is not None and baseline > 0
        ) else None

    def vs_average(current, values):
        valid = [value for value in values if value is not None and value >= 0]
        return pct_change(current, sum(valid) / len(valid)) if len(valid) == 5 else None

    return {
        "volume_change_1d_pct": pct_change(current_volume, previous_volume),
        "volume_vs_prev5_avg_pct": vs_average(current_volume, prior_volumes),
        "amount_change_1d_pct": pct_change(current_amount, previous_amount),
        "amount_vs_prev5_avg_pct": vs_average(current_amount, prior_amounts),
    }


def _volume_price_confirmation(return_pct, volume_vs_average_pct, amount_vs_average_pct):
    if return_pct is None or volume_vs_average_pct is None or amount_vs_average_pct is None:
        return "INSUFFICIENT_DATA"
    if return_pct > 0 and volume_vs_average_pct > 0 and amount_vs_average_pct > 0:
        return "PRICE_VOLUME_CONFIRMED"
    if return_pct > 0:
        return "PRICE_UP_NO_FULL_VOLUME_CONFIRMATION"
    if volume_vs_average_pct > 0 and amount_vs_average_pct > 0:
        return "VOLUME_EXPANSION_WITH_WEAK_PRICE"
    return "NO_POSITIVE_VOLUME_CONFIRMATION"


def _rank_map(rows, field):
    ranked = []
    for row in rows:
        value = _num(row.get(field))
        if value is not None:
            ranked.append((str(row.get("sector_type", "")), str(row.get("sector_code", "")), value))
    result = {}
    for sector_type in ("industry", "concept"):
        group = sorted((item for item in ranked if item[0] == sector_type), key=lambda item: (-item[2], item[1]))
        for rank, (kind, code, _value) in enumerate(group, 1):
            result[(kind, code)] = rank
    return result


def build_auction_market_context(
    signal_date: str,
    stock_codes: Iterable[str],
    *,
    sector_daily_rows: Iterable[Mapping],
    membership_rows: Iterable[Mapping],
    decision_at: str,
    sector_flow_rows: Iterable[Mapping] = (),
    stock_daily_context: Mapping[str, Mapping] | None = None,
    sector_master_rows: Iterable[Mapping] = (),
    expected_trade_dates: Iterable[str] | None = None,
) -> list[dict]:
    """Build one context row per stock from exact prior-session membership.

    Sector data must include the signal date and up to five preceding trading
    sessions. The decision timestamp is the following auction's 09:26 (or later).
    Both sector rows and membership snapshots must have timezone-aware
    collected_at timestamps no later than decision_at.
    """
    expected_dates = list(expected_trade_dates or [])
    if expected_dates and (expected_dates != sorted(set(expected_dates)) or expected_dates[-1] != signal_date):
        raise ValueError("expected_trade_dates must be unique, sorted, and end on signal_date")
    expected_date_set = set(expected_dates)
    decision = _timestamp(decision_at)
    if decision is None:
        raise ValueError("decision_at must be a timezone-aware ISO timestamp")
    if decision.strftime("%H:%M") < "09:26":
        raise ValueError("decision_at must not precede the 09:26 final-result availability")
    if decision.date().isoformat() <= signal_date:
        raise ValueError("decision_at must be later than the prior signal session")

    daily_by_sector = defaultdict(list)
    signal_rows = []
    for source in sector_daily_rows:
        row = dict(source)
        date = str(row.get("trade_date", ""))
        if date > signal_date:
            continue
        collected = _timestamp(row.get("collected_at"))
        if collected is None or collected > decision:
            continue
        kind, code = str(row.get("sector_type", "")), str(row.get("sector_code", ""))
        if kind not in {"industry", "concept"} or not code:
            continue
        daily_by_sector[(kind, code)].append(row)
        if date == signal_date:
            signal_rows.append(row)

    for rows in daily_by_sector.values():
        rows.sort(key=lambda item: str(item.get("trade_date", "")))

    master_by_type = defaultdict(list)
    for source in sector_master_rows:
        item = dict(source)
        if str(item.get("snapshot_date", "")) != signal_date:
            continue
        collected = _timestamp(item.get("collected_at"))
        if collected is None or collected > decision:
            continue
        kind = str(item.get("sector_type", ""))
        if kind in {"industry", "concept"} and item.get("sector_code"):
            master_by_type[kind].append(item)

    expected_codes = {}
    rank_scope = {}
    universe_expected_count = {}
    universe_master_complete = {}
    membership_expected_by_sector = {}
    membership_complete_by_sector = {}
    for kind in ("industry", "concept"):
        for item in master_by_type.get(kind, []):
            key = (kind, str(item.get("sector_code")))
            membership_expected_by_sector[key] = _num(item.get("membership_reported_total"))
            membership_complete_by_sector[key] = (
                str(item.get("membership_complete", "")).strip().lower() in {"true", "1"}
            )
    for kind in ("industry", "concept"):
        master_rows = master_by_type.get(kind, [])
        expected = {str(item.get("sector_code")) for item in master_rows}
        reported_totals = {
            _num(item.get("reported_total")) for item in master_rows
            if _num(item.get("reported_total")) is not None
        }
        complete = (
            bool(expected) and len(master_rows) == len(expected)
            and len(reported_totals) == 1 and next(iter(reported_totals)) == len(expected)
            and all(
                str(item.get("snapshot_complete", "")).strip().lower() in {"true", "1"}
                for item in master_rows
            )
        )
        actual_rows = [
            item for item in signal_rows
            if str(item.get("sector_type", "")) == kind and _num(item.get("change_pct")) is not None
        ]
        actual = {str(item.get("sector_code")) for item in actual_rows}
        actual_counts = defaultdict(int)
        for item in actual_rows:
            actual_counts[str(item.get("sector_code"))] += 1
        expected_codes[kind] = expected
        universe_expected_count[kind] = (
            _num(master_rows[0].get("reported_total")) if master_rows else None
        )
        universe_master_complete[kind] = complete
        rank_scope[kind] = (
            "FULL_UNIVERSE" if complete and actual == expected
            and all(count == 1 for count in actual_counts.values())
            else "PROVIDED_ROWS_ONLY"
        )

    ranks_1d = _rank_map(signal_rows, "change_pct")
    ranks_5d = {}
    for row in signal_rows:
        key = (str(row.get("sector_type", "")), str(row.get("sector_code", "")))
        history = [
            item for item in daily_by_sector[key]
            if str(item.get("trade_date", "")) <= signal_date
            and (not expected_dates or str(item.get("trade_date", "")) in expected_date_set)
        ]
        history_by_date = {str(item.get("trade_date", "")): item for item in history}
        required_five = expected_dates[-5:] if expected_dates else [
            str(item.get("trade_date", "")) for item in history[-5:]
        ]
        changes = [
            _num(history_by_date[day].get("change_pct"))
            for day in required_five if day in history_by_date
        ]
        value = _compound_pct(changes) if len(required_five) == 5 and len(changes) == 5 else None
        if value is not None:
            ranks_5d[key] = value
    rank5 = {}
    rank5_scope = {}
    for kind in ("industry", "concept"):
        group = sorted(
            ((key, value) for key, value in ranks_5d.items() if key[0] == kind),
            key=lambda item: (-item[1], item[0][1]),
        )
        rank5.update({key: rank for rank, (key, _value) in enumerate(group, 1)})
        actual_5d = {key[1] for key, _value in group}
        rank5_scope[kind] = (
            "FULL_UNIVERSE" if rank_scope[kind] == "FULL_UNIVERSE"
            and actual_5d == expected_codes[kind] else "PROVIDED_ROWS_ONLY"
        )

    memberships = defaultdict(list)
    members_by_sector = defaultdict(set)
    membership_available = {}
    for row in membership_rows:
        if str(row.get("snapshot_date", "")) != signal_date:
            continue
        if row.get("historical_membership") not in (False, "False", "false", 0, "0"):
            continue
        raw_stock_code = row.get("stock_code")
        if raw_stock_code is None or not str(raw_stock_code).strip():
            continue
        code = str(raw_stock_code).strip().split(".")[0].zfill(6)
        kind, sector_code = str(row.get("sector_type", "")), str(row.get("sector_code", ""))
        collected = _timestamp(row.get("collected_at"))
        if not code or kind not in {"industry", "concept"} or not sector_code:
            continue
        if collected is None or collected > decision:
            continue
        memberships[code].append((kind, sector_code))
        members_by_sector[(kind, sector_code)].add(code)
        membership_available[code] = max(membership_available.get(code, collected), collected)

    # Derive constituent breadth from the exact signal-date membership snapshot
    # and stock bars that have explicit point-in-time availability provenance.
    constituent_returns = defaultdict(list)
    constituent_available_at = {}
    for member_code, sector_keys in memberships.items():
        source = (stock_daily_context or {}).get(member_code, {})
        available = _timestamp(source.get("available_at"))
        if available is None or available > decision:
            continue
        member_rows = [
            item for item in source.get("rows", [])
            if str(item.get("date", item.get("trade_date", ""))) <= signal_date
            and (not expected_dates or str(item.get("date", item.get("trade_date", ""))) in expected_date_set)
        ]
        member_rows.sort(key=lambda item: str(item.get("date", item.get("trade_date", ""))))
        if len(member_rows) < 2:
            continue
        if expected_dates and (
            str(member_rows[-1].get("date", member_rows[-1].get("trade_date", ""))) != signal_date
            or str(member_rows[-2].get("date", member_rows[-2].get("trade_date", ""))) != expected_dates[-2]
        ):
            continue
        current, previous = member_rows[-1], member_rows[-2]
        current_date = str(current.get("date", current.get("trade_date", "")))
        current_volume = _num(current.get("volume"))
        status = str(current.get("tradestatus", "")).strip()
        current_close, previous_close = _num(current.get("close")), _num(previous.get("close"))
        if (current_date != signal_date or (status and status != "1")
                or current_volume is None or current_volume <= 0
                or current_close is None or previous_close is None
                or current_close <= 0 or previous_close <= 0):
            continue
        change = (current_close / previous_close - 1.0) * 100.0
        membership_stamp = membership_available.get(member_code)
        used_at = max(
            stamp for stamp in (available, membership_stamp) if stamp is not None
        )
        for key in set(sector_keys):
            constituent_returns[key].append(change)
            previous_stamp = constituent_available_at.get(key)
            constituent_available_at[key] = max(previous_stamp, used_at) if previous_stamp else used_at

    flow_by_sector = {}
    for source in sector_flow_rows:
        row = dict(source)
        if str(row.get("trade_date", "")) != signal_date:
            continue
        collected = _timestamp(row.get("collected_at"))
        if collected is None or collected > decision:
            continue
        key = (str(row.get("sector_type", "")), str(row.get("sector_code", "")))
        if key[0] in {"industry", "concept"} and key[1]:
            flow_by_sector[key] = row

    sector_features = {}
    for key, rows in daily_by_sector.items():
        signal = next((item for item in reversed(rows) if str(item.get("trade_date", "")) == signal_date), None)
        if signal is None:
            continue
        history = [
            item for item in rows
            if str(item.get("trade_date", "")) <= signal_date
            and (not expected_dates or str(item.get("trade_date", "")) in expected_date_set)
        ]
        history_by_date = {str(item.get("trade_date", "")): item for item in history}
        required_five = expected_dates[-5:] if expected_dates else [
            str(item.get("trade_date", "")) for item in history[-5:]
        ]
        changes = [
            _num(history_by_date[day].get("change_pct"))
            for day in required_five if day in history_by_date
        ]
        one_day = _num(signal.get("change_pct"))
        five_day = _compound_pct(changes) if len(required_five) == 5 and len(changes) == 5 else None
        volume_history = history
        if expected_dates and (
            len(history) < 2
            or str(history[-2].get("trade_date", "")) != expected_dates[-2]
            or str(history[-1].get("trade_date", "")) != signal_date
        ):
            volume_history = history[-1:]
        volume_metrics = _volume_features(volume_history)
        previous_candle = history[-2] if len(history) >= 2 else None
        if expected_dates and (
            previous_candle is None
            or str(previous_candle.get("trade_date", "")) != expected_dates[-2]
        ):
            previous_candle = None
        candle_metrics = _candle_features(signal, previous_candle)
        flow = flow_by_sector.get(key, {})
        sector_features[key] = {
            "change_1d": one_day,
            "change_5d": five_day,
            "amount_change_1d": volume_metrics["amount_change_1d_pct"],
            "volume_price_confirmation": _volume_price_confirmation(
                one_day, volume_metrics["volume_vs_prev5_avg_pct"],
                volume_metrics["amount_vs_prev5_avg_pct"],
            ),
            **{"volume_" + name.removeprefix("volume_"): value for name, value in volume_metrics.items() if name.startswith("volume_")},
            **{"amount_" + name.removeprefix("amount_"): value for name, value in volume_metrics.items() if name.startswith("amount_")},
            **{"candle_" + name: value for name, value in candle_metrics.items()},
            "main_net_inflow": _num(flow.get("main_net_inflow")),
            "flow_methodology": flow.get("flow_methodology"),
            "flow_collected_at": _timestamp(flow.get("collected_at")),
            "leader_change": _num(signal.get("leader_stock_change_pct")),
            "constituent_change_values": constituent_returns.get(key, []),
            "breadth_available_at": constituent_available_at.get(key),
            "breadth_member_count": membership_expected_by_sector.get(key),
            "breadth_members_received_count": len(members_by_sector.get(key, set())),
            "breadth_membership_complete": membership_complete_by_sector.get(key),
            "breadth_sample_count": len(constituent_returns.get(key, [])),
            "breadth_up_count": (sum(1 for value in constituent_returns.get(key, []) if value > 0) if constituent_returns.get(key) else None),
            "breadth_down_count": (sum(1 for value in constituent_returns.get(key, []) if value < 0) if constituent_returns.get(key) else None),
            "breadth_flat_count": (sum(1 for value in constituent_returns.get(key, []) if value == 0) if constituent_returns.get(key) else None),
            "breadth_coverage_pct": (
                len(constituent_returns.get(key, [])) / membership_expected_by_sector[key] * 100.0
                if membership_expected_by_sector.get(key) and
                len(constituent_returns.get(key, [])) <= membership_expected_by_sector[key]
                else None
            ),
            "top_constituent_change_pct": max(constituent_returns.get(key, []), default=None),
            "rank_1d": ranks_1d.get(key),
            "rank_5d": rank5.get(key),
            "collected_at": _timestamp(signal.get("collected_at")),
        }

    output = []
    for raw_code in stock_codes:
        code = str(raw_code).strip().split(".")[0].zfill(6)
        board = "main_sh" if code.startswith("60") else "main_sz" if code.startswith("00") else ""
        row = {
            "signal_date": signal_date,
            "board": board,
            "code": code,
            "industry_context": None,
            "concept_context": None,
            "industry_change_1d_pct": None,
            "industry_change_5d_pct": None,
            "industry_amount_change_1d_pct": None,
            "industry_volume_change_1d_pct": None,
            "industry_volume_vs_prev5_avg_pct": None,
            "industry_amount_vs_prev5_avg_pct": None,
            "industry_reversal_signal": None,
            "industry_volume_price_confirmation": None,
            "industry_close_position_pct": None,
            "industry_lower_shadow_pct_range": None,
            "industry_main_net_inflow": None,
            "industry_flow_methodology": None,
            "industry_leader_change_pct": None,
            "industry_rank": None,
            "industry_rank_5d": None,
            "industry_rank_universe_count": (len(expected_codes["industry"]) if rank_scope["industry"] == "FULL_UNIVERSE" else len({str(item.get("sector_code")) for item in signal_rows if item.get("sector_type") == "industry" and _num(item.get("change_pct")) is not None})),
            "industry_universe_expected_count": universe_expected_count["industry"],
            "industry_universe_master_complete": universe_master_complete["industry"],
            "industry_daily_received_count": len({
                str(item.get("sector_code")) for item in signal_rows
                if item.get("sector_type") == "industry" and _num(item.get("change_pct")) is not None
            }),
            "industry_daily_coverage_pct": (
                len({str(item.get("sector_code")) for item in signal_rows
                     if item.get("sector_type") == "industry" and _num(item.get("change_pct")) is not None})
                / universe_expected_count["industry"] * 100.0
                if universe_expected_count["industry"] else None
            ),
            "industry_flow_received_count": sum(1 for key in flow_by_sector if key[0] == "industry"),
            "industry_flow_coverage_pct": (
                sum(1 for key in flow_by_sector if key[0] == "industry")
                / universe_expected_count["industry"] * 100.0
                if universe_expected_count["industry"] else None
            ),
            "industry_rank_scope": rank_scope["industry"],
            "industry_rank_5d_scope": rank5_scope["industry"],
            "industry_rank_5d_universe_count": sum(1 for key in ranks_5d if key[0] == "industry"),
            "industry_breadth_up_count": None,
            "industry_breadth_down_count": None,
            "industry_breadth_flat_count": None,
            "industry_breadth_sample_count": None,
            "industry_breadth_member_count": None,
            "industry_breadth_members_received_count": None,
            "industry_breadth_membership_complete": None,
            "industry_breadth_coverage_pct": None,
            "industry_breadth_up_pct": None,
            "industry_breadth_down_pct": None,
            "industry_top_constituent_change_pct": None,
            "concept_change_1d_pct": None,
            "concept_change_5d_pct": None,
            "concept_amount_change_1d_pct": None,
            "concept_volume_change_1d_pct": None,
            "concept_volume_vs_prev5_avg_pct": None,
            "concept_amount_vs_prev5_avg_pct": None,
            "concept_reversal_signal": None,
            "concept_volume_price_confirmation": None,
            "concept_close_position_pct": None,
            "concept_lower_shadow_pct_range": None,
            "concept_main_net_inflow": None,
            "concept_flow_methodology": None,
            "concept_leader_change_pct": None,
            "concept_rank": None,
            "concept_rank_5d": None,
            "concept_rank_universe_count": (len(expected_codes["concept"]) if rank_scope["concept"] == "FULL_UNIVERSE" else len({str(item.get("sector_code")) for item in signal_rows if item.get("sector_type") == "concept" and _num(item.get("change_pct")) is not None})),
            "concept_universe_expected_count": universe_expected_count["concept"],
            "concept_universe_master_complete": universe_master_complete["concept"],
            "concept_daily_received_count": len({
                str(item.get("sector_code")) for item in signal_rows
                if item.get("sector_type") == "concept" and _num(item.get("change_pct")) is not None
            }),
            "concept_daily_coverage_pct": (
                len({str(item.get("sector_code")) for item in signal_rows
                     if item.get("sector_type") == "concept" and _num(item.get("change_pct")) is not None})
                / universe_expected_count["concept"] * 100.0
                if universe_expected_count["concept"] else None
            ),
            "concept_flow_received_count": sum(1 for key in flow_by_sector if key[0] == "concept"),
            "concept_flow_coverage_pct": (
                sum(1 for key in flow_by_sector if key[0] == "concept")
                / universe_expected_count["concept"] * 100.0
                if universe_expected_count["concept"] else None
            ),
            "concept_rank_scope": rank_scope["concept"],
            "concept_rank_5d_scope": rank5_scope["concept"],
            "concept_rank_5d_universe_count": sum(1 for key in ranks_5d if key[0] == "concept"),
            "concept_breadth_up_count": None,
            "concept_breadth_down_count": None,
            "concept_breadth_flat_count": None,
            "concept_breadth_sample_count": None,
            "concept_breadth_member_count": None,
            "concept_breadth_members_received_count": None,
            "concept_breadth_membership_complete": None,
            "concept_breadth_coverage_pct": None,
            "concept_breadth_up_pct": None,
            "concept_breadth_down_pct": None,
            "concept_top_constituent_change_pct": None,
            "stock_vs_industry_1d": None,
            "stock_vs_industry_5d": None,
            "stock_vs_concept_1d": None,
            "stock_vs_concept_5d": None,
            "stock_reversal_signal": None,
            "stock_volume_price_confirmation": None,
            "stock_close_position_pct": None,
            "stock_lower_shadow_pct_range": None,
            "stock_volume_change_1d_pct": None,
            "stock_volume_vs_prev5_avg_pct": None,
            "stock_amount_change_1d_pct": None,
            "stock_amount_vs_prev5_avg_pct": None,
            "stock_volume_vs_industry_pct": None,
            "stock_amount_vs_industry_pct": None,
            "market_context_status": "NOT_AVAILABLE",
            "market_context_reason": "NO_VALID_SIGNAL_DATE_MEMBERSHIP_OR_SECTOR_ROWS",
            "available_at": None,
        }
        by_type = {"industry": [], "concept": []}
        for key in memberships.get(code, []):
            feature = sector_features.get(key)
            if feature:
                by_type[key[0]].append(feature)
        timestamps = []
        has_sector_features = any(by_type.values())
        if has_sector_features and code in membership_available:
            timestamps.append(membership_available[code])
        for kind, features in by_type.items():
            if not features:
                continue
            prefix = kind
            values = {
                "change_1d": [x["change_1d"] for x in features],
                "change_5d": [x["change_5d"] for x in features],
                "amount_change_1d": [x["amount_change_1d"] for x in features],
                "volume_change_1d": [x["volume_change_1d_pct"] for x in features],
                "volume_vs_prev5": [x["volume_vs_prev5_avg_pct"] for x in features],
                "amount_vs_prev5": [x["amount_vs_prev5_avg_pct"] for x in features],
                "main_net_inflow": [x["main_net_inflow"] for x in features],
                "leader_change": [x["leader_change"] for x in features],
                "breadth_up_pct": [
                    x["breadth_up_count"] / x["breadth_sample_count"] * 100.0
                    for x in features if x["breadth_sample_count"] > 0
                ],
                "breadth_down_pct": [
                    x["breadth_down_count"] / x["breadth_sample_count"] * 100.0
                    for x in features if x["breadth_sample_count"] > 0
                ],
                "breadth_coverage_pct": [x["breadth_coverage_pct"] for x in features],
                "top_constituent_change": [x["top_constituent_change_pct"] for x in features],
            }
            def mean_valid(items):
                valid = [v for v in items if v is not None]
                return sum(valid) / len(valid) if valid else None
            row[prefix + "_context"] = "AVAILABLE"
            row[prefix + "_change_1d_pct"] = mean_valid(values["change_1d"])
            row[prefix + "_change_5d_pct"] = mean_valid(values["change_5d"])
            row[prefix + "_amount_change_1d_pct"] = mean_valid(values["amount_change_1d"])
            row[prefix + "_volume_change_1d_pct"] = mean_valid(values["volume_change_1d"])
            row[prefix + "_volume_vs_prev5_avg_pct"] = mean_valid(values["volume_vs_prev5"])
            row[prefix + "_amount_vs_prev5_avg_pct"] = mean_valid(values["amount_vs_prev5"])
            reversal_types = {x["candle_reversal_signal"] for x in features}
            row[prefix + "_reversal_signal"] = (
                "MIXED_REVERSAL" if {"BULLISH_REVERSAL", "BEARISH_REVERSAL"}.issubset(reversal_types)
                else "BULLISH_REVERSAL" if "BULLISH_REVERSAL" in reversal_types
                else "BEARISH_REVERSAL" if "BEARISH_REVERSAL" in reversal_types
                else "NO_CLEAR_REVERSAL" if "NO_CLEAR_REVERSAL" in reversal_types
                else "INSUFFICIENT_OHLC"
            )
            confirmations = {x["volume_price_confirmation"] for x in features}
            row[prefix + "_volume_price_confirmation"] = (
                "PRICE_VOLUME_CONFIRMED" if confirmations == {"PRICE_VOLUME_CONFIRMED"}
                else "MIXED_OR_PARTIAL" if "PRICE_VOLUME_CONFIRMED" in confirmations
                else "VOLUME_EXPANSION_WITH_WEAK_PRICE" if "VOLUME_EXPANSION_WITH_WEAK_PRICE" in confirmations
                else "INSUFFICIENT_DATA" if confirmations == {"INSUFFICIENT_DATA"}
                else "NO_POSITIVE_VOLUME_CONFIRMATION"
            )
            row[prefix + "_close_position_pct"] = mean_valid([x["candle_close_position_pct"] for x in features])
            row[prefix + "_lower_shadow_pct_range"] = mean_valid([x["candle_lower_shadow_pct_range"] for x in features])
            row[prefix + "_main_net_inflow"] = mean_valid(values["main_net_inflow"])
            methodologies = sorted({x["flow_methodology"] for x in features if x["flow_methodology"]})
            row[prefix + "_flow_methodology"] = ";".join(methodologies) if methodologies else None
            row[prefix + "_leader_change_pct"] = max(
                (v for v in values["leader_change"] if v is not None), default=None
            )
            row[prefix + "_breadth_up_pct"] = mean_valid(values["breadth_up_pct"])
            row[prefix + "_breadth_down_pct"] = mean_valid(values["breadth_down_pct"])
            row[prefix + "_breadth_coverage_pct"] = mean_valid(values["breadth_coverage_pct"])
            row[prefix + "_top_constituent_change_pct"] = max(
                (v for v in values["top_constituent_change"] if v is not None), default=None
            )
            if len(features) == 1:
                row[prefix + "_breadth_up_count"] = features[0]["breadth_up_count"]
                row[prefix + "_breadth_down_count"] = features[0]["breadth_down_count"]
                row[prefix + "_breadth_flat_count"] = features[0]["breadth_flat_count"]
                row[prefix + "_breadth_sample_count"] = features[0]["breadth_sample_count"]
                row[prefix + "_breadth_member_count"] = features[0]["breadth_member_count"]
                row[prefix + "_breadth_members_received_count"] = features[0]["breadth_members_received_count"]
                row[prefix + "_breadth_membership_complete"] = features[0]["breadth_membership_complete"]
            row[prefix + "_rank"] = min(
                (x["rank_1d"] for x in features if x["rank_1d"] is not None), default=None
            )
            row[prefix + "_rank_5d"] = min(
                (x["rank_5d"] for x in features if x["rank_5d"] is not None), default=None
            )
            timestamps.extend(x["collected_at"] for x in features if x["collected_at"])
            timestamps.extend(x["flow_collected_at"] for x in features if x["flow_collected_at"])
            timestamps.extend(x["breadth_available_at"] for x in features if x["breadth_available_at"])
        stock_source = (stock_daily_context or {}).get(code, {})
        stock_available = _timestamp(stock_source.get("available_at"))
        stock_rows = [
            item for item in stock_source.get("rows", [])
            if str(item.get("date", item.get("trade_date", ""))) <= signal_date
            and (not expected_dates or str(item.get("date", item.get("trade_date", ""))) in expected_date_set)
        ]
        stock_rows.sort(key=lambda item: str(item.get("date", item.get("trade_date", ""))))
        stock_closes = [_num(item.get("close")) for item in stock_rows[-6:]]
        stock_volume_history = stock_rows
        if expected_dates and (
            len(stock_rows) < 2
            or str(stock_rows[-2].get("date", stock_rows[-2].get("trade_date", ""))) != expected_dates[-2]
            or str(stock_rows[-1].get("date", stock_rows[-1].get("trade_date", ""))) != signal_date
        ):
            stock_volume_history = stock_rows[-1:]
        stock_volume_metrics = _volume_features(stock_volume_history)
        stock_previous_candle = stock_rows[-2] if len(stock_rows) >= 2 else None
        if expected_dates and (
            stock_previous_candle is None
            or str(stock_previous_candle.get("date", stock_previous_candle.get("trade_date", ""))) != expected_dates[-2]
        ):
            stock_previous_candle = None
        stock_candle_metrics = _candle_features(
            stock_rows[-1] if stock_rows else None,
            stock_previous_candle,
        )
        stock_last_date = str(stock_rows[-1].get("date", stock_rows[-1].get("trade_date", ""))) if stock_rows else ""
        stock_return_1d = None
        stock_return_5d = None
        if (stock_available is not None and stock_available <= decision
                and stock_last_date == signal_date and len(stock_closes) >= 2):
            previous_date_matches = (
                not expected_dates or
                str(stock_rows[-2].get("date", stock_rows[-2].get("trade_date", ""))) == expected_dates[-2]
            )
            if previous_date_matches and all(value is not None and value > 0 for value in stock_closes[-2:]):
                stock_return_1d = (stock_closes[-1] / stock_closes[-2] - 1.0) * 100.0
            exact_six_sessions = (
                len(stock_closes) == 6 and (
                    not expected_dates or [
                        str(item.get("date", item.get("trade_date", ""))) for item in stock_rows[-6:]
                    ] == expected_dates
                )
            )
            if exact_six_sessions and all(value is not None and value > 0 for value in stock_closes):
                stock_return_5d = (stock_closes[-1] / stock_closes[0] - 1.0) * 100.0
                row["stock_reversal_signal"] = stock_candle_metrics["reversal_signal"]
                row["stock_volume_price_confirmation"] = _volume_price_confirmation(
                    stock_return_1d, stock_volume_metrics["volume_vs_prev5_avg_pct"],
                    stock_volume_metrics["amount_vs_prev5_avg_pct"],
                )
                row["stock_close_position_pct"] = stock_candle_metrics["close_position_pct"]
                row["stock_lower_shadow_pct_range"] = stock_candle_metrics["lower_shadow_pct_range"]
                row["stock_volume_change_1d_pct"] = stock_volume_metrics["volume_change_1d_pct"]
                row["stock_volume_vs_prev5_avg_pct"] = stock_volume_metrics["volume_vs_prev5_avg_pct"]
                row["stock_amount_change_1d_pct"] = stock_volume_metrics["amount_change_1d_pct"]
                row["stock_amount_vs_prev5_avg_pct"] = stock_volume_metrics["amount_vs_prev5_avg_pct"]
        if stock_available is not None and (stock_return_1d is not None or stock_return_5d is not None):
            timestamps.append(stock_available)
        for kind in ("industry", "concept"):
            features = by_type[kind]
            sector_1d = [x["change_1d"] for x in features if x["change_1d"] is not None]
            sector_5d = [x["change_5d"] for x in features if x["change_5d"] is not None]
            if stock_return_1d is not None and sector_1d:
                row["stock_vs_" + kind + "_1d"] = stock_return_1d - sum(sector_1d) / len(sector_1d)
            if stock_return_5d is not None and sector_5d:
                row["stock_vs_" + kind + "_5d"] = stock_return_5d - sum(sector_5d) / len(sector_5d)
        industry_volume = [x["volume_vs_prev5_avg_pct"] for x in by_type["industry"] if x["volume_vs_prev5_avg_pct"] is not None]
        industry_amount = [x["amount_vs_prev5_avg_pct"] for x in by_type["industry"] if x["amount_vs_prev5_avg_pct"] is not None]
        if row["stock_volume_vs_prev5_avg_pct"] is not None and industry_volume:
            row["stock_volume_vs_industry_pct"] = row["stock_volume_vs_prev5_avg_pct"] - sum(industry_volume) / len(industry_volume)
        if row["stock_amount_vs_prev5_avg_pct"] is not None and industry_amount:
            row["stock_amount_vs_industry_pct"] = row["stock_amount_vs_prev5_avg_pct"] - sum(industry_amount) / len(industry_amount)
        if has_sector_features and timestamps:
            available = max(timestamps)
            row["available_at"] = available.isoformat()
            row["market_context_status"] = "AVAILABLE"
            row["market_context_reason"] = ""
        output.append(row)
    return output
