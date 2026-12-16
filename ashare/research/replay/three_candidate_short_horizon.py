"""Short-horizon outcome study for the three-candidate strategy.

Selection features use only the signal-day bar and its prior close. Forward bars
are used exclusively as outcome labels: D+1 open-to-close and D+3 exit/limit-up state.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from ashare.research.replay.three_candidate import (
    BOARDS, _resolve_candidates, load_market_data, load_source_records,
)
from ashare.research.experiments.artifacts import write_artifact_manifest
from ashare.research.experiments.registry import start_experiment, finalize_experiment, fail_experiment


def _limit_rate(name: str) -> float:
    return 0.05 if str(name).upper().startswith(("ST", "*ST")) else 0.10


def _round_price(value: float) -> float:
    return round(value + 1e-9, 2)


def _bar_features(history: pd.DataFrame, signal_date: str) -> dict | None:
    rows = history[history.date.le(signal_date)].sort_values("date")
    if rows.empty or str(rows.iloc[-1].date) != signal_date:
        return None
    cur = rows.iloc[-1]
    prev_close = float(rows.iloc[-2].close) if len(rows) > 1 else None
    op, hi, lo, cl, vol = [float(cur[x]) for x in ("open", "high", "low", "close", "volume")]
    if min(op, hi, lo, cl) <= 0 or vol < 0:
        return None
    spread = hi - lo
    turnover = cur.get("turnover_rate", cur.get("turnover"))
    try:
        turnover = float(turnover)
    except (TypeError, ValueError):
        turnover = None
    return {
        "signal_date": signal_date, "board": str(cur.board), "code": str(cur.code),
        "name": str(cur.get("name", "")), "signal_open": op, "signal_high": hi,
        "signal_low": lo, "signal_close": cl, "signal_volume": vol,
        "prev_close": prev_close,
        "signal_gap_pct": (op / prev_close - 1) * 100 if prev_close else None,
        "signal_intraday_pct": (cl / op - 1) * 100,
        "signal_day_pct": (cl / prev_close - 1) * 100 if prev_close else None,
        "signal_amplitude_pct": (hi - lo) / prev_close * 100 if prev_close else None,
        "signal_close_position": (cl - lo) / spread if spread > 0 else 0.5,
        "signal_upper_shadow_pct": (hi - max(op, cl)) / cl * 100,
        "signal_turnover_rate": turnover,
    }


def _forward_outcomes(history: pd.DataFrame, signal_date: str) -> dict:
    rows = history.sort_values("date").reset_index(drop=True)
    positions = rows.index[rows.date.eq(signal_date)].tolist()
    if not positions:
        return {"forward_status": "NO_SIGNAL_BAR"}
    i = positions[-1]
    if i + 3 >= len(rows):
        return {"forward_status": "INSUFFICIENT_FORWARD_BARS"}
    d1, d2, d3 = rows.iloc[i + 1], rows.iloc[i + 2], rows.iloc[i + 3]
    entry = float(d1.open)
    d1close, d1high = float(d1.close), float(d1.high)
    d3close, d3high = float(d3.close), float(d3.high)
    prev1 = float(rows.iloc[i].close)
    rate1 = _limit_rate(str(d1.get("name", "")))
    rate3 = _limit_rate(str(d3.get("name", "")))
    d1_limit = _round_price(prev1 * (1 + rate1))
    d3_limit = _round_price(float(d2.close) * (1 + rate3))
    return {
        "forward_status": "READY",
        "d1_date": str(d1.date), "d2_date": str(d2.date), "d3_date": str(d3.date),
        "entry_price_d1_open": entry,
        "d1_close_return_from_entry_pct": (d1close / entry - 1) * 100,
        "d1_high_return_from_entry_pct": (d1high / entry - 1) * 100,
        "d1_close_profitable": int(d1close > entry),
        "d1_intraday_profit_opportunity": int(d1high > entry),
        "d1_open_at_upper_limit_proxy": int(entry >= d1_limit - 0.011),
        "d3_close_return_from_entry_pct": (d3close / entry - 1) * 100,
        "d3_high_return_from_entry_pct": (d3high / entry - 1) * 100,
        "d3_close_profitable_from_entry": int(d3close > entry),
        "d3_close_at_upper_limit_proxy": int(d3close >= d3_limit - 0.011),
        "d3_high_touched_upper_limit_proxy": int(d3high >= d3_limit - 0.011),
        "d3_close_price": d3close, "d3_upper_limit_proxy": d3_limit,
        "limit_rule_assumption": "main-board 10%; ST/*ST 5%; listing-specific exceptions not modelled",
    }


def run() -> dict:
    records = load_source_records()
    market, source_files, source_versions, source_audit = load_market_data()
    trading_dates = sorted(market.date.dropna().unique().tolist())
    resolved, issues = _resolve_candidates(records, market, trading_dates)
    targets = {
        (item["signal_date"], c["board"], c["code"])
        for item in resolved for c in item["candidates"] if c["group"] == "core"
    }
    groups = {(b, c): g for (b, c), g in market.groupby(["board", "code"], sort=False)}
    rows = []
    for signal_date in sorted({x["signal_date"] for x in resolved}):
        for (board, code), history in groups.items():
            f = _bar_features(history, signal_date)
            if f is None:
                continue
            f["candidate_label"] = int((signal_date, board, code) in targets)
            f.update(_forward_outcomes(history, signal_date))
            rows.append(f)
    frame = pd.DataFrame(rows)
    candidate_frame = frame[frame.candidate_label.eq(1)].copy()
    ready = candidate_frame[candidate_frame.forward_status.eq("READY")]
    def rate(column):
        return round(float(ready[column].mean()), 6) if len(ready) else None
    experiment = start_experiment("three-candidate-short-horizon-outcomes", metadata={
        "strategy_id": "three_candidate_short_horizon", "strategy_version": "0.2.0",
        "board_universe": list(BOARDS), "source_versions": source_versions,
        "signal_feature_policy": "signal-day OHLCV and prior close only; no moving averages or multi-day return features",
        "outcome_policy": "D+1 open entry; D+1 close result; D+3 close/upper-limit state",
    })
    try:
        out: Path = experiment["output_dir"]
        frame.to_csv(out / "short_horizon_market_panel.csv", index=False, encoding="utf-8-sig")
        candidate_frame.to_csv(out / "short_horizon_candidate_outcomes.csv", index=False, encoding="utf-8-sig")
        summary = {
            "status": "SUCCEEDED", "board_universe": list(BOARDS),
            "source_record_count": len(records), "resolved_record_count": len(resolved),
            "signal_date_count": len({x["signal_date"] for x in resolved}),
            "candidate_panel_rows": int(len(candidate_frame)),
            "candidate_forward_ready_rows": int(len(ready)),
            "candidate_forward_missing_rows": int(len(candidate_frame) - len(ready)),
            "resolution_issue_count": len(issues),
            "d1_close_profitable_rate": rate("d1_close_profitable"),
            "d1_intraday_profit_opportunity_rate": rate("d1_intraday_profit_opportunity"),
            "d1_open_at_upper_limit_proxy_rate": rate("d1_open_at_upper_limit_proxy"),
            "d3_close_profitable_from_entry_rate": rate("d3_close_profitable_from_entry"),
            "d3_close_at_upper_limit_proxy_rate": rate("d3_close_at_upper_limit_proxy"),
            "d3_high_touched_upper_limit_proxy_rate": rate("d3_high_touched_upper_limit_proxy"),
            "source_audit": source_audit,
            "resolution_issues": issues,
            "interpretation_warning": "Daily OHLC bars cannot establish intraday execution sequence or queue fill. Upper-limit states are price proxies, not proof of a sealed order book. This is not yet a complete executable backtest.",
        }
        (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        write_artifact_manifest(experiment["experiment_id"], out, [
            "short_horizon_market_panel.csv", "short_horizon_candidate_outcomes.csv", "summary.json"
        ])
        finalize_experiment(experiment, status="SUCCEEDED", metrics={
            "candidate_forward_ready_rows": len(ready),
            "d1_close_profitable_rate": rate("d1_close_profitable"),
            "d3_close_at_upper_limit_proxy_rate": rate("d3_close_at_upper_limit_proxy"),
        })
        print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)
        return summary
    except BaseException as exc:
        fail_experiment(experiment, exc)
        raise


if __name__ == "__main__":
    run()
