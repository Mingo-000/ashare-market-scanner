"""R3.3 pre-declared OOF diagnostics for entry quality and holding horizon.

This is a diagnostic, not an optimizer: it reports one-dimensional strata and
fixed holding horizons on the existing purged OOF windows. No test-set winner
is selected. Entries use next valid stock-session open and round-trip costs.
"""
from __future__ import annotations

import csv
import json
import os
import re
from collections import defaultdict
from pathlib import Path
from statistics import mean, median

from scripts.research.analyze_limitup_events import load_daily_valid_rows
from scripts.research.run_limitup_daily_close_backtest import (
    COST_SCENARIOS, DEFAULT_COST_BPS, build_candidates, deduplicate_trades,
    enrich_daily, evaluate_trade, summarize,
)
from scripts.research.run_limitup_rolling_validation import build_rolling_folds

EXIT_POLICIES = ("fixed_1d", "fixed_2d", "fixed_3d", "fixed_5d")
SIGNAL_TYPES = ("low_volume_strength", "ma5_reclaim", "price_repair", "range_breakout")


def bucket_value(dimension: str, value):
    try:
        x = float(value)
    except (TypeError, ValueError):
        return "MISSING"
    if dimension == "volume5_ratio":
        return "<0.5" if x < 0.5 else "0.5-0.8" if x < 0.8 else "0.8-1.0" if x < 1 else ">=1.0"
    if dimension == "close_position":
        return "<0.4" if x < 0.4 else "0.4-0.6" if x < 0.6 else "0.6-0.8" if x < 0.8 else ">=0.8"
    if dimension == "close_vs_ma10_pct":
        return "<=0" if x <= 0 else "0-3" if x <= 3 else "3-5" if x <= 5 else ">5"
    if dimension == "entry_gap_pct":
        return "<=-1" if x <= -1 else "-1-0" if x <= 0 else "0-1" if x <= 1 else "1-2" if x <= 2 else ">2"
    raise ValueError(dimension)


def _wilson(wins: int, n: int):
    if n == 0:
        return None, None
    z = 1.96
    p = wins / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / d
    return max(0.0, c - h), min(1.0, c + h)


def _trade_key(trade):
    return (trade.get("board"), trade.get("code"), trade.get("entry_date"))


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
    dimensions = ("volume5_ratio", "close_position", "close_vs_ma10_pct", "entry_gap_pct")
    grouped = defaultdict(list)
    candidate_count = 0

    for signal, rows in candidates:
        if signal["signal_type"] not in SIGNAL_TYPES:
            continue
        signal_idx = date_index.get(signal["signal_date"], -1)
        fold = next((f for f in folds if f["test_start_index"] <= signal_idx <= f["test_end_index"]), None)
        if fold is None:
            continue
        entry_idx = signal["_signal_index"] + 1
        if entry_idx >= len(rows):
            continue
        entry_bar = rows[entry_idx]
        signal_close = rows[signal["_signal_index"]]["close"]
        gap = (entry_bar["open"] / signal_close - 1.0) * 100.0
        enriched = dict(signal)
        enriched["entry_gap_pct"] = gap
        candidate_count += 1
        for dimension in dimensions:
            bucket = bucket_value(dimension, enriched.get(dimension))
            for exit_policy in EXIT_POLICIES:
                for cost in COST_SCENARIOS:
                    trade = evaluate_trade(enriched, rows, enriched["_signal_index"], exit_policy, cost)
                    if not trade or not trade.get("filled"):
                        continue
                    trade.update({
                        "board": enriched["board"], "code": enriched["code"],
                        "signal_type": enriched["signal_type"], "signal_date": enriched["signal_date"],
                        "fold": fold["fold"], "dimension": dimension, "bucket": bucket,
                        "exit_policy": exit_policy, "cost_bps": cost,
                        "close_position": enriched.get("close_position"),
                        "volume5_ratio": enriched.get("volume5_ratio"),
                    })
                    grouped[(enriched["signal_type"], dimension, bucket, exit_policy, cost)].append(trade)

    output_rows = []
    for (signal_type, dimension, bucket, exit_policy, cost), trades in sorted(grouped.items()):
        unique = deduplicate_trades(trades)
        stats = summarize(unique)
        wins = sum(t["net_return_pct"] > 0 for t in unique)
        lo, hi = _wilson(wins, len(unique))
        row = {
            "signal_type": signal_type, "dimension": dimension, "bucket": bucket,
            "exit_policy": exit_policy, "cost_bps": cost, **stats,
            "win_rate_ci95_low": lo, "win_rate_ci95_high": hi,
            "sample_flag": "DESCRIPTIVE_N_GE_20" if stats["filled"] >= 20 else "SMALL_SAMPLE",
        }
        output_rows.append(row)

    out_dir = research_root / "daily-close-diagnostics" / run_id
    out_dir.mkdir(parents=True, exist_ok=False)
    fields = list(output_rows[0]) if output_rows else [
        "signal_type", "dimension", "bucket", "exit_policy", "cost_bps", "signals", "filled",
        "mean_net_pct", "median_net_pct", "win_rate", "profit_factor", "sample_flag",
    ]
    with (out_dir / "entry_exit_diagnostics.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(output_rows)
    summary = {
        "status": "EXPLORATORY_DIAGNOSTIC_NOT_A_STRATEGY",
        "run_id": run_id, "source_event_run_id": source_run_id,
        "sessions": len(all_dates), "folds": len(folds),
        "date_range": [all_dates[0], all_dates[-1]],
        "candidate_signals_in_oof_windows": candidate_count,
        "dimensions": list(dimensions), "exit_policies": list(EXIT_POLICIES),
        "cost_scenarios_bps": list(COST_SCENARIOS),
        "method": "One-dimensional strata; next valid stock-session open; purged non-overlapping OOF windows; fixed horizons; deduplicated by board/code/entry date. No test-set model selection.",
        "limitations": [
            "Strata are descriptive and multiple comparisons are not adjusted.",
            "134 sessions do not represent independent market regimes.",
            "Daily open is an execution proxy; queue priority and intraday fills are unavailable.",
            "Historical ST/delisting status and corporate actions remain incomplete.",
            "No bucket is eligible for promotion from this diagnostic alone.",
        ],
        "rows": output_rows,
    }
    (out_dir / "entry_exit_diagnostics.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    ranked = sorted(
        (r for r in output_rows if r["cost_bps"] == DEFAULT_COST_BPS and r["filled"] >= 10),
        key=lambda r: (r["mean_net_pct"] if isinstance(r["mean_net_pct"], (int, float)) else -999, r["profit_factor"] if isinstance(r["profit_factor"], (int, float)) else -999),
        reverse=True,
    )
    print(json.dumps({
        "status": summary["status"], "run_id": run_id, "output_dir": str(out_dir),
        "candidate_signals_in_oof_windows": candidate_count,
        "best_descriptive_cells_n_ge_10": ranked[:12],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
