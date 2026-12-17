"""Event-driven study of all main-board daily limit-up events.

D is the signal/limit-up session; D+1 open is a theoretical entry proxy;
D+2 is the primary evaluation/exit session. D+3 is intentionally excluded
from the primary labels. Daily bars cannot establish queue fills or intraday
execution sequence, so opportunity metrics are never called realized returns.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from ashare.research.replay.three_candidate import BOARDS, load_market_data, _finite
from ashare.research.experiments.artifacts import write_artifact_manifest
from ashare.research.experiments.registry import start_experiment, finalize_experiment, fail_experiment


LIMIT_FIELDS = ("limit_up", "upper_limit", "limit_up_price", "upper_limit_price", "涨停价")


def _limit_rate(name: str) -> float:
    return 0.05 if str(name).upper().startswith(("ST", "*ST")) else 0.10


def _round_price(value: float) -> float:
    return round(value + 1e-9, 2)


def _upper_limit(bar: pd.Series, prev_close: float | None) -> tuple[float | None, str]:
    for field in LIMIT_FIELDS:
        value = _finite(bar.get(field))
        if value is not None and value > 0:
            return value, "SOURCE_FIELD"
    if prev_close is None or prev_close <= 0:
        return None, "NO_LIMIT_REFERENCE"
    return _round_price(prev_close * (1 + _limit_rate(str(bar.get("name", ""))))), "ESTIMATED_5_OR_10_PERCENT"


def _near(a: float, b: float) -> bool:
    return abs(a - b) <= 0.011


def _safe_return(price: float | None, entry: float | None) -> float | None:
    if price is None or entry is None or entry <= 0:
        return None
    return (price / entry - 1) * 100


def _bar_map(history: pd.DataFrame) -> dict[str, pd.Series]:
    return {str(row["date"]): row for _, row in history.sort_values("date").iterrows()}


def _classify_event(history: pd.DataFrame, day: str, calendar: list[str], bars: dict[str, pd.Series]):
    bar = bars.get(day)
    if bar is None:
        return None
    pos = {d: i for i, d in enumerate(calendar)}
    i = pos[day]
    previous_day = calendar[i - 1] if i > 0 else None
    previous = bars.get(previous_day) if previous_day else None
    prev_close = _finite(previous.get("close")) if previous is not None else None
    upper, limit_source = _upper_limit(bar, prev_close)
    close, high = _finite(bar.get("close")), _finite(bar.get("high"))
    op, low = _finite(bar.get("open")), _finite(bar.get("low"))
    if upper is None or close is None or high is None or op is None or low is None:
        return None
    closed_limit = _near(close, upper)
    touched_limit = high >= upper - 0.011
    if not closed_limit and not touched_limit:
        return None

    streak = 1 if closed_limit else 0
    streak_status = "KNOWN"
    if closed_limit:
        j = i - 1
        while j >= 0:
            prior_day = calendar[j]
            prior = bars.get(prior_day)
            if prior is None:
                streak_status = "BROKEN_BY_MISSING_OR_SUSPENDED_BAR"
                break
            prior_prev_day = calendar[j - 1] if j > 0 else None
            prior_prev = bars.get(prior_prev_day) if prior_prev_day else None
            prior_prev_close = _finite(prior_prev.get("close")) if prior_prev is not None else None
            prior_upper, _ = _upper_limit(prior, prior_prev_close)
            prior_close = _finite(prior.get("close"))
            if prior_upper is None or prior_close is None:
                streak_status = "UNKNOWN_PREVIOUS_LIMIT_REFERENCE"
                break
            if not _near(prior_close, prior_upper):
                break
            streak += 1
            j -= 1

    one_word = all(_near(value, upper) for value in (op, high, low, close))
    if closed_limit:
        event_type = "ONE_WORD_CLOSE_LIMIT" if one_word else "TURNOVER_CLOSE_LIMIT"
        board_height = "FIRST_BOARD" if streak == 1 else ("SECOND_BOARD" if streak == 2 else "THREE_PLUS_BOARDS")
    else:
        event_type, board_height = "TOUCHED_BUT_FAILED_CLOSE", "FAILED_LIMIT_TOUCH"
    return {
        "limit_up_price_d": upper, "limit_price_source_d": limit_source,
        "closed_limit_up_d": int(closed_limit), "touched_limit_up_d": int(touched_limit),
        "event_type": event_type, "board_height": board_height,
        "consecutive_limit_up_count": streak if closed_limit else 0,
        "streak_status": streak_status,
        "d_open_gap_pct": _safe_return(op, prev_close),
        "d_intraday_return_pct": _safe_return(close, op),
        "d_close_return_pct": _safe_return(close, prev_close),
        "d_amplitude_pct": ((high - low) / prev_close * 100) if prev_close else None,
        "d_close_position": (close - low) / (high - low) if high > low else 0.5,
        "d_upper_shadow_pct": (high - max(op, close)) / close * 100 if close else None,
        "d_volume": _finite(bar.get("volume")),
        "d_volume_ratio_5d": (
            _finite(bar.get("volume")) / (
                sum(_finite(bars[calendar[k]].get("volume")) for k in range(max(0, i - 5), i))
                / 5
            )
            if i >= 5 and all(
                bars.get(calendar[k]) is not None
                and _finite(bars[calendar[k]].get("volume")) is not None
                for k in range(i - 5, i)
            )
            and sum(_finite(bars[calendar[k]].get("volume")) for k in range(i - 5, i)) > 0
            and _finite(bar.get("volume")) is not None else None
        ),
        "d_amount": _finite(bar.get("amount")),
        "d_turnover_rate": _finite(bar.get("turnover_rate", bar.get("turnover"))),
        "d_open": op, "d_high": high, "d_low": low, "d_close": close,
        "d_prev_close": prev_close,
    }


def _outcomes(history: pd.DataFrame, day: str, calendar: list[str], event: dict) -> dict:
    pos = {d: i for i, d in enumerate(calendar)}
    i = pos[day]
    result = {"d1_date": None, "d2_date": None, "d1_status": "NOT_AVAILABLE",
              "d2_status": "NOT_AVAILABLE", "entry_execution_status": "NOT_EVALUATED"}
    if i + 1 >= len(calendar):
        result.update(d1_status="INSUFFICIENT_MARKET_CALENDAR", d2_status="INSUFFICIENT_MARKET_CALENDAR")
        return result
    d1day = calendar[i + 1]
    result["d1_date"] = d1day
    if i + 2 >= len(calendar):
        result["d2_status"] = "INSUFFICIENT_MARKET_CALENDAR"
    else:
        result["d2_date"] = calendar[i + 2]
    bars = _bar_map(history)
    d1 = bars.get(d1day)
    d2 = bars.get(result["d2_date"]) if result["d2_date"] else None
    if d1 is None:
        result["d1_status"] = "SUSPENDED_OR_MISSING_BAR"
        result["entry_execution_status"] = "NO_D1_BAR"
        return result
    result["d1_status"] = "BAR_AVAILABLE"
    entry = _finite(d1.get("open"))
    d1close, d1high, d1low = (_finite(d1.get(k)) for k in ("close", "high", "low"))
    # Use D+1 previous close (D close) for the upper-limit price reference.
    d1upper, d1limit_source = _upper_limit(d1, event.get("d_close"))
    open_locked = entry is not None and d1upper is not None and _near(entry, d1upper)
    result.update({
        "entry_price_d1_open": entry,
        "entry_execution_status": "ENTRY_EXECUTION_UNCERTAIN" if open_locked else "OPEN_PRICE_PROXY_ONLY",
        "d1_limit_price": d1upper, "d1_limit_price_source": d1limit_source,
        "d1_open_return_from_d_close_pct": _safe_return(entry, event.get("d_close")),
        "d1_close_return_from_entry_pct": _safe_return(d1close, entry),
        "d1_high_return_from_entry_pct": _safe_return(d1high, entry),
        "d1_low_return_from_entry_pct": _safe_return(d1low, entry),
    })
    if d2 is None:
        result["d2_status"] = "SUSPENDED_OR_MISSING_BAR" if result["d2_date"] else "INSUFFICIENT_MARKET_CALENDAR"
        return result
    result["d2_status"] = "BAR_AVAILABLE"
    d2open, d2high, d2low, d2close = (_finite(d2.get(k)) for k in ("open", "high", "low", "close"))
    result.update({
        "d2_open_return_from_entry_pct": _safe_return(d2open, entry),
        "d2_high_opportunity_from_entry_pct": _safe_return(d2high, entry),
        "d2_low_adverse_from_entry_pct": _safe_return(d2low, entry),
        "d2_close_return_from_entry_pct": _safe_return(d2close, entry),
        "d2_open_exit_proxy_return_pct": _safe_return(d2open, entry),
        "d2_close_exit_proxy_return_pct": _safe_return(d2close, entry),
        "d1_d2_observed_path_mae_pct": min(
            [x for x in (_safe_return(d1low, entry), _safe_return(d2low, entry)) if x is not None],
            default=None,
        ),
        "d2_close_profitable": int(d2close > entry) if d2close is not None and entry is not None else None,
        "d2_high_positive_opportunity": int(d2high > entry) if d2high is not None and entry is not None else None,
    })
    d2upper, source = _upper_limit(d2, _finite(d1.get("close")))
    result.update({
        "d2_close_at_limit_proxy": int(_near(d2close, d2upper)) if d2close is not None and d2upper is not None else None,
        "d2_high_touched_limit_proxy": int(d2high >= d2upper - 0.011) if d2high is not None and d2upper is not None else None,
        "d2_limit_price_source": source,
    })
    return result


def _add_feature_buckets(frame: pd.DataFrame, column: str) -> pd.DataFrame:
    values = pd.to_numeric(frame[column], errors="coerce")
    valid = values.notna()
    result = pd.Series("MISSING", index=frame.index, dtype="object")
    if int(valid.sum()) >= 5:
        ranks = values.loc[valid].rank(method="first")
        buckets = pd.qcut(ranks, q=min(5, int(valid.sum())), labels=False, duplicates="drop")
        result.loc[valid] = buckets.map(lambda x: f"Q{int(x) + 1}").astype(str)
    frame[column + "_bucket"] = result
    return frame


def _metric_pack(frame: pd.DataFrame) -> dict:
    d1 = frame[frame["d1_status"].eq("BAR_AVAILABLE")]
    d2 = frame[frame["d2_status"].eq("BAR_AVAILABLE")]
    entry_ok = d2[~d2["entry_execution_status"].eq("ENTRY_EXECUTION_UNCERTAIN")]
    def mean(data, col):
        values = pd.to_numeric(data.get(col, pd.Series(dtype=float)), errors="coerce").dropna()
        return round(float(values.mean()), 6) if len(values) else None
    def median(data, col):
        values = pd.to_numeric(data.get(col, pd.Series(dtype=float)), errors="coerce").dropna()
        return round(float(values.median()), 6) if len(values) else None
    def rate(data, col):
        return mean(data, col)
    ret = pd.to_numeric(d2.get("d2_close_return_from_entry_pct", pd.Series(dtype=float)), errors="coerce").dropna()
    return {
        "event_count": int(len(frame)), "d1_available": int(len(d1)), "d2_available": int(len(d2)),
        "entry_execution_uncertain": int(frame["entry_execution_status"].eq("ENTRY_EXECUTION_UNCERTAIN").sum()),
        "d2_close_mean_return_pct": mean(d2, "d2_close_return_from_entry_pct"),
        "d2_close_median_return_pct": median(d2, "d2_close_return_from_entry_pct"),
        "d2_close_win_rate": rate(d2, "d2_close_profitable"),
        "d2_high_opportunity_mean_pct": mean(d2, "d2_high_opportunity_from_entry_pct"),
        "d2_high_positive_opportunity_rate": rate(d2, "d2_high_positive_opportunity"),
        "d2_mae_mean_pct": mean(d2, "d1_d2_observed_path_mae_pct"),
        "d2_loss_5pct_rate": round(float((ret <= -5).mean()), 6) if len(ret) else None,
        "d2_loss_8pct_rate": round(float((ret <= -8).mean()), 6) if len(ret) else None,
        "d2_close_limit_rate": rate(d2, "d2_close_at_limit_proxy"),
        "d2_touched_limit_rate": rate(d2, "d2_high_touched_limit_proxy"),
        "d2_open_exit_proxy_mean_pct": mean(entry_ok, "d2_open_exit_proxy_return_pct"),
        "d2_close_exit_proxy_mean_pct": mean(entry_ok, "d2_close_exit_proxy_return_pct"),
    }


def run() -> dict:
    market, source_files, source_versions, source_audit = load_market_data()
    calendar = sorted(market["date"].dropna().unique().tolist())
    groups = {(b, c): g.sort_values("date") for (b, c), g in market.groupby(["board", "code"], sort=False)}
    bars_by_stock = {key: _bar_map(group) for key, group in groups.items()}
    rows = []
    for (board, code), history in groups.items():
        bars = bars_by_stock[(board, code)]
        for day in calendar:
            event = _classify_event(history, day, calendar, bars)
            if event is None:
                continue
            base = {"signal_date": day, "board": board, "code": code,
                    "name": str(bars[day].get("name", ""))}
            base.update(event)
            base.update(_outcomes(history, day, calendar, event))
            rows.append(base)
    events = pd.DataFrame(rows)
    if events.empty:
        raise RuntimeError("No limit-up or failed-limit-touch events detected; inspect source limit-price fields and data coverage")

    # Same-date whole-main-board benchmark: equal-weight D+1-open to D+2-close.
    benchmark = {}
    for day in calendar:
        i = calendar.index(day)
        if i + 2 >= len(calendar):
            continue
        d1day, d2day = calendar[i + 1], calendar[i + 2]
        sub = market[market["date"].isin([d1day, d2day])]
        p = sub.pivot_table(index=["board", "code"], columns="date", values=["open", "close"], aggfunc="last")
        if ("open", d1day) not in p or ("close", d2day) not in p:
            continue
        returns = (p[("close", d2day)] / p[("open", d1day)] - 1) * 100
        benchmark[day] = float(returns.replace([float("inf"), -float("inf")], pd.NA).dropna().mean()) if returns.notna().any() else None
    daily_counts = events.groupby("signal_date").agg(
        total_event_count=("code", "count"),
        closed_limit_up_count=("closed_limit_up_d", "sum"),
        failed_touch_count=("closed_limit_up_d", lambda values: int((values == 0).sum())),
    ).reindex(calendar, fill_value=0).rename_axis("signal_date").reset_index()
    events["market_d1_open_to_d2_close_benchmark_pct"] = events["signal_date"].map(benchmark)
    events["d2_close_excess_vs_market_pct"] = (
        pd.to_numeric(events["d2_close_return_from_entry_pct"], errors="coerce")
        - pd.to_numeric(events["market_d1_open_to_d2_close_benchmark_pct"], errors="coerce")
    )

    for feature in ("d_open_gap_pct", "d_amplitude_pct", "d_close_position",
                    "d_volume_ratio_5d", "d_turnover_rate"):
        events = _add_feature_buckets(events, feature)

    closed = events[events["closed_limit_up_d"].eq(1)].copy()
    controls = events[events["closed_limit_up_d"].eq(0)].copy()
    groups_summary = {}
    for col in ("event_type", "board_height", "board", "signal_month"):
        if col == "signal_month":
            events[col] = events["signal_date"].str[:7]
        groups_summary[col] = {
            str(key): _metric_pack(group)
            for key, group in events.groupby(col, dropna=False)
        }
    experiment = start_experiment("main-board-limit-up-event-study", metadata={
        "strategy_id": "all_main_board_limit_up_event_study",
        "strategy_version": "event-study-v1",
        "board_universe": list(BOARDS), "source_versions": source_versions,
        "date_range": [calendar[0], calendar[-1]], "market_trading_days": len(calendar),
        "signal_definition": "D close equals source upper-limit price, else estimated 10% ordinary/5% ST; touched-but-failed is a separate control",
        "entry_definition": "D+1 open theoretical proxy; opening at upper limit marked execution uncertain",
        "primary_exit_horizon": "D+2; D+3 excluded from primary outcomes",
        "point_in_time_policy": "D-day and earlier features only; D+1/D+2 bars used exclusively as outcomes",
    })
    try:
        out: Path = experiment["output_dir"]
        events.to_csv(out / "limit_up_event_panel.csv", index=False, encoding="utf-8-sig")
        closed.to_csv(out / "limit_up_closed_events.csv", index=False, encoding="utf-8-sig")
        daily_counts.to_csv(out / "daily_limit_up_event_counts.csv", index=False, encoding="utf-8-sig")
        controls.to_csv(out / "limit_up_failed_touch_control.csv", index=False, encoding="utf-8-sig")
        summary = {
            "status": "SUCCEEDED", "date_range": [calendar[0], calendar[-1]],
            "market_trading_days": len(calendar), "source_audit": source_audit,
            "source_field_audit": {
                field: {
                    "present": field in market.columns,
                    "non_null_rows": int(market[field].notna().sum()) if field in market.columns else 0,
                }
                for field in ("open", "high", "low", "close", "volume", "amount",
                              "turnover_rate", "turnover", *LIMIT_FIELDS)
            },
            "daily_event_count_rows": int(len(daily_counts)),
            "daily_limit_up_event_counts": daily_counts.to_dict("records"),
            "total_event_rows": int(len(events)), "closed_limit_up_events": int(len(closed)),
            "failed_touch_control_events": int(len(controls)),
            "closed_limit_up_metrics": _metric_pack(closed),
            "failed_touch_control_metrics": _metric_pack(controls),
            "event_group_metrics": groups_summary,
        "closed_event_feature_bucket_metrics": {
            feature + "_bucket": {
                str(key): _metric_pack(group)
                for key, group in closed.groupby(feature + "_bucket", dropna=False)
            }
            for feature in ("d_open_gap_pct", "d_amplitude_pct", "d_close_position",
                            "d_volume_ratio_5d", "d_turnover_rate")
        },
            "d1_status_counts": events["d1_status"].value_counts().to_dict(),
            "d2_status_counts": events["d2_status"].value_counts().to_dict(),
            "limit_price_source_counts": events["limit_price_source_d"].value_counts().to_dict(),
            "board_height_counts": closed["board_height"].value_counts().to_dict(),
            "execution_warning": "D+1 open and D+2 open/close are price proxies, not confirmed fills. D+2 intraday high is an opportunity bound, not realizable P&L. Daily bars cannot reveal queue fills, seal time, board openings/reseals, or intraday execution order.",
            "limit_rule_warning": "When no source upper-limit price exists, 10% ordinary/5% ST estimation is used; IPO/listing and other special regimes may be misclassified and must be audited.",
            "benchmark_warning": "Equal-weight benchmark is a same-signal-date main-board D+1 open to D+2 close proxy; constituent coverage may differ by day.",
            "baseline_policy": "baseline-fixed-v1 remains frozen and is not tuned or replaced by this event study.",
        }
        (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        write_artifact_manifest(experiment["experiment_id"], out, [
            "limit_up_event_panel.csv", "limit_up_closed_events.csv",
            "limit_up_failed_touch_control.csv", "daily_limit_up_event_counts.csv", "summary.json",
        ])
        finalize_experiment(experiment, status="SUCCEEDED", metrics={
            "closed_limit_up_events": len(closed),
            "failed_touch_control_events": len(controls),
            "d2_close_mean_return_pct": _metric_pack(closed)["d2_close_mean_return_pct"],
        })
        print(json.dumps(summary, ensure_ascii=False, indent=2, default=str), flush=True)
        return summary
    except BaseException as exc:
        fail_experiment(experiment, exc)
        raise


if __name__ == "__main__":
    run()
