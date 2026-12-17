"""R3 daily-close relaunch backtest using only the existing main-board daily bars.

Entry is the next valid stock-session open after a signal confirmed at the close.
The same-day close is reported only as a non-executable reference elsewhere.
This script is exploratory and deliberately refuses to select a strategy unless
it clears minimum sample and out-of-sample stability gates.
"""
from __future__ import annotations

import csv
import json
import math
import os
import re
from collections import defaultdict
from pathlib import Path
from statistics import mean, median
from typing import Any

from scripts.research.analyze_limitup_events import SIGNAL_FIELDS, load_daily_valid_rows

MAX_HOLD = 20
DEFAULT_COST_BPS = 31.0  # illustrative round-trip: 6 commission + 5 sell stamp + 20 slippage
COST_SCENARIOS = (20.0, 31.0, 50.0)
SIGNAL_TYPES = ("low_volume_strength", "ma5_reclaim", "price_repair", "range_breakout")
FILTERS = ("base", "close_position_60", "close_position_70", "ma5_positive", "volume5_le_1")
MODEL_FAMILIES = {
    "A": ("first_limit_up_next_open", "fixed_1d", "fixed_3d", "fixed_5d"),
    "B": ("fixed_2d", "fixed_3d", "fixed_5d", "ma5_close_break"),
    "C": ("fixed_10d", "fixed_20d", "ma10_close_break", "t2_low_close_break"),
}
EXIT_POLICIES = tuple(dict.fromkeys(policy for policies in MODEL_FAMILIES.values() for policy in policies))


def _num(value: Any) -> float | None:
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (TypeError, ValueError):
        return None


def enrich_daily(rows_by_code: dict) -> dict:
    for rows in rows_by_code.values():
        for i, row in enumerate(rows):
            prior = rows[max(0, i - 5):i]
            row["ma5"] = mean(x["close"] for x in rows[max(0, i - 4):i + 1]) if i >= 4 else None
            row["ma10"] = mean(x["close"] for x in rows[max(0, i - 9):i + 1]) if i >= 9 else None
            row["volume5_prev"] = mean(x["volume"] for x in prior) if len(prior) == 5 else None
            span = row["high"] - row["low"]
            row["close_position"] = (row["close"] - row["low"]) / span if span > 0 else 0.5
            row["volume5_ratio"] = row["volume"] / row["volume5_prev"] if row["volume5_prev"] else None
            row["close_vs_ma5_pct"] = (row["close"] / row["ma5"] - 1) * 100 if row["ma5"] else None
            row["close_vs_ma10_pct"] = (row["close"] / row["ma10"] - 1) * 100 if row["ma10"] else None
    return rows_by_code


def passes_filter(row: dict, filter_name: str) -> bool:
    if filter_name == "base":
        return True
    if filter_name == "close_position_60":
        return row.get("close_position", 0) >= 0.60
    if filter_name == "close_position_70":
        return row.get("close_position", 0) >= 0.70
    if filter_name == "ma5_positive":
        return row.get("close_vs_ma5_pct") is not None and row["close_vs_ma5_pct"] > 0
    if filter_name == "volume5_le_1":
        return row.get("volume5_ratio") is not None and row["volume5_ratio"] <= 1.0
    raise ValueError(filter_name)


def _one_price(row: dict, key: str) -> bool:
    return bool(row.get(key)) and round(row["high"], 2) == round(row["low"], 2) == round(row["open"], 2) == round(row["close"], 2)


def evaluate_trade(signal: dict, rows: list[dict], signal_index: int, exit_policy: str,
                   cost_bps: float = DEFAULT_COST_BPS,
                   entry_mode: str = "next_open") -> dict | None:
    if entry_mode == "same_day_close_proxy":
        entry_index = signal_index
        entry_bar = rows[entry_index]
        if _one_price(entry_bar, "is_limit_up"):
            return {"filled": False, "reason": "SIGNAL_CLOSE_ONE_PRICE_LIMIT_UP"}
        entry_price = entry_bar["close"]
        first_hold_index = entry_index + 1
    elif entry_mode == "next_open":
        entry_index = signal_index + 1
        if entry_index >= len(rows):
            return None
        entry_bar = rows[entry_index]
        if _one_price(entry_bar, "is_limit_up"):
            return {"filled": False, "reason": "NEXT_OPEN_ONE_PRICE_LIMIT_UP"}
        entry_price = entry_bar["open"]
        first_hold_index = entry_index
    else:
        raise ValueError(f"Unsupported entry_mode: {entry_mode}")
    t2_low = _num(signal.get("_t2_low"))
    if exit_policy.startswith("fixed_"):
        hold = int(exit_policy.split("_")[1][:-1])
        target_exit_index = first_hold_index + hold
        if target_exit_index >= len(rows):
            return {"filled": False, "reason": "RIGHT_CENSORED"}
        exit_index = target_exit_index
        exit_reason = exit_policy
    elif exit_policy == "first_limit_up_next_open":
        exit_index = None
        exit_reason = None
        for i in range(first_hold_index, min(len(rows) - 1, first_hold_index + MAX_HOLD)):
            if rows[i].get("is_limit_up"):
                exit_index = i + 1
                exit_reason = "first_limit_up_next_open"
                break
        if exit_index is None:
            exit_index = first_hold_index + MAX_HOLD
            if exit_index >= len(rows):
                return {"filled": False, "reason": "RIGHT_CENSORED"}
            exit_reason = "max_hold_20d"
    else:
        exit_index = None
        exit_reason = None
        for i in range(first_hold_index, min(len(rows) - 1, first_hold_index + MAX_HOLD)):
            bar = rows[i]
            triggered = (
                exit_policy == "ma5_close_break" and bar.get("ma5") is not None and bar["close"] < bar["ma5"]
            ) or (
                exit_policy == "ma10_close_break" and bar.get("ma10") is not None and bar["close"] < bar["ma10"]
            ) or (
                exit_policy == "t2_low_close_break" and t2_low is not None and bar["close"] < t2_low
            )
            if triggered:
                exit_index = i + 1
                exit_reason = exit_policy
                break
        if exit_index is None:
            # Bound every stop policy to the same 20-session maximum holding window.
            exit_index = first_hold_index + MAX_HOLD
            if exit_index >= len(rows):
                return {"filled": False, "reason": "RIGHT_CENSORED"}
            exit_reason = "max_hold_20d"
    # A one-price limit-down exit is not assumed executable; defer until an open is not locked.
    deferred = 0
    while exit_index < len(rows) and _one_price(rows[exit_index], "is_limit_down"):
        exit_index += 1
        deferred += 1
    if exit_index >= len(rows):
        return {"filled": False, "reason": "EXIT_LOCKED_OR_RIGHT_CENSORED"}
    exit_price = rows[exit_index]["open"]
    held_path = rows[first_hold_index:exit_index]
    if not held_path:
        return None
    gross = (exit_price / entry_price - 1.0) * 100.0
    net = gross - cost_bps / 100.0
    return {
        "filled": True,
        "signal_date": signal["signal_date"],
        "entry_date": entry_bar["date"],
        "exit_date": rows[exit_index]["date"],
        "entry_mode": entry_mode,
        "entry_is_executable": entry_mode == "next_open",
        "entry_price": entry_price,
        "exit_price": exit_price,
        "gross_return_pct": gross,
        "net_return_pct": net,
        "mfe_pct": (max(x["high"] for x in held_path) / entry_price - 1.0) * 100.0,
        "mae_pct": (min(x["low"] for x in held_path) / entry_price - 1.0) * 100.0,
        "again_limit_up_hit": any(bool(x.get("is_limit_up")) for x in held_path),
        "holding_sessions": exit_index - first_hold_index,
        "exit_reason": exit_reason,
        "exit_deferred_sessions": deferred,
        "cost_bps_round_trip": cost_bps,
    }


def build_candidates(events: list[dict], rows_by_code: dict) -> list[dict]:
    indexes = {key: {row["date"]: i for i, row in enumerate(rows)} for key, rows in rows_by_code.items()}
    output = []
    for event in events:
        if event.get("setup_status") != "READY":
            continue
        key = (str(event.get("board")), str(event.get("code")))
        rows = rows_by_code.get(key, [])
        date_index = indexes.get(key, {})
        for signal_type, field in SIGNAL_FIELDS.items():
            if signal_type not in SIGNAL_TYPES:
                continue
            day = event.get(field)
            if not day or day not in date_index:
                continue
            i = date_index[day]
            signal_bar = rows[i]
            t2_index = date_index.get(str(event.get("t2_date") or ""))
            t2_low = rows[t2_index]["low"] if t2_index is not None else None
            signal = {
                "event_id": event.get("event_id"),
                "board": event.get("board"),
                "code": event.get("code"),
                "signal_type": signal_type,
                "signal_date": day,
                "_t2_low": _num(t2_low),
                "_signal_index": i,
            }
            signal.update({k: signal_bar.get(k) for k in
                           ("close_position", "volume5_ratio", "close_vs_ma5_pct", "close_vs_ma10_pct")})
            output.append((signal, rows))
    return output


def summarize(trades: list[dict]) -> dict:
    filled = [x for x in trades if x.get("filled")]
    returns = [x["net_return_pct"] for x in filled]
    wins = [x for x in returns if x > 0]
    losses = [-x for x in returns if x < 0]
    equity = 1.0
    peak = 1.0
    max_dd = 0.0
    for trade in sorted(filled, key=lambda x: (x["exit_date"], x["entry_date"], x.get("code", ""))):
        equity *= 1 + trade["net_return_pct"] / 100.0
        peak = max(peak, equity)
        max_dd = min(max_dd, (equity / peak - 1) * 100)
    return {
        "signals": len(trades),
        "filled": len(filled),
        "fill_rate": len(filled) / len(trades) if trades else None,
        "mean_net_pct": mean(returns) if returns else None,
        "median_net_pct": median(returns) if returns else None,
        "win_rate": len(wins) / len(returns) if returns else None,
        "profit_factor": sum(wins) / sum(losses) if losses else (None if not wins else "INF"),
        "trade_sequence_max_drawdown_pct": max_dd if filled else None,
        "mean_mfe_pct": mean(x["mfe_pct"] for x in filled) if filled else None,
        "mean_mae_pct": mean(x["mae_pct"] for x in filled) if filled else None,
        "again_limit_up_hit_rate": sum(bool(x.get("again_limit_up_hit")) for x in filled) / len(filled) if filled else None,
        "median_holding_sessions": median(x["holding_sessions"] for x in filled) if filled else None,
    }


def simulate_portfolio(candidate_signals, *, exit_policy, all_dates, test_start, test_end, max_positions=10, max_weight=0.10, cost_bps=DEFAULT_COST_BPS):
    """Cash-aware equal-weight portfolio with one active lot per stock."""
    date_index = {day: i for i, day in enumerate(all_dates)}
    proposed = []
    for signal, rows in candidate_signals:
        signal_idx = date_index.get(signal["signal_date"], -1)
        if signal_idx < test_start or signal_idx > test_end:
            continue
        trade = evaluate_trade(signal, rows, signal["_signal_index"], exit_policy, cost_bps)
        if trade and trade.get("filled"):
            trade.update({"code": signal["code"], "close_position": signal.get("close_position") or 0.0,
                          "volume5_ratio": signal.get("volume5_ratio") if signal.get("volume5_ratio") is not None else 999.0})
            proposed.append(trade)

    best = {}
    for trade in proposed:
        key = (trade["code"], trade["entry_date"])
        old = best.get(key)
        rank = (-trade["close_position"], trade["volume5_ratio"], trade["signal_date"])
        old_rank = (-old["close_position"], old["volume5_ratio"], old["signal_date"]) if old else None
        if old is None or rank < old_rank:
            best[key] = trade
    by_entry = defaultdict(list)
    for trade in best.values():
        by_entry[trade["entry_date"]].append(trade)
    for day in by_entry:
        by_entry[day].sort(key=lambda x: (-x["close_position"], x["volume5_ratio"], x["code"]))

    rows_by_code_date = {}
    for signal, rows in candidate_signals:
        rows_by_code_date.setdefault(signal["code"], {row["date"]: row for row in rows})

    cash = 1.0
    active = []
    curve = []
    executed = []
    skipped_capacity = 0
    skipped_same_stock = 0
    max_concurrent = 0
    for day in all_dates[test_start:]:
        remaining = []
        for position in active:
            if position["exit_date"] <= day:
                cash += position["notional"] * (1.0 + position["net_return_pct"] / 100.0)
                executed.append(position)
            else:
                remaining.append(position)
        active = remaining
        prior_equity = cash + sum(p["notional"] * p["mark_price"] / p["entry_price"] for p in active)
        held_codes = {p["code"] for p in active}
        for trade in by_entry.get(day, []):
            if trade["code"] in held_codes:
                skipped_same_stock += 1
                continue
            if len(active) >= max_positions:
                skipped_capacity += 1
                continue
            notional = min(cash, prior_equity * max_weight)
            if notional <= 0:
                skipped_capacity += 1
                continue
            active.append({**trade, "notional": notional, "mark_price": trade["entry_price"]})
            cash -= notional
            held_codes.add(trade["code"])
        max_concurrent = max(max_concurrent, len(active))
        for position in active:
            bar = rows_by_code_date.get(position["code"], {}).get(day)
            if bar is not None:
                position["mark_price"] = bar["close"]
        equity = cash + sum(p["notional"] * p["mark_price"] / p["entry_price"] for p in active)
        curve.append({"date": day, "equity": equity, "cash": cash, "positions": len(active)})

    final_equity = curve[-1]["equity"] if curve else cash
    peak = 1.0
    max_dd = 0.0
    previous = 1.0
    daily_returns = []
    for point in curve:
        peak = max(peak, point["equity"])
        max_dd = min(max_dd, (point["equity"] / peak - 1.0) * 100.0)
        daily_returns.append(point["equity"] / previous - 1.0)
        previous = point["equity"]
    returns = [p["net_return_pct"] for p in executed]
    wins = [x for x in returns if x > 0]
    losses = [-x for x in returns if x < 0]
    return {
        "initial_equity": 1.0,
        "final_equity": final_equity,
        "portfolio_net_return_pct": (final_equity - 1.0) * 100.0,
        "portfolio_max_drawdown_pct": max_dd,
        "executed_trades": len(executed),
        "trade_win_rate": len(wins) / len(returns) if returns else None,
        "trade_profit_factor": sum(wins) / sum(losses) if losses else (None if not wins else "INF"),
        "skipped_position_limit": skipped_capacity,
        "skipped_same_stock": skipped_same_stock,
        "max_concurrent_positions": max_concurrent,
        "max_positions": max_positions,
        "max_weight_per_position": max_weight,
        "daily_equity_curve": curve,
        "daily_return_volatility": (sum((x - mean(daily_returns)) ** 2 for x in daily_returns) / len(daily_returns)) ** 0.5 if daily_returns else None,
    }


def chronological_split(session_count: int) -> tuple[int, int, int]:
    """Half-window train, 20-session purge, and fully matured terminal test window."""
    train_end = max(25, int(session_count * 0.50))
    test_start = train_end + MAX_HOLD
    test_end = session_count - MAX_HOLD - 2
    if test_start >= test_end:
        raise RuntimeError("Insufficient daily history for purged train/test split")
    return train_end, test_start, test_end


def main() -> int:
    research_root = Path(os.environ["ASHARE_RESEARCH_ROOT"]).resolve()
    data_root = Path(os.environ["ASHARE_DATA_ROOT"]).resolve()
    run_id = re.sub(r"[^A-Za-z0-9_.-]", "_", os.getenv("ASHARE_RUN_ID") or os.getenv("GITHUB_RUN_ID") or "local")
    source_run_id = os.getenv("ASHARE_SOURCE_EVENT_RUN_ID", run_id)
    event_path = research_root / "r1-event-study" / source_run_id / "event_candidates.csv"
    if not event_path.is_file():
        raise FileNotFoundError(f"Missing R1 event candidates: {event_path}")
    with event_path.open("r", encoding="utf-8-sig", newline="") as stream:
        events = list(csv.DictReader(stream))
    rows_by_code = enrich_daily(load_daily_valid_rows(data_root))
    candidates = build_candidates(events, rows_by_code)
    all_dates = sorted({row["date"] for rows in rows_by_code.values() for row in rows})
    date_index = {day: i for i, day in enumerate(all_dates)}
    train_end, test_start, test_end = chronological_split(len(all_dates))
    records = []
    rejected = defaultdict(int)
    for signal, rows in candidates:
        if not passes_filter(signal, "base"):
            continue
        for exit_policy in EXIT_POLICIES:
            trade = evaluate_trade(signal, rows, signal["_signal_index"], exit_policy)
            if not trade or not trade.get("filled"):
                rejected[trade.get("reason", "NO_RESULT") if trade else "NO_RESULT"] += 1
                continue
            trade.update({k: signal[k] for k in ("event_id", "board", "code", "signal_type", "signal_date")})
            trade["signal_date_index"] = date_index.get(signal["signal_date"], -1)
            trade["exit_policy"] = exit_policy
            records.append(trade)

    signal_lookup = {(s["event_id"], s["signal_type"], s["signal_date"]): s for s, _ in candidates}
    grid = []
    for family, family_exits in MODEL_FAMILIES.items():
        for signal_type in SIGNAL_TYPES:
            for filter_name in FILTERS:
                for exit_policy in family_exits:
                    subset = [x for x in records if x["signal_type"] == signal_type
                              and passes_filter(signal_lookup.get((x["event_id"], signal_type, x["signal_date"]), {}), filter_name)
                              and x["exit_policy"] == exit_policy]
                    train = [x for x in subset if x["signal_date_index"] < train_end
                             and date_index[x["exit_date"]] <= test_start]
                    test = [x for x in subset if test_start <= x["signal_date_index"] <= test_end]
                    grid.append({
                        "model_family": family,
                        "signal_type": signal_type, "filter": filter_name, "exit_policy": exit_policy,
                        "train": summarize(train), "test": summarize(test),
                        "train_period_end": all_dates[train_end - 1],
                        "test_period_start": all_dates[test_start],
                        "test_period_end": all_dates[test_end],
                    })

    selected_by_family = {}
    for family in MODEL_FAMILIES:
        eligible = [x for x in grid if x["model_family"] == family
                    and x["train"]["filled"] >= 20
                    and isinstance(x["train"]["mean_net_pct"], (int, float))
                    and x["train"]["mean_net_pct"] > 0
                    and x["train"]["median_net_pct"] > 0
                    and x["train"]["win_rate"] is not None and x["train"]["win_rate"] >= 0.52]
        eligible.sort(key=lambda x: (
            x["train"]["mean_net_pct"] - max(0, abs(x["train"]["trade_sequence_max_drawdown_pct"] or 0)) * 0.15,
            x["train"]["median_net_pct"], x["train"]["win_rate"]
        ), reverse=True)
        selected = eligible[0] if eligible else None
        if selected:
            selected_test = selected["test"]
            selected["test"]["stability_gate_passed"] = bool(
                selected_test["filled"] >= 10
                and isinstance(selected_test["mean_net_pct"], (int, float))
                and selected_test["mean_net_pct"] > 0
                and selected_test["median_net_pct"] > 0
                and selected_test["win_rate"] is not None
                and selected_test["win_rate"] >= 0.50
            )
            cost_sensitivity = {}
            signal_rows = [(sig, rows) for sig, rows in candidates
                           if sig["signal_type"] == selected["signal_type"] and passes_filter(sig, selected["filter"])]
            for cost in COST_SCENARIOS:
                test_trades = []
                for sig, rows in signal_rows:
                    signal_idx = date_index.get(sig["signal_date"], -1)
                    if signal_idx < test_start or signal_idx > test_end:
                        continue
                    trade = evaluate_trade(sig, rows, sig["_signal_index"], selected["exit_policy"], cost)
                    if trade and trade.get("filled"):
                        trade.update({"code": sig["code"], "entry_date": trade["entry_date"]})
                        test_trades.append(trade)
                cost_sensitivity[str(int(cost))] = summarize(test_trades)
            close_proxy_trades = []
            for sig, rows in signal_rows:
                signal_idx = date_index.get(sig["signal_date"], -1)
                if signal_idx < test_start or signal_idx > test_end:
                    continue
                trade = evaluate_trade(sig, rows, sig["_signal_index"], selected["exit_policy"],
                                       DEFAULT_COST_BPS, entry_mode="same_day_close_proxy")
                if trade and trade.get("filled"):
                    close_proxy_trades.append(trade)
            portfolio_test = simulate_portfolio(
                signal_rows,
                exit_policy=selected["exit_policy"],
                all_dates=all_dates,
                test_start=test_start,
                test_end=test_end,
                max_positions=10,
                max_weight=0.10,
                cost_bps=DEFAULT_COST_BPS,
            )
            selected["test"]["portfolio_stability_gate_passed"] = bool(
                portfolio_test["executed_trades"] >= 10
                and portfolio_test["portfolio_net_return_pct"] > 0
                and portfolio_test["portfolio_max_drawdown_pct"] > -20.0
                and portfolio_test["trade_win_rate"] is not None
                and portfolio_test["trade_win_rate"] >= 0.50
            )
            selected["test"]["stability_gate_passed"] = bool(
                selected["test"].get("stability_gate_passed")
                and selected["test"]["portfolio_stability_gate_passed"]
            )
            selected_by_family[family] = {
                "selected": selected,
                "portfolio_test": portfolio_test,
                "eligible_training_candidates": len(eligible),
                "cost_sensitivity_test": cost_sensitivity,
                "same_day_close_proxy_test": {
                    **summarize(close_proxy_trades),
                    "executable": False,
                    "note": "theoretical signal-day close benchmark only; not an executable fill claim",
                },
            }
        else:
            selected_by_family[family] = {"selected": None, "eligible_training_candidates": len(eligible),
                                          "portfolio_test": None, "cost_sensitivity_test": {}, "same_day_close_proxy_test": None}

    output = {
        "status": "EXPLORATORY_PROVISIONAL",
        "run_id": run_id,
        "source_event_run_id": source_run_id,
        "daily_sessions": len(all_dates),
        "date_start": all_dates[0],
        "date_end": all_dates[-1],
        "event_candidates": len(events),
        "signal_candidates": len(candidates),
        "method": {
            "entry": "next valid stock-session open after signal-day close for executable-proxy selection",
            "same_day_close": "also reported as a non-executable theoretical benchmark for direct comparison",
            "fixed_exit": "open after N complete holding sessions; respects T+1",
            "stop_exit": "close trigger, exit next valid session open",
            "one_price_limit_up_entry": "unfilled",
            "one_price_limit_down_exit": "deferred until first non-locked open or censored",
            "round_trip_cost_bps_default": DEFAULT_COST_BPS,
            "cost_sensitivity_bps": list(COST_SCENARIOS),
            "split": {
                "train_signal_dates_before": all_dates[train_end],
                "purge_embargo_dates": [all_dates[train_end], all_dates[test_start - 1]],
                "test_signal_dates": [all_dates[test_start], all_dates[-MAX_HOLD - 2]],
                "max_horizon": MAX_HOLD,
                "note": "20-session outcome purge before test; final 20 sessions reserved for outcome maturity",
            },
            "selection_gate": "train >=20 fills, mean and median net return >0, win rate >=52%; test >=10 fills, mean and median >0, win rate >=50%",
            "limitations": [
                "daily bars cannot establish queue priority or exact open fills except one-price lock proxies",
                "historical ST, delisting and corporate actions remain unverified",
                "price-limit classification is provisional and uses name/current fields available in daily files",
                "event observations overlap in time; this is trade-level analysis, not a capital-constrained portfolio simulation",
                "no strategy is labelled stable/production-ready from this single short holdout",
            ],
        },
        "selection_by_family": selected_by_family,
        "eligible_training_candidates_by_family": {k: v["eligible_training_candidates"] for k, v in selected_by_family.items()},
        "grid": grid,
        "rejected_trade_reasons": dict(rejected),
        "cost_sensitivity_selected_test_by_family": {
            k: v["cost_sensitivity_test"] for k, v in selected_by_family.items()
        },
    }
    output_dir = research_root / "daily-close-backtest" / run_id
    output_dir.mkdir(parents=True, exist_ok=False)
    (output_dir / "daily_close_backtest.json").write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    with (output_dir / "model_grid.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        fields = ["model_family", "signal_type", "filter", "exit_policy", "train_period_end",
                  "test_period_start", "test_period_end", "train", "test"]
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for row in grid:
            writer.writerow({**row, "train": json.dumps(row["train"], ensure_ascii=False),
                             "test": json.dumps(row["test"], ensure_ascii=False)})
    print(json.dumps({"output_dir": str(output_dir), "selection_by_family": selected_by_family,
                      "eligible_training_candidates_by_family": {k: v["eligible_training_candidates"] for k, v in selected_by_family.items()},
                      "daily_sessions": len(all_dates)}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
