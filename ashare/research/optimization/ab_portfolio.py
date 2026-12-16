"""Account-level A/B similarity portfolio simulation; research only."""
from __future__ import annotations

import csv
import json
import math
import os
from collections import defaultdict
from pathlib import Path
from typing import Any, Mapping, Sequence

from ashare.research.optimization.ab_template_similarity import (
    BOARDS, THRESHOLDS, build_study, finite,
)

HORIZONS = (1, 3, 5, 8, 10)
MAX_POSITIONS = (5, 10)
SLIPPAGE_BPS = (10, 20, 30)
INITIAL_CAPITAL = 1_000_000.0
COMMISSION_RATE = 0.0003
STAMP_DUTY_RATE = 0.0005
TRANSFER_RATE = 0.00001
MAX_PARTICIPATION = 0.05


def _limit_pct(row: Mapping[str, Any], board: str) -> float:
    name = str(row.get("name", "")).upper()
    is_st = "ST" in name or str(row.get("isST", "")) == "1"
    if board in ("star", "chinext"):
        return 0.20
    return 0.05 if is_st else 0.10


def _locked(row: Mapping[str, Any], board: str, side: str, previous_close: float | None = None) -> bool:
    op, hi, lo, close = (finite(row.get(k)) for k in ("open", "high", "low", "close"))
    prev = finite(previous_close if previous_close is not None else row.get("previous_close"))
    if any(x is None for x in (op, hi, lo, close)):
        return False
    one_price = abs(hi - lo) < 1e-9 and abs(lo - close) < 1e-9 and abs(close - op) < 1e-9
    if not one_price:
        return False
    # Unknown previous close: fail closed rather than assuming an executable fill.
    if prev is None:
        return True
    pct = _limit_pct(row, board)
    cap_up = round(prev * (1 + pct) + 1e-9, 2)
    cap_down = round(prev * (1 - pct) + 1e-9, 2)
    return (side == "BUY" and close >= cap_up - 0.011) or (
        side == "SELL" and close <= cap_down + 0.011
    )


def _fee(gross: float, *, side: str) -> float:
    commission = max(5.0, gross * COMMISSION_RATE)
    transfer = gross * TRANSFER_RATE
    stamp = gross * STAMP_DUTY_RATE if side == "SELL" else 0.0
    return commission + transfer + stamp


def _nav(cash: float, positions: Mapping[str, dict[str, Any]]) -> float:
    return cash + sum(p["shares"] * p["mark_price"] for p in positions.values())


def _simulate_one(
    events: Sequence[dict[str, Any]], board_rows: Mapping[str, Any],
    dates: Sequence[str], *, family: str, threshold: float, holding_days: int,
    max_positions: int, slippage_bps: float, initial_capital: float = INITIAL_CAPITAL,
) -> dict[str, Any]:
    score_key = "similarity_A" if family == "A" else "similarity_B"
    date_index = {d: i for i, d in enumerate(dates)}
    val_dates = sorted({x["date"] for x in events if x.get("split") == "validation"})
    if not val_dates:
        return {"status": "NO_VALIDATION_EVENTS", "family": family, "threshold": threshold}
    val_start, val_end = val_dates[0], val_dates[-1]
    start_i, end_i = date_index[val_start], date_index[val_end]
    candidates_by_day = defaultdict(list)
    for event in events:
        if event.get("split") != "validation":
            continue
        score = finite(event.get(score_key))
        i = date_index[event["date"]]
        if score is None or score < threshold or i + 1 + holding_days > end_i:
            continue
        candidates_by_day[event["date"]].append(event)

    cash = float(initial_capital)
    positions: dict[str, dict[str, Any]] = {}
    pending = []
    daily = []
    trades = []
    blocked_entries = blocked_exits = missing_bars = 0
    turnover_value = 0.0
    exposure_sum = 0.0
    peak = float(initial_capital)
    max_dd = 0.0
    max_dd_duration = current_dd_duration = 0
    last_nav = float(initial_capital)
    max_concurrent = 0
    trade_day_count = 0
    max_single_position_pct = 0.0
    max_board_concentration_pct = 0.0

    for i in range(start_i, end_i + 1):
        day = dates[i]
        # Execute prior-session signals at today's open. T+1 is enforced by
        # requiring the planned exit index to be strictly after entry index.
        todays = sorted(pending, key=lambda x: (-float(x[score_key]), x["code"]))
        pending = []
        filled_entries_today = 0
        for event in todays:
            if len(positions) >= max_positions:
                continue
            key = event["board"] + ":" + event["code"]
            if key in positions:
                continue
            bar = board_rows[event["board"]][event["code"]].get(day)
            if bar is None:
                blocked_entries += 1
                continue
            if _locked(bar, event["board"], "BUY", previous_close=finite(event.get("close"))):
                blocked_entries += 1
                continue
            op = finite(bar.get("open"))
            prev_close = finite(bar.get("previous_close"))
            amount_cap = finite(event.get("avg_amount_20"))
            if op is None or op <= 0 or amount_cap is None or amount_cap <= 0:
                blocked_entries += 1
                continue
            # Position target is one equal-weight slot, constrained by cash and
            # 5% of trailing 20-session average turnover known at signal time.
            current_nav = _nav(cash, positions)
            budget = min(current_nav / max_positions, cash / 1.002,
                         amount_cap * MAX_PARTICIPATION)
            fill_price = op * (1 + slippage_bps / 10000.0)
            shares = int(budget / fill_price / 100) * 100
            if shares <= 0:
                blocked_entries += 1
                continue
            gross = shares * fill_price
            cost = gross + _fee(gross, side="BUY")
            while shares > 0 and cost > cash:
                shares -= 100
                gross = shares * fill_price
                cost = gross + _fee(gross, side="BUY") if shares else 0.0
            if shares <= 0:
                blocked_entries += 1
                continue
            cash -= cost
            turnover_value += gross
            entry_index = i
            position = {
                "key": key, "board": event["board"], "code": event["code"],
                "name": event.get("name", ""), "family": family,
                "signal_date": event["date"], "entry_date": day,
                "entry_index": entry_index, "planned_exit_index": entry_index + holding_days,
                "entry_price": fill_price, "shares": shares, "mark_price": op,
                "entry_cost": cost, "score": float(event[score_key]),
                "avg_amount_20": amount_cap, "last_mark_price": op,
            }
            positions[key] = position
            filled_entries_today += 1
            trades.append({"side": "BUY", **{k: position[k] for k in (
                "code", "board", "signal_date", "entry_date", "entry_price", "shares", "score")},
                "gross_value": gross, "fees": cost - gross})
        max_concurrent = max(max_concurrent, len(positions))

        # Mark and process exits at the close. A locked limit-down bar blocks
        # sale; the position remains open and is retried on later sessions.
        for key, position in list(positions.items()):
            bar = board_rows[position["board"]][position["code"]].get(day)
            if bar is None:
                missing_bars += 1
                continue
            close = finite(bar.get("close"))
            if close is None or close <= 0:
                missing_bars += 1
                continue
            previous_close = finite(position.get("last_mark_price"))
            position["mark_price"] = close
            if i < position["planned_exit_index"]:
                position["last_mark_price"] = close
                continue
            if _locked(bar, position["board"], "SELL", previous_close=previous_close):
                blocked_exits += 1
                position["last_mark_price"] = close
                continue
            position["last_mark_price"] = close
            exit_price = close * (1 - slippage_bps / 10000.0)
            gross = position["shares"] * exit_price
            fees = _fee(gross, side="SELL")
            proceeds = gross - fees
            cash += proceeds
            turnover_value += gross
            pnl = proceeds - position["entry_cost"]
            trades.append({"side": "SELL", "code": position["code"], "board": position["board"],
                           "signal_date": position["signal_date"], "entry_date": position["entry_date"],
                           "exit_date": day, "entry_price": position["entry_price"],
                           "exit_price": exit_price, "shares": position["shares"],
                           "gross_value": gross, "fees": fees, "net_pnl": pnl,
                           "net_return_pct": pnl / position["entry_cost"] * 100.0,
                           "holding_sessions": i - position["entry_index"]})
            del positions[key]

        nav = _nav(cash, positions)
        peak = max(peak, nav)
        dd = (nav / peak - 1.0) * 100.0 if peak else 0.0
        max_dd = min(max_dd, dd)
        if dd < -1e-9:
            current_dd_duration += 1
        else:
            max_dd_duration = max(max_dd_duration, current_dd_duration)
            current_dd_duration = 0
        exposure = sum(p["shares"] * p["mark_price"] for p in positions.values())
        exposure_sum += exposure / nav if nav else 0.0
        if nav > 0:
            max_single_position_pct = max(max_single_position_pct, max(
                (p["shares"] * p["mark_price"] / nav * 100.0 for p in positions.values()), default=0.0))
            board_values = defaultdict(float)
            for p in positions.values():
                board_values[p["board"]] += p["shares"] * p["mark_price"]
            max_board_concentration_pct = max(max_board_concentration_pct,
                max((value / nav * 100.0 for value in board_values.values()), default=0.0))
        daily_return = (nav / last_nav - 1.0) * 100.0 if last_nav else 0.0
        if candidates_by_day.get(day):
            pending = list(candidates_by_day[day])
        daily.append({"date": day, "cash": cash, "position_count": len(positions),
                      "market_value": exposure, "nav": nav, "daily_return_pct": daily_return,
                      "drawdown_pct": dd, "exposure_pct": exposure / nav * 100.0 if nav else 0.0,
                      "orders_filled_today": filled_entries_today})
        last_nav = nav
        trade_day_count += bool(filled_entries_today)

    max_dd_duration = max(max_dd_duration, current_dd_duration)
    sells = [x for x in trades if x["side"] == "SELL"]
    wins = [x for x in sells if x["net_pnl"] > 0]
    gains = sum(x["net_pnl"] for x in sells if x["net_pnl"] > 0)
    losses = -sum(x["net_pnl"] for x in sells if x["net_pnl"] < 0)
    final_nav = daily[-1]["nav"] if daily else initial_capital
    total_return = (final_nav / initial_capital - 1) * 100.0
    annualized = ((final_nav / initial_capital) ** (252 / max(len(daily), 1)) - 1) * 100.0 if final_nav > 0 else -100.0
    return {
        "status": "COMPLETED",
        "family": family, "threshold": threshold, "holding_days": holding_days,
        "max_positions": max_positions, "slippage_bps_each_side": slippage_bps,
        "initial_capital": initial_capital, "final_nav": final_nav,
        "total_return_pct": total_return, "annualized_return_pct": annualized,
        "account_max_drawdown_pct": max_dd,
        "max_drawdown_duration_sessions": max_dd_duration,
        "closed_trades": len(sells), "win_rate_pct": len(wins) / len(sells) * 100 if sells else None,
        "profit_factor": gains / losses if losses else (None if not gains else "inf"),
        "average_exposure_pct": exposure_sum / len(daily) * 100 if daily else 0.0,
        "turnover_to_initial_capital": turnover_value / initial_capital,
        "max_concurrent_positions": max_concurrent,
        "max_single_position_pct": max_single_position_pct,
        "max_board_concentration_pct": max_board_concentration_pct,
        "open_positions_at_end": len(positions),
        "open_position_market_value": sum(p["shares"] * p["mark_price"] for p in positions.values()),
        "blocked_entries": blocked_entries, "blocked_exits": blocked_exits,
        "missing_execution_bars": missing_bars,
        "trade_days_with_orders": trade_day_count,
        "daily_nav": daily, "trades": trades,
        "risk_target_pass": max_dd >= -20.0,
        "scope": "account_level_daily_mark_to_market_research_simulation",
        "execution_assumptions": {
            "signal": "signal-day close; order submitted for next common session open",
            "holding_period": "H full trading sessions after entry session; exit at close; T+1 enforced",
            "position_sizing": "equal NAV/max_positions slot; capped by cash and 5% of trailing 20-session average amount",
            "costs": {"commission": COMMISSION_RATE, "commission_minimum": 5.0,
                      "stamp_duty_sell": STAMP_DUTY_RATE, "transfer_each_side": TRANSFER_RATE,
                      "slippage_bps_each_side": slippage_bps},
            "limit_lock": "one-price limit-up blocks buy; one-price limit-down blocks sell",
            "leverage": "none",
        },
        "warnings": [
            "Daily OHLC cannot resolve intraday order sequence; stop/target rules are not simulated here.",
            "If a held security has missing daily bars, mark-to-market is stale and is counted.",
            "A point-in-time historical universe is required to remove survivorship bias."
        ],
    }


def run_validation_portfolio() -> dict[str, Any]:
    rows, audit, context = build_study()
    events = [x for x in rows if x["split"] == "validation"]
    board_rows = context["board_rows"]
    dates = context["dates"]
    scenarios = []
    daily_nav_by_scenario = {}
    for family in ("A", "B"):
        for threshold in THRESHOLDS:
            for holding in HORIZONS:
                for positions in MAX_POSITIONS:
                    for slip in SLIPPAGE_BPS:
                        result = _simulate_one(
                            events, board_rows, dates, family=family, threshold=threshold,
                            holding_days=holding, max_positions=positions, slippage_bps=slip)
                        summary = {k: v for k, v in result.items() if k not in ("daily_nav", "trades")}
                        scenarios.append(summary)
                        key = f"{family}_{threshold:.2f}_{holding}d_{positions}p_{slip}bps"
                        daily_nav_by_scenario[key] = {"daily_nav": result.get("daily_nav", []),
                                                      "trades": result.get("trades", [])}
    selected = {}
    for family in ("A", "B"):
        viable = [x for x in scenarios if x.get("family") == family
                  and x.get("status") == "COMPLETED"
                  and x.get("closed_trades", 0) >= 20
                  and x.get("trade_days_with_orders", 0) >= 10
                  and x.get("account_max_drawdown_pct", -100) >= -20.0
                  and x.get("total_return_pct", -100) > 0]
        viable.sort(key=lambda x: (
            -float(x.get("total_return_pct", -100)),
            abs(float(x.get("account_max_drawdown_pct", -100))),
            -int(x.get("closed_trades", 0)),
        ))
        if viable:
            selected[family] = viable[0]
    root_value = os.getenv("ASHARE_RESEARCH_ROOT")
    root = Path(root_value) if root_value else Path("output/research/r001-ab-template-similarity")
    sim_value = os.getenv("ASHARE_SIMULATIONS_ROOT")
    sim_root = Path(sim_value) if sim_value else root / "simulations"
    root.mkdir(parents=True, exist_ok=True)
    sim_root.mkdir(parents=True, exist_ok=True)
    fields = sorted({k for row in scenarios for k in row})
    with (root / "ab_portfolio_validation_scenarios.csv").open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(scenarios)
    (sim_root / "ab_portfolio_validation_nav_and_trades.json").write_text(
        json.dumps(daily_nav_by_scenario, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    freeze = {
        "schema_version": 1, "status": "FROZEN_FROM_VALIDATION" if selected else "NO_VIABLE_VALIDATION_CONFIGURATION",
        "selection_rule": "predeclared grid; require >=20 closed trades, >=10 order days, positive return and account max drawdown no worse than -20%; rank by total return, then lower drawdown",
        "selected": selected,
        "test_policy": "No test forward labels or portfolio simulation in validation stage. Run test once only after this file and code SHA are frozen.",
        "dataset_split": audit["split"],
        "dataset_manifest_sha256": audit["dataset_manifest"]["sha256"],
        "repository_code_sha": os.getenv("ASHARE_CODE_SHA"),
    }
    (root / "ab_portfolio_validation_freeze.json").write_text(
        json.dumps(freeze, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    summary = {
        "status": "VALIDATION_PORTFOLIO_COMPLETE",
        "scenario_count": len(scenarios),
        "selected_family_count": len(selected),
        "selected": selected,
        "account_drawdown_definition": "daily marked-to-market account NAV including cash and open positions",
        "target_account_max_drawdown_pct": -20.0,
        "dataset_manifest_sha256": audit["dataset_manifest"]["sha256"],
        "test_status": "SEALED_NOT_RUN",
        "outputs": ["ab_portfolio_validation_scenarios.csv",
                    "ab_portfolio_validation_freeze.json",
                    "ab_portfolio_validation_nav_and_trades.json"],
        "data_limits": audit["anchors"],
    }
    (root / "ab_portfolio_validation_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    return summary


if __name__ == "__main__":
    print(json.dumps(run_validation_portfolio(), ensure_ascii=False, indent=2), flush=True)
