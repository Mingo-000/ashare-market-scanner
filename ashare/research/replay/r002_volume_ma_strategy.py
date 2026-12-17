"""R002: low-volume limit-up / divergence-to-consensus strategy research.

Uses candidate JSON as a labelled watchlist, main-board daily bars as read-only
inputs, D+1 open as an entry proxy, and explicit next-session-open exit proxies.
This is exploratory research; daily OHLC cannot establish intraday execution.
"""
from __future__ import annotations

import itertools
import json
import uuid
from pathlib import Path

import pandas as pd

from ashare.research.replay.three_candidate import (
    BOARDS, SOURCE_FILE, _resolve_candidates, load_market_data, load_source_records,
)
from ashare.research.replay.limit_up_event_study import _classify_event, _upper_limit, _near, _safe_return
from ashare.research.experiments.artifacts import write_artifact_manifest
from ashare.research.experiments.registry import start_experiment, finalize_experiment, fail_experiment

# Grid is deliberately coarse: 28 source dates cannot support fine-grained tuning.
NON_ONE_WORD_YDAY_MAX = (0.75, 0.90, 1.05, 1.20)
ONE_WORD_YDAY_MAX = (1.25, 1.50, 2.00, 2.50)
MAX5_VOLUME_MAX = (0.50, 0.65, 0.80, 1.00)
OPEN_GAP_MAX = (2.0, 3.0, 4.0, 5.0, 7.0)
EXIT_RULES = (
    "ma5_close",
    "ma5_two_closes",
    "ma5_intraday_low",
    "trail_5pct",
    "trail_8pct",
    "ma5_or_trail_6pct",
    "ma5_and_trail_4pct",
    "structure_3day_low",
)
ROUND_TRIP_COST_PCT = 0.20
MAX_HOLD_BARS = 15


def _float(value):
    try:
        x = float(value)
        return x if pd.notna(x) else None
    except (TypeError, ValueError):
        return None


def _stock_frame(market, board, code):
    frame = market[(market.board == board) & (market.code == code)].copy()
    return frame.sort_values("date").reset_index(drop=True)


def _bar_at(frame, day):
    rows = frame[frame.date == day]
    return None if rows.empty else rows.iloc[0]


def _volume_features(frame, signal_date, calendar):
    positions = {d: i for i, d in enumerate(calendar)}
    i = positions[signal_date]
    if i < 5:
        return None
    prev_days = calendar[i - 5:i]
    prev = [_bar_at(frame, d) for d in prev_days]
    today = _bar_at(frame, signal_date)
    if today is None or any(x is None for x in prev):
        return None
    vols = [_float(x.get("volume")) for x in prev]
    current = _float(today.get("volume"))
    if current is None or current <= 0 or any(v is None or v <= 0 for v in vols):
        return None
    yday = prev[-1]
    yday_day = prev_days[-1]
    # A prior one-word board is recognized only when the daily OHLC bar is
    # pinned at the estimated/source upper-limit price.
    prev_prev_close = _float(prev[-2].get("close"))
    yday_upper, _ = _upper_limit(yday, prev_prev_close)
    one_word = False
    if yday_upper is not None:
        vals = [_float(yday.get(k)) for k in ("open", "high", "low", "close")]
        one_word = all(v is not None and _near(v, yday_upper) for v in vals)
    return {
        "d_volume": current,
        "d1_volume": vols[-1],
        "d_volume_vs_yday": current / vols[-1],
        "d_volume_vs_prev5_max": current / max(vols),
        "d_volume_vs_prev5_median": current / float(pd.Series(vols).median()),
        "yday_one_word": int(one_word),
        "yday_volume_vs_prev4_max": vols[-1] / max(vols[:-1]) if max(vols[:-1]) > 0 else None,
        "volume_reference_days": prev_days,
    }


def _next_market_date(signal_date, calendar):
    try:
        i = calendar.index(signal_date)
        return calendar[i + 1] if i + 1 < len(calendar) else None
    except ValueError:
        return None


def _entry_for_candidate(frame, signal_date, calendar, d_close):
    d1_date = _next_market_date(signal_date, calendar)
    if not d1_date:
        return None
    bar = _bar_at(frame, d1_date)
    if bar is None:
        return None
    op = _float(bar.get("open"))
    if op is None or op <= 0:
        return None
    upper, limit_source = _upper_limit(bar, d_close)
    locked = upper is not None and _near(op, upper)
    return {
        "entry_date": d1_date, "entry_open": op,
        "open_gap_pct": _safe_return(op, d_close),
        "entry_locked_uncertain": bool(locked),
        "entry_limit_source": limit_source,
    }


def _exit_signal(frame, entry_idx, rule):
    """Return (exit index, exit price, exit type); signals use completed daily bars."""
    closes = [_float(x) for x in frame.close.tolist()]
    highs = [_float(x) for x in frame.high.tolist()]
    lows = [_float(x) for x in frame.low.tolist()]
    opens = [_float(x) for x in frame.open.tolist()]
    peak = closes[entry_idx] if closes[entry_idx] is not None else 0
    below_ma_count = 0
    last_idx = min(len(frame) - 1, entry_idx + MAX_HOLD_BARS - 1)
    for i in range(entry_idx, last_idx + 1):
        close = closes[i]
        if close is None:
            continue
        peak = max(peak, close)
        start = i - 4
        ma5 = sum(closes[start:i + 1]) / 5 if start >= 0 and all(x is not None for x in closes[start:i + 1]) else None
        below_ma = ma5 is not None and close < ma5
        below_ma_count = below_ma_count + 1 if below_ma else 0
        dd = (close / peak - 1) * 100 if peak > 0 else 0
        prior_lows = lows[max(0, i - 3):i]
        prior_floor = min(prior_lows) if len(prior_lows) == 3 and all(x is not None for x in prior_lows) else None

        trigger = False
        if rule == "ma5_close":
            trigger = below_ma
        elif rule == "ma5_two_closes":
            trigger = below_ma_count >= 2
        elif rule == "ma5_intraday_low":
            trigger = ma5 is not None and lows[i] is not None and lows[i] < ma5
        elif rule == "trail_5pct":
            trigger = dd <= -5
        elif rule == "trail_8pct":
            trigger = dd <= -8
        elif rule == "ma5_or_trail_6pct":
            trigger = below_ma or dd <= -6
        elif rule == "ma5_and_trail_4pct":
            trigger = below_ma and dd <= -4
        elif rule == "structure_3day_low":
            trigger = prior_floor is not None and close < prior_floor

        # A signal at today's close is executable no earlier than next session's open.
        if trigger:
            if i + 1 < len(frame) and opens[i + 1] is not None:
                return i + 1, opens[i + 1], "SIGNAL_NEXT_OPEN"
            return i, close, "LAST_BAR_CLOSE"
    # Censor at the research horizon, not at an invented intraday price.
    if last_idx < len(frame) and closes[last_idx] is not None:
        return last_idx, closes[last_idx], "TIME_LIMIT_CLOSE"
    return len(frame) - 1, closes[-1], "DATA_END_CLOSE"


def _simulate(candidate, frame, rule):
    entry_date = candidate.get("entry_date")
    matches = frame.index[frame.date.eq(entry_date)].tolist()
    if not matches:
        return None
    entry_idx = matches[0]
    entry = candidate.get("entry_open")
    if entry is None or entry <= 0:
        return None
    exit_idx, exit_price, exit_type = _exit_signal(frame, entry_idx, rule)
    if exit_price is None or exit_price <= 0:
        return None
    gross = (exit_price / entry - 1) * 100
    ret = gross - ROUND_TRIP_COST_PCT
    path_lows = [_float(x) for x in frame.loc[entry_idx:exit_idx, "low"].tolist()]
    mae = (min(x for x in path_lows if x is not None) / entry - 1) * 100 if any(x is not None for x in path_lows) else None
    return {
        "exit_rule": rule, "exit_date": str(frame.iloc[exit_idx].date),
        "exit_price_proxy": exit_price, "exit_type": exit_type,
        "gross_return_pct": gross, "net_return_pct": ret,
        "holding_bars": exit_idx - entry_idx + 1, "mae_pct": mae,
    }


def _eligible(row, params):
    if row.get("d_volume_vs_yday") is None or row.get("d_volume_vs_prev5_max") is None:
        return False
    yday_cap = params["one_word_yday_max"] if row["yday_one_word"] else params["non_one_word_yday_max"]
    if row["d_volume_vs_yday"] > yday_cap:
        return False
    if row["d_volume_vs_prev5_max"] > params["max5_volume_max"]:
        return False
    if row.get("open_gap_pct") is None or row["open_gap_pct"] > params["open_gap_max"]:
        return False
    if row.get("entry_locked_uncertain"):
        return False
    return True


def _metrics(trades):
    if not trades:
        return {"trade_count": 0, "mean_net_return_pct": None, "median_net_return_pct": None,
                "win_rate": None, "loss_5pct_rate": None, "avg_mae_pct": None,
                "avg_holding_bars": None}
    r = pd.Series([x["net_return_pct"] for x in trades], dtype=float)
    mae = pd.Series([x["mae_pct"] for x in trades if x["mae_pct"] is not None], dtype=float)
    return {
        "trade_count": len(trades),
        "mean_net_return_pct": round(float(r.mean()), 4),
        "median_net_return_pct": round(float(r.median()), 4),
        "win_rate": round(float((r > 0).mean()), 4),
        "loss_5pct_rate": round(float((r <= -5).mean()), 4),
        "loss_8pct_rate": round(float((r <= -8).mean()), 4),
        "avg_mae_pct": round(float(mae.mean()), 4) if len(mae) else None,
        "avg_holding_bars": round(sum(x["holding_bars"] for x in trades) / len(trades), 2),
    }


def _score(metrics):
    if metrics["trade_count"] < 8 or metrics["mean_net_return_pct"] is None:
        return -1e9
    # Prefer return, but penalize deep left-tail outcomes; minimum count prevents
    # parameter sets from winning by selecting only a tiny handful of winners.
    return metrics["mean_net_return_pct"] - 0.35 * (metrics["loss_5pct_rate"] or 0) * 100 - 0.15 * (metrics["loss_8pct_rate"] or 0) * 100


def _candidate_rows(records, market, calendar):
    resolved, issues = _resolve_candidates(records, market, calendar)
    groups = {(b, c): g.sort_values("date").reset_index(drop=True)
              for (b, c), g in market.groupby(["board", "code"], sort=False)}
    rows = []
    for item in resolved:
        d = item["signal_date"]
        for candidate in item["candidates"]:
            if candidate["group"] != "core":
                continue
            key = (candidate["board"], candidate["code"])
            frame = groups.get(key)
            if frame is None:
                continue
            bars = {str(x.date): x for _, x in frame.iterrows()}
            d_event = _classify_event(frame, d, calendar, bars)
            if not d_event or not d_event.get("closed_limit_up_d"):
                issues.append({"source_row": item["source_row"], "code": candidate["code"],
                               "issue": "candidate_not_verified_closed_limit_up_on_signal_day"})
                continue
            vol = _volume_features(frame, d, calendar)
            if not vol:
                issues.append({"source_row": item["source_row"], "code": candidate["code"],
                               "issue": "insufficient_volume_lookback"})
                continue
            entry = _entry_for_candidate(frame, d, calendar, d_event["d_close"])
            if not entry:
                issues.append({"source_row": item["source_row"], "code": candidate["code"],
                               "issue": "no_d1_open_bar"})
                continue
            row = {
                "source_row": item["source_row"], "published_date": item["published_date"],
                "signal_date": d, "board": candidate["board"], "code": candidate["code"],
                "name": candidate.get("resolved_name", candidate["name"]),
                "d_limit_price_source": d_event["limit_price_source_d"],
                "d1_limit_price_source": entry["entry_limit_source"],
                **vol, **entry,
            }
            rows.append(row)
    return rows, issues, groups


def run():
    records = load_source_records()
    market, source_files, source_versions, source_audit = load_market_data()
    date_sets = [set(market.loc[market.board.eq(b), "date"].dropna().unique()) for b in BOARDS]
    calendar = sorted(set.intersection(*date_sets))
    if len(calendar) < 10:
        raise RuntimeError("Insufficient common main-board market calendar")
    market = market[market.date.isin(calendar)].copy()
    rows, issues, groups = _candidate_rows(records, market, calendar)
    if not rows:
        raise RuntimeError("No candidate rows passed D-day closed-limit-up, volume lookback and D+1 entry data checks")
    frame = pd.DataFrame(rows).sort_values(["signal_date", "code"]).reset_index(drop=True)
    # Calculate all exit outcomes once; parameter search only filters entries and
    # chooses among independently evaluated exit policies.
    exit_results = {}
    for idx, row in frame.iterrows():
        hist = groups[(row.board, row.code)]
        outcomes = {}
        for rule in EXIT_RULES:
            outcomes[rule] = _simulate(row.to_dict(), hist, rule)
        exit_results[idx] = outcomes

    dates = sorted(frame.signal_date.unique().tolist())
    split = max(1, min(len(dates) - 1, int(len(dates) * 0.70)))
    train_dates, test_dates = set(dates[:split]), set(dates[split:])
    grid = []
    for yday_cap, one_word_cap, max5_cap, open_cap, exit_rule in itertools.product(
        NON_ONE_WORD_YDAY_MAX, ONE_WORD_YDAY_MAX, MAX5_VOLUME_MAX, OPEN_GAP_MAX, EXIT_RULES
    ):
        params = {
            "non_one_word_yday_max": yday_cap, "one_word_yday_max": one_word_cap,
            "max5_volume_max": max5_cap, "open_gap_max": open_cap, "exit_rule": exit_rule,
        }
        train_trades, test_trades = [], []
        for idx, row in frame.iterrows():
            if not _eligible(row.to_dict(), params):
                continue
            trade = exit_results[idx][exit_rule]
            if not trade:
                continue
            if row.signal_date in train_dates:
                train_trades.append(trade)
            elif row.signal_date in test_dates:
                test_trades.append(trade)
        train_metrics, test_metrics = _metrics(train_trades), _metrics(test_trades)
        grid.append({**params, "train": train_metrics, "test": test_metrics, "train_score": _score(train_metrics)})
    grid.sort(key=lambda x: (x["train_score"], x["train"]["trade_count"]), reverse=True)
    best = grid[0]
    best_params = {k: best[k] for k in ("non_one_word_yday_max", "one_word_yday_max",
                                        "max5_volume_max", "open_gap_max", "exit_rule")}
    selected_rows = []
    for idx, row in frame.iterrows():
        if _eligible(row.to_dict(), best_params):
            selected_rows.append({**row.to_dict(), **(exit_results[idx][best_params["exit_rule"]] or {})})
    output = {
        "status": "SUCCEEDED",
        "strategy": "R002_low_volume_limit_up_divergence_to_consensus",
        "source_record_count": len(records), "candidate_rows": len(frame),
        "signal_date_count": len(dates), "train_dates": sorted(train_dates), "test_dates": sorted(test_dates),
        "selected_parameters": best_params, "selected_train_metrics": best["train"],
        "selected_test_metrics": best["test"],
        "top_20_parameter_sets": grid[:20],
        "all_candidate_exit_comparison": {
            rule: _metrics([exit_results[i][rule] for i in exit_results if exit_results[i][rule]])
            for rule in EXIT_RULES
        },
        "data_quality": {
            "common_market_days": len(calendar), "first_common_day": calendar[0], "last_common_day": calendar[-1],
            "source_audit": source_audit, "resolution_issue_count": len(issues),
            "limit_prices_are_estimated_when_source_fields_absent": True,
            "daily_bars_cannot_reconstruct_intraday_exit_order": True,
        },
        "warning": [
            "The labelled watchlist contains only 28 publication records; parameter search is exploratory and vulnerable to selection bias.",
            "The test window is a single chronological holdout, not a robust multi-regime validation.",
            "D+1 open is a theoretical entry proxy; locked-open cases are excluded as execution-uncertain.",
            "D+1/D+N exit prices are next-session-open proxies after a completed daily signal; costs are a flat 0.20 percentage-point round trip.",
            "Limit prices are estimated at 5%/10% when no authoritative source field exists; special listing sessions may be misclassified.",
            "Only core candidates are used; explicit backup candidates are excluded from primary optimization.",
            "Sector/concept ladder features are intentionally not included.",
        ],
    }

    from ashare.research.runtime import prepare_dataset
    prepared = prepare_dataset(
        dataset_id="r002-volume-ma-" + uuid.uuid4().hex,
        board_records={b: market[market.board.eq(b)].to_dict("records") for b in BOARDS},
        source_versions={**source_versions, "candidate_source_json": "repository-branch-source"},
        start_date=calendar[0], end_date=calendar[-1],
        data_families=("daily_bars", "candidate_records"),
        point_in_time_policy="D-day features only; D+1 open is entry proxy; exit signals use completed bars and next-session open",
    )
    experiment = start_experiment("r002-volume-limit-up-ma-exit", metadata={
        "dataset_manifest_sha256": prepared["manifest_sha256"],
        "strategy_id": "r002_low_volume_limit_up_divergence_to_consensus",
        "strategy_version": "0.1.0", "parameter_version": "coarse-grid-v1",
        "execution_model_version": "next-session-open-after-daily-signal-v1",
        "date_range": [calendar[0], calendar[-1]], "source_record_count": len(records),
        "candidate_rows": len(frame), "train_dates": sorted(train_dates), "test_dates": sorted(test_dates),
        "source_audit": source_audit,
    })
    try:
        out: Path = experiment["output_dir"]
        frame.to_csv(out / "r002_candidate_features.csv", index=False, encoding="utf-8-sig")
        pd.DataFrame(selected_rows).to_csv(out / "r002_selected_trades.csv", index=False, encoding="utf-8-sig")
        (out / "r002_parameter_grid.json").write_text(json.dumps(grid, ensure_ascii=False, indent=2), encoding="utf-8")
        (out / "r002_summary.json").write_text(json.dumps(output, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        (out / "r002_resolution_issues.json").write_text(json.dumps(issues, ensure_ascii=False, indent=2), encoding="utf-8")
        (out / "dataset_manifest.json").write_text(json.dumps({
            **prepared["manifest"].payload(), "sha256": prepared["manifest_sha256"],
            "readiness": prepared["readiness"], "diagnostics": prepared["diagnostics"],
        }, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        write_artifact_manifest(experiment["experiment_id"], out, [
            "r002_candidate_features.csv", "r002_selected_trades.csv", "r002_parameter_grid.json",
            "r002_summary.json", "r002_resolution_issues.json", "dataset_manifest.json",
        ])
        finalize_experiment(experiment, status="SUCCEEDED", metrics={
            "candidate_rows": len(frame), "signal_dates": len(dates),
            "selected_train": best["train"], "selected_test": best["test"],
        }, warnings=output["warning"])
        return {"experiment_id": experiment["experiment_id"], "output_dir": str(out), **output}
    except BaseException as exc:
        fail_experiment(experiment, exc)
        raise


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False, indent=2, default=str), flush=True)
