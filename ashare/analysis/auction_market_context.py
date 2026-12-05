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
) -> list[dict]:
    """Build one context row per stock from exact prior-session membership.

    Sector data must include the signal date and up to five preceding trading
    sessions. The decision timestamp is the following auction's 09:26 (or later).
    Both sector rows and membership snapshots must have timezone-aware
    collected_at timestamps no later than decision_at.
    """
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

    ranks_1d = _rank_map(signal_rows, "change_pct")
    ranks_5d = {}
    for row in signal_rows:
        key = (str(row.get("sector_type", "")), str(row.get("sector_code", "")))
        history = daily_by_sector[key]
        last_five = [item for item in history if str(item.get("trade_date", "")) <= signal_date][-5:]
        changes = [_num(item.get("change_pct")) for item in last_five]
        value = _compound_pct(changes) if len(changes) == 5 else None
        if value is not None:
            ranks_5d[key] = value
    rank5 = {}
    for kind in ("industry", "concept"):
        group = sorted(
            ((key, value) for key, value in ranks_5d.items() if key[0] == kind),
            key=lambda item: (-item[1], item[0][1]),
        )
        rank5.update({key: rank for rank, (key, _value) in enumerate(group, 1)})

    memberships = defaultdict(list)
    membership_available = {}
    for row in membership_rows:
        if str(row.get("snapshot_date", "")) != signal_date:
            continue
        if row.get("historical_membership") not in (False, "False", "false", 0, "0"):
            continue
        code = str(row.get("stock_code", "")).strip().split(".")[0].zfill(6)
        kind, sector_code = str(row.get("sector_type", "")), str(row.get("sector_code", ""))
        collected = _timestamp(row.get("collected_at"))
        if not code or kind not in {"industry", "concept"} or not sector_code:
            continue
        if collected is None or collected > decision:
            continue
        memberships[code].append((kind, sector_code))
        membership_available[code] = max(membership_available.get(code, collected), collected)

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
        history = [item for item in rows if str(item.get("trade_date", "")) <= signal_date]
        changes = [_num(item.get("change_pct")) for item in history[-5:]]
        one_day = _num(signal.get("change_pct"))
        five_day = _compound_pct(changes) if len(changes) == 5 else None
        previous_amount = _num(history[-2].get("amount")) if len(history) >= 2 else None
        amount = _num(signal.get("amount"))
        amount_change = ((amount / previous_amount) - 1.0) * 100.0 if (
            amount is not None and previous_amount is not None and previous_amount > 0
        ) else None
        flow = flow_by_sector.get(key, {})
        sector_features[key] = {
            "change_1d": one_day,
            "change_5d": five_day,
            "amount_change_1d": amount_change,
            "main_net_inflow": _num(flow.get("main_net_inflow")),
            "flow_methodology": flow.get("flow_methodology"),
            "flow_collected_at": _timestamp(flow.get("collected_at")),
            "leader_change": _num(signal.get("leader_stock_change_pct")),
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
            "industry_main_net_inflow": None,
            "industry_flow_methodology": None,
            "industry_leader_change_pct": None,
            "industry_rank": None,
            "industry_rank_5d": None,
            "concept_change_1d_pct": None,
            "concept_change_5d_pct": None,
            "concept_amount_change_1d_pct": None,
            "concept_main_net_inflow": None,
            "concept_flow_methodology": None,
            "concept_leader_change_pct": None,
            "concept_rank": None,
            "concept_rank_5d": None,
            "stock_vs_industry_1d": None,
            "stock_vs_industry_5d": None,
            "stock_vs_concept_1d": None,
            "stock_vs_concept_5d": None,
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
                "main_net_inflow": [x["main_net_inflow"] for x in features],
                "leader_change": [x["leader_change"] for x in features],
            }
            def mean_valid(items):
                valid = [v for v in items if v is not None]
                return sum(valid) / len(valid) if valid else None
            row[prefix + "_context"] = "AVAILABLE"
            row[prefix + "_change_1d_pct"] = mean_valid(values["change_1d"])
            row[prefix + "_change_5d_pct"] = mean_valid(values["change_5d"])
            row[prefix + "_amount_change_1d_pct"] = mean_valid(values["amount_change_1d"])
            row[prefix + "_main_net_inflow"] = mean_valid(values["main_net_inflow"])
            methodologies = sorted({x["flow_methodology"] for x in features if x["flow_methodology"]})
            row[prefix + "_flow_methodology"] = ";".join(methodologies) if methodologies else None
            row[prefix + "_leader_change_pct"] = max(
                (v for v in values["leader_change"] if v is not None), default=None
            )
            row[prefix + "_rank"] = min(
                (x["rank_1d"] for x in features if x["rank_1d"] is not None), default=None
            )
            row[prefix + "_rank_5d"] = min(
                (x["rank_5d"] for x in features if x["rank_5d"] is not None), default=None
            )
            timestamps.extend(x["collected_at"] for x in features if x["collected_at"])
            timestamps.extend(x["flow_collected_at"] for x in features if x["flow_collected_at"])
        stock_source = (stock_daily_context or {}).get(code, {})
        stock_available = _timestamp(stock_source.get("available_at"))
        stock_rows = [
            item for item in stock_source.get("rows", [])
            if str(item.get("date", item.get("trade_date", ""))) <= signal_date
        ]
        stock_rows.sort(key=lambda item: str(item.get("date", item.get("trade_date", ""))))
        stock_closes = [_num(item.get("close")) for item in stock_rows[-6:]]
        stock_last_date = str(stock_rows[-1].get("date", stock_rows[-1].get("trade_date", ""))) if stock_rows else ""
        stock_return_1d = None
        stock_return_5d = None
        if (stock_available is not None and stock_available <= decision
                and stock_last_date == signal_date and len(stock_closes) >= 2):
            if all(value is not None and value > 0 for value in stock_closes):
                stock_return_1d = (stock_closes[-1] / stock_closes[-2] - 1.0) * 100.0
                if len(stock_closes) == 6:
                    stock_return_5d = (stock_closes[-1] / stock_closes[0] - 1.0) * 100.0
                timestamps.append(stock_available)
        for kind in ("industry", "concept"):
            features = by_type[kind]
            sector_1d = [x["change_1d"] for x in features if x["change_1d"] is not None]
            sector_5d = [x["change_5d"] for x in features if x["change_5d"] is not None]
            if stock_return_1d is not None and sector_1d:
                row["stock_vs_" + kind + "_1d"] = stock_return_1d - sum(sector_1d) / len(sector_1d)
            if stock_return_5d is not None and sector_5d:
                row["stock_vs_" + kind + "_5d"] = stock_return_5d - sum(sector_5d) / len(sector_5d)
        if has_sector_features and timestamps:
            available = max(timestamps)
            row["available_at"] = available.isoformat()
            row["market_context_status"] = "AVAILABLE"
            row["market_context_reason"] = ""
        output.append(row)
    return output
