"""Daily full-universe top-3 baseline backtest for the short-horizon study.

This is a fixed, transparent baseline, not a fitted model. Features and ranking
are computed from information available by each signal-day close. Forward bars
are used only for outcome measurement. Main-board universe only.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from ashare.research.replay.three_candidate import (
    BOARDS, load_market_data,
)
from ashare.research.replay.three_candidate_short_horizon import (
    _bar_features, _forward_outcomes,
)
from ashare.research.experiments.artifacts import write_artifact_manifest
from ashare.research.experiments.registry import (
    start_experiment, finalize_experiment, fail_experiment,
)


MODEL_VERSION = "baseline-fixed-v1"
MODEL_WEIGHTS = {
    "signal_gap_pct": 0.20,
    "signal_day_pct": 0.25,
    "signal_intraday_pct": 0.15,
    "signal_close_position": 0.25,
    "signal_volume": 0.15,
}


def _rank_score(day: pd.DataFrame) -> pd.DataFrame:
    scored = day.copy()
    score = pd.Series(0.0, index=scored.index)
    for feature, weight in MODEL_WEIGHTS.items():
        ranks = scored[feature].rank(pct=True, method="average")
        score = score + weight * ranks.fillna(0.5)
    scored["model_score"] = score
    return scored.sort_values(["model_score", "code"], ascending=[False, True])


def _numeric(frame: pd.DataFrame, column: str) -> pd.Series:
    if column not in frame.columns:
        return pd.Series(dtype="float64")
    return pd.to_numeric(frame[column], errors="coerce")


def _finite_mean(frame: pd.DataFrame, column: str):
    values = _numeric(frame, column).dropna()
    return round(float(values.mean()), 6) if len(values) else None


def _rate(frame: pd.DataFrame, column: str):
    values = _numeric(frame, column).dropna()
    return round(float(values.mean()), 6) if len(values) else None


def _metric_pack(frame: pd.DataFrame) -> dict:
    d1 = frame[frame["d1_status"].eq("BAR_AVAILABLE")]
    d3 = frame[frame["d3_status"].eq("BAR_AVAILABLE")]
    executable_proxy = d1[~d1["entry_execution_status"].eq("ENTRY_EXECUTION_UNCERTAIN")]
    def mean(source, col):
        return _finite_mean(source, col)
    def rate(source, col):
        return _rate(source, col)
    return {
        "selected_rows": int(len(frame)),
        "d1_available": int(len(d1)),
        "d3_available": int(len(d3)),
        "d1_close_mean_return_pct": mean(d1, "d1_close_return_from_entry_pct"),
        "d1_close_median_return_pct": round(float(_numeric(d1, "d1_close_return_from_entry_pct").median()), 6) if _numeric(d1, "d1_close_return_from_entry_pct").notna().any() else None,
        "d1_close_win_rate": rate(d1, "d1_close_profitable"),
        "d1_intraday_high_mean_return_pct": mean(d1, "d1_high_return_from_entry_pct"),
        "d1_intraday_profit_opportunity_rate": rate(d1, "d1_intraday_profit_opportunity"),
        "d1_adverse_excursion_mean_pct": mean(d1, "d1_adverse_excursion_pct"),
        "d1_loss_5pct_rate": round(float((_numeric(d1, "d1_close_return_from_entry_pct").dropna() <= -5).mean()), 6) if _numeric(d1, "d1_close_return_from_entry_pct").notna().any() else None,
        "d1_loss_8pct_rate": round(float((_numeric(d1, "d1_close_return_from_entry_pct").dropna() <= -8).mean()), 6) if _numeric(d1, "d1_close_return_from_entry_pct").notna().any() else None,
        "d1_entry_limit_uncertain_count": int(frame["entry_execution_status"].eq("ENTRY_EXECUTION_UNCERTAIN").sum()),
        "d1_executable_proxy_count": int(len(executable_proxy)),
        "d1_executable_proxy_mean_return_pct": mean(executable_proxy, "d1_close_return_from_entry_pct"),
        "d3_close_mean_return_pct": mean(d3, "d3_close_return_from_entry_pct"),
        "d3_close_median_return_pct": round(float(_numeric(d3, "d3_close_return_from_entry_pct").median()), 6) if _numeric(d3, "d3_close_return_from_entry_pct").notna().any() else None,
        "d3_close_win_rate": rate(d3, "d3_close_profitable_from_entry"),
        "d3_max_adverse_excursion_mean_pct": mean(d3, "d3_adverse_excursion_pct"),
        "d3_loss_5pct_rate": round(float((_numeric(d3, "d3_close_return_from_entry_pct").dropna() <= -5).mean()), 6) if _numeric(d3, "d3_close_return_from_entry_pct").notna().any() else None,
        "d3_loss_8pct_rate": round(float((_numeric(d3, "d3_close_return_from_entry_pct").dropna() <= -8).mean()), 6) if _numeric(d3, "d3_close_return_from_entry_pct").notna().any() else None,
        "d3_close_at_upper_limit_rate": rate(d3, "d3_close_at_upper_limit_proxy"),
        "d3_high_touched_upper_limit_rate": rate(d3, "d3_high_touched_upper_limit_proxy"),
    }


def _add_drawdowns(history: pd.DataFrame, signal_date: str, calendar: list[str], outcome: dict) -> dict:
    pos = {d: i for i, d in enumerate(calendar)}
    i = pos.get(signal_date)
    entry = outcome.get("entry_price_d1_open")
    if i is None or entry is None or entry <= 0:
        return outcome
    for offset in (1, 2, 3):
        if i + offset >= len(calendar):
            continue
        day = calendar[i + offset]
        bar = history[history["date"].eq(day)]
        if bar.empty:
            continue
        low = float(bar.iloc[-1]["low"])
        if offset == 1:
            outcome["d1_adverse_excursion_pct"] = (low / entry - 1) * 100
        if offset <= 3:
            lows = []
            for j in range(1, offset + 1):
                b = history[history["date"].eq(calendar[i + j])]
                if not b.empty:
                    lows.append(float(b.iloc[-1]["low"]))
            if offset == 3 and lows:
                outcome["d3_adverse_excursion_pct"] = (min(lows) / entry - 1) * 100
    return outcome


def run() -> dict:
    market, source_files, source_versions, source_audit = load_market_data()
    calendar = sorted(market["date"].dropna().unique().tolist())
    groups = {(b, c): g.sort_values("date") for (b, c), g in market.groupby(["board", "code"], sort=False)}
    panel_rows = []
    selected_rows = []
    daily_rows = []
    benchmark_rows = []

    for signal_date in calendar:
        features = []
        for (board, code), history in groups.items():
            f = _bar_features(history, signal_date)
            if f is not None:
                features.append(f)
        if not features:
            daily_rows.append({"signal_date": signal_date, "selected_count": 0, "selection_status": "NO_ELIGIBLE_STOCKS"})
            continue
        day = _rank_score(pd.DataFrame(features))
        # A daily equal-weight market benchmark uses all stocks with D+1 data.
        all_outcomes = []
        for row in day.to_dict("records"):
            history = groups[(row["board"], row["code"])]
            outcome = _forward_outcomes(history, signal_date, calendar)
            outcome = _add_drawdowns(history, signal_date, calendar, outcome)
            row.update(outcome)
            all_outcomes.append(row)
        full = pd.DataFrame(all_outcomes)
        full["signal_month"] = signal_date[:7]
        # Market regime is determined only from signal-day cross-section.
        breadth = float((day["signal_day_pct"].fillna(0) > 0).mean())
        market_day_return = float(day["signal_day_pct"].dropna().mean()) if day["signal_day_pct"].notna().any() else 0.0
        regime = "strong" if market_day_return >= 0.5 and breadth >= 0.55 else ("weak" if market_day_return <= -0.5 and breadth <= 0.45 else "neutral")
        full["market_regime"] = regime
        panel_rows.extend(full.to_dict("records"))
        picked = full.sort_values(["model_score", "code"], ascending=[False, True]).head(3).copy()
        count = len(picked)
        status = "EXACTLY_3_SELECTED" if count == 3 else "FEWER_THAN_3_ELIGIBLE"
        picked["selection_status"] = status
        selected_rows.extend(picked.to_dict("records"))
        daily_rows.append({
            "signal_date": signal_date, "selected_count": count,
            "selection_status": status, "market_regime": regime,
            "market_equal_weight_signal_day_return_pct": round(market_day_return, 6),
            "market_positive_breadth": round(breadth, 6),
            "selected_codes": "|".join(picked["code"].astype(str).tolist()),
        })
        market_d1 = full[full["d1_status"].eq("BAR_AVAILABLE")]
        benchmark_rows.append({
            "signal_date": signal_date,
            "benchmark_d1_mean_return_pct": _finite_mean(market_d1, "d1_close_return_from_entry_pct"),
            "benchmark_d1_win_rate": _finite_mean(market_d1, "d1_close_profitable"),
            "benchmark_d3_mean_return_pct": _finite_mean(full[full["d3_status"].eq("BAR_AVAILABLE")], "d3_close_return_from_entry_pct"),
        })

    panel = pd.DataFrame(panel_rows)
    selected = pd.DataFrame(selected_rows)
    daily = pd.DataFrame(daily_rows)
    benchmark = pd.DataFrame(benchmark_rows)
    if selected.empty:
        raise RuntimeError("No full-market selections were generated")

    experiment = start_experiment("three-candidate-full-market-baseline", metadata={
        "strategy_id": "three_candidate_full_market_baseline",
        "strategy_version": MODEL_VERSION,
        "model_weights": MODEL_WEIGHTS,
        "board_universe": list(BOARDS),
        "date_range": [calendar[0], calendar[-1]],
        "source_versions": source_versions,
        "feature_policy": "signal-day OHLCV and prior close only; no future data, moving averages, or multi-day return features",
        "selection_policy": "fixed cross-sectional percentile ranks; top three per market session; deterministic code tie-break",
        "execution_policy": "D+1 open theoretical entry; upper-limit opening flagged uncertain; missing daily bar is not shifted",
    })
    try:
        out: Path = experiment["output_dir"]
        daily.to_csv(out / "daily_selection_audit.csv", index=False, encoding="utf-8-sig")
        selected.to_csv(out / "daily_top3_outcomes.csv", index=False, encoding="utf-8-sig")
        panel.to_csv(out / "full_market_outcome_panel.csv", index=False, encoding="utf-8-sig")
        benchmark.to_csv(out / "market_benchmark_daily.csv", index=False, encoding="utf-8-sig")

        exact_days = int(daily["selection_status"].eq("EXACTLY_3_SELECTED").sum())
        overall = _metric_pack(selected)
        monthly = {}
        for month, group in selected.groupby("signal_month"):
            monthly[month] = _metric_pack(group)
        regimes = {}
        for regime, group in selected.groupby("market_regime"):
            regimes[regime] = _metric_pack(group)
        benchmark_summary = {
            "d1_mean_return_pct": _finite_mean(benchmark, "benchmark_d1_mean_return_pct"),
            "d1_win_rate": _finite_mean(benchmark, "benchmark_d1_win_rate"),
            "d3_mean_return_pct": _finite_mean(benchmark, "benchmark_d3_mean_return_pct"),
        }
        summary = {
            "status": "SUCCEEDED",
            "model_version": MODEL_VERSION,
            "date_range": [calendar[0], calendar[-1]],
            "market_trading_day_count": len(calendar),
            "daily_selection_day_count": int(len(daily)),
            "exactly_three_selection_day_count": exact_days,
            "three_selection_day_coverage_rate": round(exact_days / len(daily), 6) if len(daily) else None,
            "selected_stock_rows": int(len(selected)),
            "overall_top3": overall,
            "monthly_stability": monthly,
            "market_regime_stability": regimes,
            "equal_weight_main_board_benchmark": benchmark_summary,
            "relative_to_benchmark": {
                "d1_mean_return_excess_pct": round(overall["d1_close_mean_return_pct"] - benchmark_summary["d1_mean_return_pct"], 6) if overall["d1_close_mean_return_pct"] is not None and benchmark_summary["d1_mean_return_pct"] is not None else None,
                "d3_mean_return_excess_pct": round(overall["d3_close_mean_return_pct"] - benchmark_summary["d3_mean_return_pct"], 6) if overall["d3_close_mean_return_pct"] is not None and benchmark_summary["d3_mean_return_pct"] is not None else None,
            },
            "missing_and_execution_status": {
                "d1_status_counts": selected["d1_status"].value_counts().to_dict(),
                "d3_status_counts": selected["d3_status"].value_counts().to_dict(),
                "entry_execution_status_counts": selected["entry_execution_status"].value_counts().to_dict(),
            },
            "previous_model_comparison": {
                "status": "NO_PRIOR_FULL_MARKET_BASELINE",
                "note": "This run establishes immutable baseline v1. Subsequent iterations must compare against this model version on identical dates, universe, source snapshot, and execution assumptions.",
            },
            "source_audit": source_audit,
            "interpretation_warning": "Daily OHLC is a theoretical price proxy, not proof of fills or intraday path. Upper-limit opening is execution-uncertain. Limit-up proxies inherit source-field availability and listing/ST rule limitations. Market regime uses signal-day cross-section only.",
        }
        (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        write_artifact_manifest(experiment["experiment_id"], out, [
            "daily_selection_audit.csv", "daily_top3_outcomes.csv",
            "full_market_outcome_panel.csv", "market_benchmark_daily.csv", "summary.json",
        ])
        finalize_experiment(experiment, status="SUCCEEDED", metrics={
            "market_trading_day_count": len(calendar),
            "three_selection_day_coverage_rate": summary["three_selection_day_coverage_rate"],
            "d1_mean_return_pct": overall["d1_close_mean_return_pct"],
            "d3_mean_return_pct": overall["d3_close_mean_return_pct"],
        })
        print(json.dumps(summary, ensure_ascii=False, indent=2, default=str), flush=True)
        return summary
    except BaseException as exc:
        fail_experiment(experiment, exc)
        raise


if __name__ == "__main__":
    run()
