"""Three-year full-market R002 research for low-volume limit-up patterns.

Only point-in-time main-board daily snapshots are read. D-day selection features
use D and prior sessions; D+1 open is an entry filter, never a D-day feature.
Historical is_limit_up flags are trusted only when explicitly true/false; unknown
sessions are excluded rather than reconstructed from a fixed 5%/10% assumption.
"""
from __future__ import annotations

import itertools
import json
import uuid
from pathlib import Path

import pandas as pd

from ashare.research.replay.three_candidate import BOARDS, load_market_data
from ashare.research.experiments.artifacts import write_artifact_manifest
from ashare.research.experiments.registry import start_experiment, finalize_experiment, fail_experiment

TRAIN_END = "2025-12-31"
VALIDATION_END = "2026-06-30"
TEST_START = "2026-07-01"
NON_ONE_WORD_CAPS = (1.0, 1.5, 2.0)
ONE_WORD_CAPS = (1.5, 2.0, 2.5)
PREV5_MAX_CAPS = (0.65, 0.85, 1.10)
PREV5_BOARD_MIN = (0, 1, 2)
OPEN_GAP_MINS = (-2.0, 0.0, 1.0)
OPEN_GAP_MAXS = (2.0, 4.0, 6.0, 8.0)
EXIT_RULES = ("d1_close", "d2_open", "d2_close", "ma5_intraday_low", "trail_5pct", "ma5_or_trail_6pct")
ROUND_TRIP_COST_PCT = 0.20
MAX_HOLD_BARS = 10


def _num(value):
    try:
        number = float(value)
        return number if pd.notna(number) else None
    except (TypeError, ValueError):
        return None


def _true(value):
    return str(value).strip().lower() in {"true", "1", "1.0", "yes"}


def _flag(value):
    text = str(value).strip().lower()
    if text in {"true", "1", "1.0", "yes"}:
        return True
    if text in {"false", "0", "0.0", "no"}:
        return False
    return None


def _bar_value(bar, field):
    """Read a field from either a mapping or pandas namedtuple row."""
    if bar is None:
        return None
    if hasattr(bar, "get"):
        return bar.get(field)
    return getattr(bar, field, None)


def _one_word(bar):
    if bar is None or not _true(_bar_value(bar, "is_limit_up")):
        return False
    values = [_num(_bar_value(bar, k)) for k in ("open", "high", "low", "close")]
    return all(x is not None for x in values) and max(values) - min(values) <= 0.011


def _ret(price, entry):
    if price is None or entry is None or entry <= 0:
        return None
    return (price / entry - 1.0) * 100.0


def _metrics(values, maes=None):
    clean = [float(x) for x in values if x is not None and pd.notna(x)]
    if not clean:
        return {"trade_count": 0, "mean_net_return_pct": None, "median_net_return_pct": None,
                "win_rate": None, "loss_5pct_rate": None, "loss_8pct_rate": None,
                "avg_mae_pct": None}
    s = pd.Series(clean, dtype=float)
    mae_values = [float(x) for x in (maes or []) if x is not None and pd.notna(x)]
    return {
        "trade_count": int(len(s)),
        "mean_net_return_pct": round(float(s.mean()), 4),
        "median_net_return_pct": round(float(s.median()), 4),
        "win_rate": round(float((s > 0).mean()), 4),
        "loss_5pct_rate": round(float((s <= -5).mean()), 4),
        "loss_8pct_rate": round(float((s <= -8).mean()), 4),
        "avg_mae_pct": round(float(pd.Series(mae_values).mean()), 4) if mae_values else None,
    }


def _score(m):
    if m["trade_count"] < 100 or m["mean_net_return_pct"] is None:
        return -1e9
    # Mean return and win rate are rewarded; deep-loss frequency is penalized.
    return (m["mean_net_return_pct"] + 0.05 * m["win_rate"] * 100
            - 0.20 * m["loss_5pct_rate"] * 100
            - 0.10 * m["loss_8pct_rate"] * 100)


def _history_exit(frame, entry_day, entry_price, rule, calendar):
    """Daily-bar exit proxy on the market calendar; never shift over a missing stock bar."""
    positions = {day: i for i, day in enumerate(calendar)}
    start = positions.get(entry_day)
    if start is None or entry_price is None or entry_price <= 0:
        return None
    bars = {str(row.date): row for row in frame.itertuples(index=False)}
    entry_bar = bars.get(entry_day)
    if entry_bar is None:
        return None

    def value(bar, field):
        return _num(getattr(bar, field, None)) if bar is not None else None

    entry_close = value(entry_bar, "close")
    entry_low = value(entry_bar, "low")
    if rule == "d1_close":
        idx, price, mae_end_idx = start, entry_close, start
    elif rule in {"d2_open", "d2_close"}:
        if start + 1 >= len(calendar):
            return None
        exit_bar = bars.get(calendar[start + 1])
        if exit_bar is None:
            return None
        idx = start + 1
        price = value(exit_bar, "open" if rule == "d2_open" else "close")
        mae_end_idx = start if rule == "d2_open" else idx
    else:
        last = min(len(calendar) - 1, start + MAX_HOLD_BARS - 1)
        peak = entry_close if entry_close is not None else entry_price
        idx, price, mae_end_idx = last, None, last
        for i in range(start, last + 1):
            bar = bars.get(calendar[i])
            if bar is None:
                # Suspension/missing bar: do not silently use a later stock row as D+N.
                return None
            close = value(bar, "close")
            low = value(bar, "low")
            if close is None or low is None:
                return None
            peak = max(peak, close)
            prior_bars = [bars.get(day) for day in calendar[max(0, i - 5):i]]
            ma5_prior = None
            if len(prior_bars) == 5 and all(x is not None for x in prior_bars):
                prior_closes = [value(x, "close") for x in prior_bars]
                if all(x is not None for x in prior_closes):
                    ma5_prior = sum(prior_closes) / 5
            current_bars = [bars.get(day) for day in calendar[max(0, i - 4):i + 1]]
            ma5_close = None
            if len(current_bars) == 5 and all(x is not None for x in current_bars):
                current_closes = [value(x, "close") for x in current_bars]
                if all(x is not None for x in current_closes):
                    ma5_close = sum(current_closes) / 5
            drawdown = (close / peak - 1) * 100 if peak > 0 else 0
            trigger = False
            if rule == "ma5_intraday_low":
                trigger = ma5_prior is not None and low < ma5_prior
            elif rule == "trail_5pct":
                trigger = drawdown <= -5
            elif rule == "ma5_or_trail_6pct":
                trigger = (ma5_close is not None and close < ma5_close) or drawdown <= -6
            if trigger:
                if i + 1 < len(calendar):
                    next_bar = bars.get(calendar[i + 1])
                    if next_bar is None:
                        return None
                    idx, price, mae_end_idx = i + 1, value(next_bar, "open"), i
                else:
                    idx, price, mae_end_idx = i, close, i
                break
        if price is None:
            final_bar = bars.get(calendar[last])
            if final_bar is None:
                return None
            price = value(final_bar, "close")
            idx, mae_end_idx = last, last

    if idx >= len(calendar) or price is None or price <= 0:
        return None
    gross = _ret(price, entry_price)
    if gross is None:
        return None
    path_lows = []
    for day in calendar[start:mae_end_idx + 1]:
        bar = bars.get(day)
        if bar is None:
            return None
        low = value(bar, "low")
        if low is None:
            return None
        path_lows.append(low)
    mae = _ret(min(path_lows), entry_price) if path_lows else None
    return {"net": gross - ROUND_TRIP_COST_PCT, "mae": mae,
            "exit_date": calendar[idx], "exit_price": price, "exit_type": rule}

def _build_events(market, calendar):
    groups = {(b, c): g.sort_values("date").reset_index(drop=True)
              for (b, c), g in market.groupby(["board", "code"], sort=False)}
    calendar_pos = {day: i for i, day in enumerate(calendar)}
    rows, rejects = [], {"unknown_limit_flag_rows": 0, "insufficient_prior_bars": 0,
                         "missing_d1_bar": 0, "invalid_d1_open": 0}
    for (board, code), hist in groups.items():
        bars = {str(row.date): row for row in hist.itertuples(index=False)}
        # Only source-published, date-effective limit-up flags can create events.
        flags = {}
        for day, bar in bars.items():
            flag = _flag(getattr(bar, "is_limit_up", None))
            flags[day] = flag
            if flag is None:
                rejects["unknown_limit_flag_rows"] += 1
        event_days = [day for day, flag in flags.items() if flag is True]
        for day in event_days:
            i = calendar_pos.get(day)
            if i is None or i < 5:
                rejects["insufficient_prior_bars"] += 1
                continue
            prev_days = calendar[i - 5:i]
            prior_bars = [bars.get(x) for x in prev_days]
            if any(x is None for x in prior_bars):
                rejects["insufficient_prior_bars"] += 1
                continue
            dbar = bars[day]
            volumes = [_num(x.volume) for x in prior_bars]
            dvol = _num(dbar.volume)
            if dvol is None or dvol <= 0 or any(v is None or v <= 0 for v in volumes):
                rejects["insufficient_prior_bars"] += 1
                continue
            ybar = prior_bars[-1]
            yvol = volumes[-1]
            prev5max = max(volumes)
            prev5median = float(pd.Series(volumes).median())
            prior_flags = [flags.get(x) for x in prev_days]
            prev3_count = sum(x is True for x in prior_flags[-3:])
            prev4_count = sum(x is True for x in prior_flags[-4:])
            prev5_count = sum(x is True for x in prior_flags)
            prev10_days = calendar[max(0, i - 10):i]
            prev10_flags = [flags.get(x) for x in prev10_days]
            prev10_count = sum(x is True for x in prev10_flags) if all(x is not None for x in prev10_flags) else None
            streak = 1
            j = i - 1
            while j >= 0 and flags.get(calendar[j]) is True:
                streak += 1
                j -= 1
            prior_one_word_streak = 0
            j = i - 1
            while j >= 0:
                prior_day = calendar[j]
                prior_bar = bars.get(prior_day)
                if flags.get(prior_day) is not True or prior_bar is None or not _one_word(prior_bar):
                    break
                prior_one_word_streak += 1
                j -= 1
            last_prev_limit_idx = next((j for j in range(i - 1, max(-1, i - 11), -1)
                                        if flags.get(calendar[j]) is True), None)
            days_since_prev_limit = i - last_prev_limit_idx if last_prev_limit_idx is not None else None
            d1_day = calendar[i + 1] if i + 1 < len(calendar) else None
            d1 = bars.get(d1_day) if d1_day else None
            if d1 is None:
                rejects["missing_d1_bar"] += 1
                continue
            entry = _num(d1.open)
            dclose = _num(dbar.close)
            if entry is None or entry <= 0 or dclose is None or dclose <= 0:
                rejects["invalid_d1_open"] += 1
                continue
            locked = _one_word(d1)
            d1_close, d1_high, d1_low = (_num(getattr(d1, k)) for k in ("close", "high", "low"))
            d2_day = calendar[i + 2] if i + 2 < len(calendar) else None
            d2 = bars.get(d2_day) if d2_day else None
            row = {
                "signal_date": day, "board": board, "code": code,
                "name": str(getattr(dbar, "name", "")),
                "d_volume": dvol, "d1_volume": yvol,
                "d_volume_vs_yday": dvol / yvol,
                "d_volume_vs_prev5_max": dvol / prev5max,
                "d_volume_vs_prev5_median": dvol / prev5median if prev5median > 0 else None,
                "d1_one_word": int(_one_word(ybar)),
                "d1_was_limit_up": int(flags.get(prev_days[-1]) is True),
                "d_one_word": int(_one_word(dbar)),
                "prev3_limit_count": prev3_count, "prev4_limit_count": prev4_count,
                "prev5_limit_count": prev5_count, "prev10_limit_count": prev10_count,
                "consecutive_limit_count": streak,
                "prior_one_word_streak": prior_one_word_streak,
                "days_since_prev_limit_up": days_since_prev_limit,
                "entry_date": d1_day, "entry_open": entry,
                "open_gap_pct": _ret(entry, dclose),
                "entry_locked_uncertain": int(locked),
                "d1_close_return_pct": _ret(d1_close, entry),
                "d1_high_opportunity_pct": _ret(d1_high, entry),
                "d1_low_adverse_pct": _ret(d1_low, entry),
                "d2_open_return_pct": _ret(_num(d2.open) if d2 is not None else None, entry),
                "d2_close_return_pct": _ret(_num(d2.close) if d2 is not None else None, entry),
                "d2_date": d2_day,
            }
            exits = {rule: _history_exit(hist, d1_day, entry, rule, calendar) for rule in EXIT_RULES}
            for rule, outcome in exits.items():
                row[f"exit_{rule}_net_pct"] = outcome["net"] if outcome else None
                row[f"exit_{rule}_mae_pct"] = outcome["mae"] if outcome else None
                row[f"exit_{rule}_date"] = outcome["exit_date"] if outcome else None
            rows.append(row)
    return pd.DataFrame(rows), rejects, groups


def _eligible(frame, p):
    mask = frame["entry_locked_uncertain"].eq(0)
    mask &= frame["d_volume_vs_yday"].le(p["non_one_word_yday_max"]).where(
        frame["d1_one_word"].eq(0), frame["d_volume_vs_yday"].le(p["one_word_yday_max"])
    )
    mask &= frame["d_volume_vs_prev5_max"].le(p["max5_volume_max"])
    mask &= frame["prev5_limit_count"].ge(p["prev5_limit_min"])
    mask &= frame["open_gap_pct"].ge(p["open_gap_min"]) & frame["open_gap_pct"].le(p["open_gap_max"])
    return mask.fillna(False)


def _metric_from_frame(frame, mask, exit_rule):
    returns = pd.to_numeric(frame.loc[mask, f"exit_{exit_rule}_net_pct"], errors="coerce")
    maes = pd.to_numeric(frame.loc[mask, f"exit_{exit_rule}_mae_pct"], errors="coerce")
    return _metrics(returns.tolist(), maes.tolist())


def _bucket_report(frame):
    valid = frame[frame["entry_locked_uncertain"].eq(0)].copy()
    valid["open_gap_bucket"] = pd.cut(
        valid["open_gap_pct"], bins=[-100, -2, 0, 2, 4, 6, 7, 8, 10, 100],
        labels=["<-2%", "-2~0%", "0~2%", "2~4%", "4~6%", "6~7%", "7~8%", "8~10%", ">=10%"],
        right=False,
    ).astype(str)
    reports = {}
    for col in ("prev3_limit_count", "prev4_limit_count", "prev5_limit_count",
                "consecutive_limit_count", "prior_one_word_streak", "d1_one_word"):
        items = {}
        for key, sub in valid.groupby(col, dropna=False):
            items[str(key)] = {
                "count": int(len(sub)),
                "d1_close": _metrics(sub["d1_close_return_pct"].tolist(), sub["d1_low_adverse_pct"].tolist()),
                "d2_close": _metrics(sub["d2_close_return_pct"].tolist(), sub["d1_low_adverse_pct"].tolist()),
            }
        reports[col] = items
    gap_items = {}
    for key, sub in valid.groupby("open_gap_bucket", observed=False):
        gap_items[str(key)] = {
            "count": int(len(sub)),
            "d1_close": _metrics(sub["d1_close_return_pct"].tolist(), sub["d1_low_adverse_pct"].tolist()),
            "d2_close": _metrics(sub["d2_close_return_pct"].tolist(), sub["d1_low_adverse_pct"].tolist()),
        }
    reports["open_gap_bucket"] = gap_items
    # User's specific case: consecutive prior one-word boards followed by D+1 open.
    reports["prior_one_word_streak_x_open_gap"] = {}
    for streak, sub in valid.groupby("prior_one_word_streak"):
        reports["prior_one_word_streak_x_open_gap"][str(streak)] = {
            str(gap): {"count": int(len(g)), **_metrics(g["d1_close_return_pct"].tolist())}
            for gap, g in sub.groupby("open_gap_bucket", observed=False)
        }
    return reports


def _period(day):
    if day <= TRAIN_END:
        return "train"
    if day <= VALIDATION_END:
        return "validation"
    if day >= TEST_START:
        return "test"
    return "excluded_boundary"


def run():
    market, source_files, source_versions, source_audit = load_market_data()
    date_sets = [set(market.loc[market.board.eq(b), "date"].dropna().unique()) for b in BOARDS]
    calendar = sorted(set.intersection(*date_sets))
    if len(calendar) < 500:
        raise RuntimeError(f"Expected approximately three years of common market days, got {len(calendar)}")
    market = market[market.date.isin(calendar)].copy()
    events, rejects, groups = _build_events(market, calendar)
    if events.empty:
        raise RuntimeError("No events passed source is_limit_up flag and entry-bar checks")
    events["period"] = events["signal_date"].map(_period)
    # Ignore any boundary days not covered by the pre-registered split.
    events = events[events.period.ne("excluded_boundary")].copy()

    grid = []
    params_product = itertools.product(
        NON_ONE_WORD_CAPS, ONE_WORD_CAPS, PREV5_MAX_CAPS, PREV5_BOARD_MIN,
        OPEN_GAP_MINS, OPEN_GAP_MAXS, EXIT_RULES,
    )
    for non_cap, one_cap, vol5_cap, board_min, gap_min, gap_max, exit_rule in params_product:
        if gap_min >= gap_max:
            continue
        p = {"non_one_word_yday_max": non_cap, "one_word_yday_max": one_cap,
             "max5_volume_max": vol5_cap, "prev5_limit_min": board_min,
             "open_gap_min": gap_min, "open_gap_max": gap_max, "exit_rule": exit_rule}
        eligible = _eligible(events, p)
        train_mask = eligible & events.period.eq("train")
        val_mask = eligible & events.period.eq("validation")
        train_metrics = _metric_from_frame(events, train_mask, exit_rule)
        val_metrics = _metric_from_frame(events, val_mask, exit_rule)
        grid.append({**p, "train": train_metrics, "validation": val_metrics,
                     "train_score": _score(train_metrics), "validation_score": _score(val_metrics)})

    grid.sort(key=lambda x: (x["train_score"], x["train"]["trade_count"]), reverse=True)
    # Validation chooses among the top 30 train-only configurations. Final test is
    # not read for parameter selection and is evaluated only for the chosen set.
    finalists = [x for x in grid[:30] if x["validation"]["trade_count"] >= 40]
    if finalists:
        selected = max(finalists, key=lambda x: (x["validation_score"], x["train_score"]))
        selection_status = "SELECTED_BY_VALIDATION_WITHIN_TRAIN_TOP30"
    else:
        selected = grid[0]
        selection_status = "NO_VALIDATION_CONFIGURATION_MET_MINIMUM_COUNT"
    selected_params = {k: selected[k] for k in (
        "non_one_word_yday_max", "one_word_yday_max", "max5_volume_max",
        "prev5_limit_min", "open_gap_min", "open_gap_max", "exit_rule",
    )}
    chosen_mask = _eligible(events, selected_params)
    test_mask = chosen_mask & events.period.eq("test")
    test_metrics = _metric_from_frame(events, test_mask, selected_params["exit_rule"])

    all_events = events[events.entry_locked_uncertain.eq(0)]
    baseline = {
        "all_executable_proxy_d1_close": _metrics(all_events["d1_close_return_pct"].tolist(),
                                                   all_events["d1_low_adverse_pct"].tolist()),
        "all_executable_proxy_d2_close": _metrics(all_events["d2_close_return_pct"].tolist(),
                                                   all_events["d1_low_adverse_pct"].tolist()),
    }
    period_metrics = {}
    for period in ("train", "validation", "test"):
        sub = events[(events.period == period) & events.entry_locked_uncertain.eq(0)]
        period_metrics[period] = {
            "event_count": int(len(sub)),
            "d1_close": _metrics(sub["d1_close_return_pct"].tolist(), sub["d1_low_adverse_pct"].tolist()),
            "d2_close": _metrics(sub["d2_close_return_pct"].tolist(), sub["d1_low_adverse_pct"].tolist()),
        }
    output = {
        "status": "SUCCEEDED",
        "strategy": "R002_three_year_full_market_low_volume_limit_up",
        "date_range": [calendar[0], calendar[-1]],
        "market_calendar_days": len(calendar),
        "source_audit": source_audit,
        "event_count": int(len(events)),
        "period_event_metrics": period_metrics,
        "executable_proxy_baseline": baseline,
        "selected_parameters": selected_params,
        "selection_status": selection_status,
        "selected_train_metrics": selected["train"],
        "selected_validation_metrics": selected["validation"],
        "selected_final_test_metrics": test_metrics,
        "final_test_window": [TEST_START, calendar[-1]],
        "top_30_train_ranked_parameters": grid[:30],
        "parameter_grid_size": len(grid),
        "feature_bucket_reports": _bucket_report(events),
        "reject_audit": rejects,
        "limit_up_flag_audit": {
            "true_rows_in_events": int(len(events)),
            "source_flag_unknown_rows": rejects["unknown_limit_flag_rows"],
            "note": "Only point-in-time is_limit_up=true is treated as a closed limit-up event; false/unknown rows are not estimated.",
        },
        "execution_assumptions": {
            "entry": "D+1 opening price; open one-word limit-up is excluded as execution uncertain",
            "exit": "Daily-bar signals execute at next session open; D+1 close/D+2 open/D+2 close are separate proxies",
            "round_trip_cost_percentage_points": ROUND_TRIP_COST_PCT,
            "intraday_path": "Daily OHLC cannot reconstruct intraday trigger order, queue fills, or opening auction liquidity",
        },
        "limitations": [
            "Historical limit-up labels are taken from the date-effective is_limit_up source field; unknown labels are excluded.",
            "The daily bar cannot tell how quickly D-1 reached its limit-up; D-1 one-word board is only a conservative proxy for fast lock.",
            "A D+1 open entry is a price proxy, not proof of fill; one-word D+1 is excluded.",
            "Parameter selection uses train through 2025-12-31 and validation through 2026-06-30; the 2026-07-01 onward final test is not used for selection.",
            "Fixed round-trip cost is a sensitivity assumption, not a broker-specific fee/slippage estimate.",
        ],
    }

    from ashare.research.runtime import prepare_dataset
    prepared = prepare_dataset(
        dataset_id="r002-three-year-" + uuid.uuid4().hex,
        board_records={b: market[market.board.eq(b)].to_dict("records") for b in BOARDS},
        source_versions=source_versions, start_date=calendar[0], end_date=calendar[-1],
        data_families=("daily_bars", "point_in_time_limit_up_flags"),
        point_in_time_policy="D-day features only; D+1 open entry filter; source date-effective limit-up flag; chronological train/validation/final-test",
    )
    experiment = start_experiment("r002-three-year-full-market", metadata={
        "dataset_manifest_sha256": prepared["manifest_sha256"],
        "strategy_id": output["strategy"], "strategy_version": "1.0.0",
        "parameter_version": "three-year-grid-v1",
        "execution_model_version": "d1-open-next-session-open-exit-v1",
        "date_range": output["date_range"], "event_count": output["event_count"],
        "split": {"train_end": TRAIN_END, "validation_end": VALIDATION_END, "test_start": TEST_START},
    })
    try:
        out: Path = experiment["output_dir"]
        events.to_csv(out / "r002_three_year_event_panel.csv", index=False, encoding="utf-8-sig")
        selected_trades = events[chosen_mask].copy()
        selected_trades.to_csv(out / "r002_three_year_selected_trades.csv", index=False, encoding="utf-8-sig")
        (out / "r002_three_year_summary.json").write_text(
            json.dumps({**output, "experiment_id": experiment["experiment_id"],
                        "dataset_manifest_sha256": prepared["manifest_sha256"]},
                       ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        (out / "r002_three_year_parameter_grid.json").write_text(
            json.dumps(grid, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        (out / "r002_three_year_dataset_manifest.json").write_text(
            json.dumps({**prepared["manifest"].payload(), "sha256": prepared["manifest_sha256"],
                        "readiness": prepared["readiness"], "diagnostics": prepared["diagnostics"]},
                       ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        write_artifact_manifest(experiment["experiment_id"], out, [
            "r002_three_year_event_panel.csv", "r002_three_year_selected_trades.csv",
            "r002_three_year_summary.json", "r002_three_year_parameter_grid.json",
            "r002_three_year_dataset_manifest.json",
        ])
        finalize_experiment(experiment, status="SUCCEEDED", metrics={
            "event_count": output["event_count"], "parameter_grid_size": len(grid),
            "selected_train": selected["train"], "selected_validation": selected["validation"],
            "selected_test": test_metrics,
        }, warnings=output["limitations"])
        print(json.dumps({"experiment_id": experiment["experiment_id"],
                          "event_count": output["event_count"], "selected_parameters": selected_params,
                          "train": selected["train"], "validation": selected["validation"],
                          "final_test": test_metrics, "output_dir": str(out)},
                         ensure_ascii=False, indent=2, default=str), flush=True)
        return output
    except BaseException as exc:
        fail_experiment(experiment, exc)
        raise


if __name__ == "__main__":
    run()
