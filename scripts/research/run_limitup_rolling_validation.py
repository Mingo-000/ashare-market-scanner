"""R3.2 rolling, expanding-window out-of-fold validation.

Each fold selects a model using only its pre-test training period, enforces a
20-session label purge, and evaluates a non-overlapping test signal window.
Only next-session-open entries are treated as executable proxies.
"""
from __future__ import annotations

import csv
import json
import os
import re
from collections import defaultdict
from pathlib import Path
from statistics import mean

from scripts.research.run_limitup_daily_close_backtest import (
    COST_SCENARIOS,
    DEFAULT_COST_BPS,
    EXIT_POLICIES,
    FILTERS,
    MAX_HOLD,
    MODEL_FAMILIES,
    SIGNAL_TYPES,
    build_candidates,
    enrich_daily,
    evaluate_trade,
    passes_filter,
    summarize,
)
from scripts.research.analyze_limitup_events import load_daily_valid_rows

MIN_TRAIN_TRADES = 20
MIN_TRAIN_WIN_RATE = 0.52
PURGE_SESSIONS = 20
TEST_WINDOW_SESSIONS = 15
MAX_POSITIONS = 10
MAX_WEIGHT = 0.10


def build_rolling_folds(session_count: int) -> list[dict]:
    """Fixed expanding folds; test windows do not overlap and all labels mature."""
    folds = []
    test_start = 55
    while test_start < session_count - MAX_HOLD:
        train_end = test_start - PURGE_SESSIONS
        test_end = min(test_start + TEST_WINDOW_SESSIONS - 1, session_count - MAX_HOLD - 1)
        if train_end < 25 or test_end < test_start:
            break
        folds.append({
            "fold": len(folds) + 1,
            "train_start_index": 0,
            "train_end_exclusive": train_end,
            "purge_start_index": train_end,
            "purge_end_exclusive": test_start,
            "test_start_index": test_start,
            "test_end_index": test_end,
            "maturity_end_index": test_end + MAX_HOLD,
        })
        test_start = test_end + 1
    return folds


def _trade_rank(trade: dict) -> tuple:
    return (
        -(trade.get("close_position") if trade.get("close_position") is not None else 0.0),
        trade.get("volume5_ratio") if trade.get("volume5_ratio") is not None else 999.0,
        trade.get("signal_date", ""),
        trade.get("code", ""),
    )


def deduplicate_trades(trades: list[dict]) -> list[dict]:
    """One event opportunity per stock and entry date; choose by ex-ante signal rank."""
    best = {}
    for trade in trades:
        key = (trade.get("board"), trade.get("code"), trade.get("entry_date"))
        if key not in best or _trade_rank(trade) < _trade_rank(best[key]):
            best[key] = trade
    return sorted(best.values(), key=lambda x: (x["entry_date"], x.get("code", "")))


def _select_training_model(candidates, rows_by_date, date_index, fold):
    train_end = fold["train_end_exclusive"]
    test_start = fold["test_start_index"]
    eligible = []
    grid = []
    for family, exits in MODEL_FAMILIES.items():
        for signal_type in SIGNAL_TYPES:
            for filter_name in FILTERS:
                for exit_policy in exits:
                    train_trades = []
                    train_signals = []
                    for signal, rows in candidates:
                        signal_idx = date_index.get(signal["signal_date"], -1)
                        if signal_idx >= train_end or signal["signal_type"] != signal_type:
                            continue
                        if not passes_filter(signal, filter_name):
                            continue
                        trade = evaluate_trade(signal, rows, signal["_signal_index"], exit_policy, DEFAULT_COST_BPS)
                        if not trade or not trade.get("filled"):
                            continue
                        if date_index.get(trade["exit_date"], session_count_sentinel()) > test_start:
                            continue
                        trade.update({k: signal[k] for k in ("event_id", "board", "code", "signal_type", "signal_date")})
                        trade["close_position"] = signal.get("close_position")
                        trade["volume5_ratio"] = signal.get("volume5_ratio")
                        train_trades.append(trade)
                        train_signals.append(signal)
                    stats = summarize(deduplicate_trades(train_trades))
                    test_trades = []
                    for signal, rows in candidates:
                        signal_idx = date_index.get(signal["signal_date"], -1)
                        if not fold["test_start_index"] <= signal_idx <= fold["test_end_index"]:
                            continue
                        if signal["signal_type"] != signal_type or not passes_filter(signal, filter_name):
                            continue
                        trade = evaluate_trade(signal, rows, signal["_signal_index"], exit_policy, DEFAULT_COST_BPS)
                        if trade and trade.get("filled"):
                            trade.update({k: signal[k] for k in ("event_id", "board", "code", "signal_type", "signal_date")})
                            test_trades.append(trade)
                    row = {
                        "model_family": family, "signal_type": signal_type,
                        "filter": filter_name, "exit_policy": exit_policy,
                        "train": stats, "test": summarize(deduplicate_trades(test_trades)),
                    }
                    grid.append(row)
                    if (
                        stats["filled"] >= MIN_TRAIN_TRADES
                        and isinstance(stats["mean_net_pct"], (int, float))
                        and stats["mean_net_pct"] > 0
                        and isinstance(stats["median_net_pct"], (int, float))
                        and stats["median_net_pct"] > 0
                        and stats["win_rate"] is not None
                        and stats["win_rate"] >= MIN_TRAIN_WIN_RATE
                    ):
                        score = (
                            stats["mean_net_pct"] - max(0, abs(stats["trade_sequence_max_drawdown_pct"] or 0)) * 0.15,
                            stats["median_net_pct"], stats["win_rate"],
                        )
                        eligible.append((family, score, row))
    selected = {}
    for family in MODEL_FAMILIES:
        options = [x for x in eligible if x[0] == family]
        options.sort(key=lambda x: x[1], reverse=True)
        selected[family] = options[0][2] if options else None
    return selected, grid, {family: sum(1 for x in eligible if x[0] == family) for family in MODEL_FAMILIES}


def session_count_sentinel() -> int:
    return 10**9


def _evaluate_selected(candidates, selection, fold, date_index, cost_bps):
    if selection is None:
        return [], []
    test_start = fold["test_start_index"]
    test_end = fold["test_end_index"]
    selected_signals = []
    trades = []
    for signal, rows in candidates:
        signal_idx = date_index.get(signal["signal_date"], -1)
        if not test_start <= signal_idx <= test_end:
            continue
        if signal["signal_type"] != selection["signal_type"] or not passes_filter(signal, selection["filter"]):
            continue
        selected_signals.append((signal, rows))
        trade = evaluate_trade(signal, rows, signal["_signal_index"], selection["exit_policy"], cost_bps)
        if trade and trade.get("filled"):
            trade.update({
                "event_id": signal["event_id"], "board": signal["board"], "code": signal["code"],
                "signal_type": signal["signal_type"], "signal_date": signal["signal_date"],
                "close_position": signal.get("close_position"), "volume5_ratio": signal.get("volume5_ratio"),
                "exit_policy": selection["exit_policy"],
            })
            trades.append(trade)
    return selected_signals, deduplicate_trades(trades)


def _portfolio_simulation(trades, rows_by_code, all_dates):
    """Cash-constrained portfolio with mixed fold-specific exits and daily close marking."""
    by_entry = defaultdict(list)
    for trade in trades:
        by_entry[trade["entry_date"]].append(trade)
    for day in by_entry:
        by_entry[day].sort(key=_trade_rank)

    cash = 1.0
    active = []
    curve = []
    executed = []
    skipped_capacity = 0
    skipped_same_stock = 0
    max_concurrent = 0
    start = min((x["entry_date"] for x in trades), default=None)
    end = max((x["exit_date"] for x in trades), default=None)
    if not start:
        return {"executed_trades": 0, "portfolio_net_return_pct": 0.0,
                "portfolio_max_drawdown_pct": 0.0, "trade_win_rate": None,
                "trade_profit_factor": None, "max_concurrent_positions": 0,
                "skipped_position_limit": 0, "skipped_same_stock": 0, "daily_equity_curve": []}
    for day in all_dates:
        if day < start or day > end:
            continue
        still_open = []
        for pos in active:
            if pos["exit_date"] <= day:
                cash += pos["notional"] * (1.0 + pos["net_return_pct"] / 100.0)
                executed.append(pos)
            else:
                still_open.append(pos)
        active = still_open
        equity_before_entries = cash + sum(
            p["notional"] * p["mark_price"] / p["entry_price"] for p in active
        )
        held = {p["code"] for p in active}
        for trade in by_entry.get(day, []):
            if trade["code"] in held:
                skipped_same_stock += 1
                continue
            if len(active) >= MAX_POSITIONS:
                skipped_capacity += 1
                continue
            notional = min(cash, equity_before_entries * MAX_WEIGHT)
            if notional <= 0:
                skipped_capacity += 1
                continue
            active.append({**trade, "notional": notional, "mark_price": trade["entry_price"]})
            cash -= notional
            held.add(trade["code"])
        max_concurrent = max(max_concurrent, len(active))
        for pos in active:
            bar = rows_by_code.get(pos["board"], {}).get(pos["code"], {}).get(day)
            if bar:
                pos["mark_price"] = bar["close"]
        equity = cash + sum(p["notional"] * p["mark_price"] / p["entry_price"] for p in active)
        curve.append({"date": day, "equity": equity, "cash": cash, "positions": len(active)})
    final_equity = curve[-1]["equity"] if curve else cash
    peak = 1.0
    max_dd = 0.0
    for point in curve:
        peak = max(peak, point["equity"])
        max_dd = min(max_dd, (point["equity"] / peak - 1.0) * 100.0)
    returns = [x["net_return_pct"] for x in executed]
    wins = [x for x in returns if x > 0]
    losses = [-x for x in returns if x < 0]
    return {
        "executed_trades": len(executed),
        "portfolio_net_return_pct": (final_equity - 1.0) * 100.0,
        "portfolio_max_drawdown_pct": max_dd,
        "trade_win_rate": len(wins) / len(returns) if returns else None,
        "trade_profit_factor": sum(wins) / sum(losses) if losses else (None if not wins else "INF"),
        "max_concurrent_positions": max_concurrent,
        "skipped_position_limit": skipped_capacity,
        "skipped_same_stock": skipped_same_stock,
        "daily_equity_curve": curve,
    }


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
    folds = build_rolling_folds(len(all_dates))
    if len(folds) < 2:
        raise RuntimeError(f"Need at least two purged rolling folds; got {len(folds)}")

    rows_by_code_date = defaultdict(dict)
    for (board, code), rows in rows_by_code.items():
        rows_by_code_date[board][code] = {row["date"]: row for row in rows}

    family_results = {}
    for family in MODEL_FAMILIES:
        fold_results = []
        oof_trades = []
        selected_specs = []
        for fold in folds:
            selected, grid, eligible_counts = _select_training_model(candidates, rows_by_code_date, date_index, fold)
            choice = selected[family]
            signals, trades = _evaluate_selected(candidates, choice, fold, date_index, DEFAULT_COST_BPS)
            oof_trades.extend(trades)
            selected_specs.append({"fold": fold["fold"], "selection": choice, "signals": signals})
            fold_results.append({
                **fold,
                "train_period": [all_dates[0], all_dates[fold["train_end_exclusive"] - 1]],
                "purge_period": [all_dates[fold["purge_start_index"]], all_dates[fold["purge_end_exclusive"] - 1]],
                "test_period": [all_dates[fold["test_start_index"]], all_dates[fold["test_end_index"]]],
                "eligible_training_candidates": eligible_counts[family],
                "selected_model": choice,
                "test": summarize(trades),
                "grid_test_distribution_note": "Full per-fold grid retained in grid.csv; model choice uses training only.",
            })
        oof_trades = deduplicate_trades(oof_trades)
        cost_results = {}
        for cost in COST_SCENARIOS:
            cost_trades = []
            for spec in selected_specs:
                if not spec["selection"]:
                    continue
                fold = next(x for x in folds if x["fold"] == spec["fold"])
                _, trades = _evaluate_selected(candidates, spec["selection"], fold, date_index, cost)
                cost_trades.extend(trades)
            cost_results[str(int(cost))] = summarize(deduplicate_trades(cost_trades))
        oof_summary = summarize(oof_trades)
        family_results[family] = {
            "folds": fold_results,
            "oof_trade_summary_31bp": oof_summary,
            "sample_sufficiency": "MEETS_30_FILL_SCREEN" if oof_summary["filled"] >= 30 else "INSUFFICIENT_LT_30",
            "oof_portfolio_31bp": _portfolio_simulation(oof_trades, rows_by_code_date, all_dates),
            "cost_sensitivity": cost_results,
            "oof_trades": oof_trades,
        }

    signal_diagnostics = {}
    for signal_type in SIGNAL_TYPES:
        diagnostic_trades = []
        for fold in folds:
            for signal, rows in candidates:
                idx = date_index.get(signal["signal_date"], -1)
                if signal["signal_type"] != signal_type or not fold["test_start_index"] <= idx <= fold["test_end_index"]:
                    continue
                trade = evaluate_trade(signal, rows, signal["_signal_index"], "fixed_3d", DEFAULT_COST_BPS)
                if trade and trade.get("filled"):
                    trade.update({"event_id": signal["event_id"], "board": signal["board"],
                                  "code": signal["code"], "signal_type": signal_type,
                                  "close_position": signal.get("close_position"),
                                  "volume5_ratio": signal.get("volume5_ratio")})
                    diagnostic_trades.append(trade)
        diagnostic_trades = deduplicate_trades(diagnostic_trades)
        signal_diagnostics[signal_type] = {
            "method": "descriptive only: base filter + fixed_3d + 31bp; not a selected strategy",
            "oof": summarize(diagnostic_trades),
        }

    grid_path = research_root / "daily-close-rolling" / run_id
    grid_path.mkdir(parents=True, exist_ok=False)
    with (grid_path / "fold_grid.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        fields = ["fold", "family", "signal_type", "filter", "exit_policy",
                  "train_filled", "train_mean_net_pct", "train_median_net_pct", "train_win_rate", "train_pf",
                  "test_filled", "test_mean_net_pct", "test_median_net_pct", "test_win_rate", "test_pf",
                  "eligible_for_selection"]
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for fold in folds:
            selected, grid, eligible_counts = _select_training_model(candidates, rows_by_code_date, date_index, fold)
            for row in grid:
                stats = row["train"]
                writer.writerow({
                    "fold": fold["fold"], "family": row["model_family"], "signal_type": row["signal_type"],
                    "filter": row["filter"], "exit_policy": row["exit_policy"],
                    "train_filled": stats["filled"], "train_mean_net_pct": stats["mean_net_pct"],
                    "train_median_net_pct": stats["median_net_pct"], "train_win_rate": stats["win_rate"],
                    "train_pf": stats["profit_factor"],
                    "test_filled": row["test"]["filled"], "test_mean_net_pct": row["test"]["mean_net_pct"],
                    "test_median_net_pct": row["test"]["median_net_pct"], "test_win_rate": row["test"]["win_rate"],
                    "test_pf": row["test"]["profit_factor"],
                    "eligible_for_selection": bool(
                        stats["filled"] >= MIN_TRAIN_TRADES and stats["mean_net_pct"] is not None
                        and stats["mean_net_pct"] > 0 and stats["median_net_pct"] is not None
                        and stats["median_net_pct"] > 0 and stats["win_rate"] is not None
                        and stats["win_rate"] >= MIN_TRAIN_WIN_RATE
                    ),
                })
    output = {
        "status": "EXPLORATORY_PROVISIONAL",
        "run_id": run_id,
        "source_event_run_id": source_run_id,
        "daily_sessions": len(all_dates),
        "date_start": all_dates[0],
        "date_end": all_dates[-1],
        "event_candidates": len(events),
        "signal_candidates": len(candidates),
        "folds": [{
            **f,
            "train_period": [all_dates[0], all_dates[f["train_end_exclusive"] - 1]],
            "purge_period": [all_dates[f["purge_start_index"]], all_dates[f["purge_end_exclusive"] - 1]],
            "test_period": [all_dates[f["test_start_index"]], all_dates[f["test_end_index"]]],
            "maturity_end": all_dates[f["maturity_end_index"]],
        } for f in folds],
        "selection_rules": {
            "train_min_fills": MIN_TRAIN_TRADES, "train_min_win_rate": MIN_TRAIN_WIN_RATE,
            "purge_sessions": PURGE_SESSIONS, "test_window_sessions": TEST_WINDOW_SESSIONS,
            "entry": "next valid stock-session open; one-price limit-up is unfilled",
            "cost_bps": list(COST_SCENARIOS),
            "selection_uses_test_data": False,
        },
        "families": family_results,
        "signal_diagnostics": signal_diagnostics,
        "limitations": [
            "134-session history is short; rolling folds are repeated temporal tests, not independent market regimes.",
            "A/B/C model-family targets differ; do not pool their trades into one strategy.",
            "Daily open fills are proxies and cannot establish queue priority or intraday execution.",
            "Historical ST/delisting/security status and corporate actions remain unverified.",
            "A minimum of 30 OOF executable-proxy fills is a research sufficiency flag, not proof of profitability.",
        ],
    }
    (grid_path / "rolling_validation.json").write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({
        "status": output["status"], "run_id": run_id, "folds": len(folds),
        "output_dir": str(grid_path),
        "families": {
            k: {"oof": v["oof_trade_summary_31bp"], "portfolio": {
                "trades": v["oof_portfolio_31bp"]["executed_trades"],
                "net": v["oof_portfolio_31bp"]["portfolio_net_return_pct"],
                "drawdown": v["oof_portfolio_31bp"]["portfolio_max_drawdown_pct"],
            }} for k, v in family_results.items()
        },
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
