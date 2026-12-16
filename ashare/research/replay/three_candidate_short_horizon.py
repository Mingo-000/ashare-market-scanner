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


def _finite(value):
    try:
        number = float(value)
        return number if pd.notna(number) else None
    except (TypeError, ValueError):
        return None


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
        "signal_date": signal_date, "board": str(cur.board), "code": str(cur.code).zfill(6),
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


def _forward_outcomes(history: pd.DataFrame, signal_date: str, trading_dates: list[str]) -> dict:
    """Label outcomes on the shared main-board market calendar, never per-stock row offsets."""
    date_positions = {day: i for i, day in enumerate(trading_dates)}
    signal_pos = date_positions.get(signal_date)
    if signal_pos is None:
        return {"forward_status": "NO_SIGNAL_DATE_IN_MARKET_CALENDAR"}
    wanted = {}
    for offset in (1, 2, 3):
        pos = signal_pos + offset
        if pos >= len(trading_dates):
            wanted[offset] = None
        else:
            wanted[offset] = trading_dates[pos]
    result = {
        "d1_date": wanted[1], "d2_date": wanted[2], "d3_date": wanted[3],
        "forward_status": "READY",
        "d1_status": "NOT_AVAILABLE", "d3_status": "NOT_AVAILABLE",
        "entry_execution_status": "NOT_EVALUATED",
    }
    by_date = history.set_index("date", drop=False)
    bars = {}
    for offset in (1, 2, 3):
        day = wanted[offset]
        if day is None:
            result[f"d{offset}_status"] = "INSUFFICIENT_MARKET_CALENDAR"
        elif day not in by_date.index:
            result[f"d{offset}_status"] = "SUSPENDED_OR_MISSING_BAR"
        else:
            bars[offset] = by_date.loc[day]
            result[f"d{offset}_status"] = "BAR_AVAILABLE"
    if 1 not in bars:
        result["forward_status"] = result["d1_status"]
        return result

    signal_rows = history[history["date"].eq(signal_date)]
    if signal_rows.empty:
        result["forward_status"] = "NO_SIGNAL_BAR"
        return result
    signal_bar = signal_rows.iloc[-1]
    d1 = bars[1]
    entry, d1close, d1high = float(d1.open), float(d1.close), float(d1.high)
    prev_close = float(signal_bar.close)
    result.update({
        "entry_price_d1_open": entry,
        "d1_close_return_from_entry_pct": (d1close / entry - 1) * 100 if entry else None,
        "d1_high_return_from_entry_pct": (d1high / entry - 1) * 100 if entry else None,
        "d1_close_profitable": int(d1close > entry),
        "d1_intraday_profit_opportunity": int(d1high > entry),
    })
    # Prefer a source-provided upper-limit price when available.
    limit_fields = ("limit_up", "upper_limit", "limit_up_price", "upper_limit_price", "涨停价")
    d1_limit = next((_finite(d1.get(col)) for col in limit_fields if _finite(d1.get(col)) is not None), None)
    if d1_limit is None:
        rate1 = _limit_rate(str(d1.get("name", signal_bar.get("name", ""))))
        d1_limit = _round_price(prev_close * (1 + rate1))
        limit_source = "estimated_main_board_rate"
    else:
        limit_source = "source_field"
    open_at_limit = bool(entry >= d1_limit - 0.011)
    result.update({
        "d1_upper_limit_price": d1_limit,
        "d1_open_at_upper_limit_proxy": int(open_at_limit),
        "entry_execution_status": "ENTRY_EXECUTION_UNCERTAIN" if open_at_limit else "OPEN_PRICE_PROXY_ONLY",
        "limit_price_source": limit_source,
    })
    if 3 in bars:
        d3 = bars[3]
        d3close, d3high = float(d3.close), float(d3.high)
        if 2 in bars:
            d3_prev_close = float(bars[2].close)
            d3_limit = next((_finite(d3.get(col)) for col in limit_fields if _finite(d3.get(col)) is not None), None)
            if d3_limit is None:
                d3_limit = _round_price(d3_prev_close * (1 + _limit_rate(str(d3.get("name", signal_bar.get("name", ""))))))
            result.update({
                "d3_close_return_from_entry_pct": (d3close / entry - 1) * 100 if entry else None,
                "d3_high_return_from_entry_pct": (d3high / entry - 1) * 100 if entry else None,
                "d3_close_profitable_from_entry": int(d3close > entry),
                "d3_close_at_upper_limit_proxy": int(d3close >= d3_limit - 0.011),
                "d3_high_touched_upper_limit_proxy": int(d3high >= d3_limit - 0.011),
                "d3_close_price": d3close, "d3_upper_limit_proxy": d3_limit,
            })
        else:
            result["d3_status"] = "D2_BAR_MISSING_LIMIT_REFERENCE"
    result["limit_rule_assumption"] = "Prefer source limit-up field; otherwise main-board 10%, ST/*ST 5%; listing-specific exceptions may remain"
    return result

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
            f.update(_forward_outcomes(history, signal_date, trading_dates))
            rows.append(f)
    frame = pd.DataFrame(rows)
    candidate_frame = frame[frame.candidate_label.eq(1)].copy()
    ready = candidate_frame[candidate_frame.d1_status.eq("BAR_AVAILABLE")]\n    d3_ready = candidate_frame[candidate_frame.d3_status.eq("BAR_AVAILABLE")]
    def rate(column):
        return round(float(ready[column].mean()), 6) if len(ready) and column in ready else None
    experiment = start_experiment("three-candidate-short-horizon-outcomes", metadata={
        "strategy_id": "three_candidate_short_horizon", "strategy_version": "0.2.0",
        "board_universe": list(BOARDS), "source_versions": source_versions,
        "signal_feature_policy": "signal-day OHLCV and prior close only; no moving averages or multi-day return features",
        "outcome_policy": "D+1/D+2/D+3 use shared main-board market trading calendar; missing stock bars are not shifted; open-at-limit flagged execution-uncertain",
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
            "candidate_forward_missing_rows": int(len(candidate_frame) - len(ready)),\n            "candidate_d3_ready_rows": int(len(d3_ready)),\n            "candidate_d1_missing_status_counts": candidate_frame.loc[~candidate_frame.d1_status.eq("BAR_AVAILABLE"), "d1_status"].value_counts().to_dict(),\n            "entry_execution_uncertain_rows": int(candidate_frame.entry_execution_status.eq("ENTRY_EXECUTION_UNCERTAIN").sum()),
            "resolution_issue_count": len(issues),
            "d1_close_profitable_rate": rate("d1_close_profitable"),
            "d1_intraday_profit_opportunity_rate": rate("d1_intraday_profit_opportunity"),
            "d1_open_at_upper_limit_proxy_rate": rate("d1_open_at_upper_limit_proxy"),
            "d3_close_profitable_from_entry_rate": round(float(d3_ready["d3_close_profitable_from_entry"].mean()), 6) if len(d3_ready) and "d3_close_profitable_from_entry" in d3_ready else None,
            "d3_close_at_upper_limit_proxy_rate": round(float(d3_ready["d3_close_at_upper_limit_proxy"].mean()), 6) if len(d3_ready) and "d3_close_at_upper_limit_proxy" in d3_ready else None,
            "d3_high_touched_upper_limit_proxy_rate": round(float(d3_ready["d3_high_touched_upper_limit_proxy"].mean()), 6) if len(d3_ready) and "d3_high_touched_upper_limit_proxy" in d3_ready else None,
            "source_audit": source_audit,
            "resolution_issues": issues,
            "trading_calendar": "Union of observed main_sh and main_sz market dates; per-stock missing bar on a calendar session is not forward-filled or shifted.",\n            "interpretation_warning": "Daily OHLC bars cannot establish intraday execution sequence, queue fill, or an all-day sealed limit-up. D+1 opening at the upper limit is flagged ENTRY_EXECUTION_UNCERTAIN; D+1/D+3 metrics remain theoretical price outcomes, not executable returns.",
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
