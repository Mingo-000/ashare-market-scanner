"""Performance metrics with explicit denominators and separate event/opportunity views."""
from __future__ import annotations

import math
from collections import defaultdict
from statistics import median
from typing import Any, Iterable, Mapping, Sequence


def _finite(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _summarize(values: Sequence[float]) -> dict[str, Any]:
    n = len(values)
    if not n:
        return {"count": 0, "win_count": 0, "loss_count": 0, "flat_count": 0,
                "win_rate_pct": None, "mean_pct": None, "median_pct": None,
                "profit_factor": None, "expected_return_pct": None,
                "compound_sequence_return_pct": None, "max_drawdown_pct": None,
                "p05_pct": None, "p95_pct": None}
    ordered = sorted(values)
    wins = [x for x in values if x > 0]
    losses = [x for x in values if x < 0]
    nav = peak = 1.0
    max_dd = 0.0
    for value in values:
        nav *= max(0.0, 1 + value / 100)
        peak = max(peak, nav)
        if peak:
            max_dd = min(max_dd, (nav / peak - 1) * 100)
    def quantile(q):
        if not ordered: return None
        pos = (len(ordered) - 1) * q
        lo, hi = math.floor(pos), math.ceil(pos)
        return ordered[lo] if lo == hi else ordered[lo] * (hi-pos) + ordered[hi] * (pos-lo)
    gross_loss = abs(sum(losses))
    mean_value = sum(values) / n
    variance = sum((value - mean_value) ** 2 for value in values) / n
    longest_wins = longest_losses = current_wins = current_losses = 0
    for value in values:
        current_wins = current_wins + 1 if value > 0 else 0
        current_losses = current_losses + 1 if value < 0 else 0
        longest_wins = max(longest_wins, current_wins)
        longest_losses = max(longest_losses, current_losses)
    return {
        "count": n, "win_count": len(wins), "loss_count": len(losses),
        "flat_count": n-len(wins)-len(losses),
        "win_rate_pct": len(wins)/n*100,
        "mean_pct": mean_value, "median_pct": median(values),
        "mean_win_pct": sum(wins)/len(wins) if wins else None,
        "mean_loss_pct": sum(losses)/len(losses) if losses else None,
        "payoff_ratio": (sum(wins)/len(wins)) / abs(sum(losses)/len(losses))
                        if wins and losses else None,
        "profit_factor": sum(wins)/gross_loss if gross_loss else None,
        "expected_return_pct": mean_value, "volatility_pct": math.sqrt(variance),
        "longest_consecutive_wins": longest_wins,
        "longest_consecutive_losses": longest_losses,
        "compound_sequence_return_pct": (nav-1)*100,
        "max_drawdown_pct": max_dd, "p05_pct": quantile(.05), "p95_pct": quantile(.95),
    }


def group_independent_opportunities(events: Iterable[Mapping[str, Any]], *,
                                    max_gap_days: int = 5) -> list[dict[str, Any]]:
    """Group repeated same-stock events into episodes; retains every member event."""
    if max_gap_days < 0:
        raise ValueError("max_gap_days cannot be negative")
    rows = sorted((dict(x) for x in events),
                  key=lambda x: (str(x.get("board","")), str(x.get("code","")), str(x.get("signal_date",""))))
    groups: list[dict[str, Any]] = []
    for row in rows:
        key = (str(row.get("board","")), str(row.get("code","")))
        previous = next((g for g in reversed(groups) if g["stock_key"] == key), None)
        date = str(row.get("signal_date",""))
        if previous and previous.get("last_signal_date") and date:
            try:
                from datetime import date as _date
                gap = (_date.fromisoformat(date) - _date.fromisoformat(previous["last_signal_date"])).days
            except ValueError:
                gap = max_gap_days + 1
        else:
            gap = max_gap_days + 1
        if previous and 0 <= gap <= max_gap_days:
            previous["events"].append(row)
            previous["last_signal_date"] = date
        else:
            groups.append({"opportunity_id": f"{key[0]}:{key[1]}:{date}",
                           "stock_key": key, "first_signal_date": date,
                           "last_signal_date": date, "events": [row]})
    return groups


def evaluate_performance(events: Iterable[Mapping[str, Any]], *,
                         return_field: str = "net_return_pct",
                         maturity_field: str = "outcome_status",
                         group_gap_days: int = 5) -> dict[str, Any]:
    rows = [dict(x) for x in events]
    matured = [r for r in rows if r.get(maturity_field) == "MATURED"]
    values = [v for r in matured if (v := _finite(r.get(return_field))) is not None]
    opportunities = group_independent_opportunities(matured, max_gap_days=group_gap_days)
    opportunity_values = []
    for group in opportunities:
        vals = [_finite(x.get(return_field)) for x in group["events"]]
        vals = [x for x in vals if x is not None]
        if vals:
            opportunity_values.append(vals[0])
    blocked = sum(r.get(maturity_field) in {"DATA_BLOCKED", "BLOCKED"} for r in rows)
    in_progress = sum(r.get(maturity_field) == "IN_PROGRESS" for r in rows)
    execution_rows = [r for r in rows if r.get("fill_status") in {"FILLED", "PARTIAL_FILL", "NO_FILL"}]
    filled = sum(r.get("fill_status") == "FILLED" for r in execution_rows)
    partial = sum(r.get("fill_status") == "PARTIAL_FILL" for r in execution_rows)
    no_fill = sum(r.get("fill_status") == "NO_FILL" for r in execution_rows)
    any_fill = filled + partial
    missing_return = sum(_finite(r.get(return_field)) is None for r in matured)
    special = sum(r.get(maturity_field) == "SPECIAL_OUTCOME" for r in rows)
    holding = [_finite(r.get("holding_days")) for r in rows]
    holding = [x for x in holding if x is not None]
    return {
        "schema_version": 1, "return_field": return_field,
        "signal_event_view": _summarize(values),
        "independent_opportunity_view": _summarize(opportunity_values),
        "uncertainty": {
            "signal_event_mean_iid_bootstrap": bootstrap_mean_interval(values),
            "opportunity_mean_iid_bootstrap": bootstrap_mean_interval(opportunity_values),
            "warning": "IID intervals are provisional; correlated stocks/sectors/dates require clustered resampling.",
        },
        "cohort_accounting": {"total_events": len(rows), "matured_events": len(matured),
                              "in_progress_events": in_progress, "blocked_events": blocked,
                              "special_outcome_events": special, "matured_without_valid_return": missing_return,
                              "excluded_or_unclassified": len(rows)-len(matured)-in_progress-blocked-special,
                              "independent_opportunity_count": len(opportunities)},
        "execution": {"evaluated_orders": len(execution_rows), "fully_filled": filled,
                      "partial_fills": partial, "no_fill": no_fill,
                      "any_fill_orders": any_fill,
                      "any_fill_rate_pct": any_fill / len(execution_rows) * 100 if execution_rows else None,
                      "full_fill_rate_pct": filled / len(execution_rows) * 100 if execution_rows else None,
                      "no_fill_rate_pct": no_fill / len(execution_rows) * 100 if execution_rows else None},
        "holding_period": {"count": len(holding), "mean_days": sum(holding)/len(holding) if holding else None},
        "warning": "Event-sequence compounding is descriptive, not portfolio NAV.",
    }


def bootstrap_mean_interval(values: Sequence[float], *, confidence: float = .95,
                            resamples: int = 1000, seed: int = 7) -> dict[str, Any]:
    """Deterministic bootstrap interval; caller should cluster-resample dependent events."""
    if not 0 < confidence < 1 or resamples < 100:
        raise ValueError("invalid confidence or resamples")
    if len(values) < 2:
        return {"count": len(values), "lower": None, "upper": None, "method": "iid_bootstrap_proxy"}
    import random
    rng = random.Random(seed)
    means = sorted(sum(rng.choice(values) for _ in values)/len(values) for _ in range(resamples))
    alpha = (1-confidence)/2
    return {"count": len(values), "lower": means[int(alpha*(resamples-1))],
            "upper": means[int((1-alpha)*(resamples-1))],
            "confidence": confidence, "resamples": resamples,
            "seed": seed, "method": "iid_bootstrap_proxy",
            "warning": "Use stock/sector/time clustered resampling for dependent events."}



def evaluate_fixed_horizons(events: Iterable[Mapping[str, Any]], *,
                            horizons: Sequence[int] = (1, 3, 5, 10),
                            group_gap_days: int = 5) -> dict[str, Any]:
    """Evaluate each fixed horizon using its own maturity field and denominator."""
    rows = [dict(x) for x in events]
    return {
        f"{int(h)}d": evaluate_performance(
            rows, return_field=f"close_return_{int(h)}d_pct",
            maturity_field=f"maturity_{int(h)}d", group_gap_days=group_gap_days,
        )
        for h in horizons
    }


def summarize_signal_potential(events: Iterable[Mapping[str, Any]], *,
                               horizons: Sequence[int] = (1, 3, 5, 10)) -> dict[str, Any]:
    """Summarize MFE/MAE price-path potential; these are not realized returns."""
    rows = [dict(x) for x in events]
    result: dict[str, Any] = {"event_count": len(rows), "horizons": {},
                              "scope": "signal_potential_not_realized_pnl"}
    for horizon in horizons:
        h = int(horizon)
        valid = [r for r in rows if r.get(f"maturity_{h}d") == "MATURED"]
        mfe = [v for r in valid if (v := _finite(r.get(f"mfe_{h}d_pct"))) is not None]
        mae = [v for r in valid if (v := _finite(r.get(f"mae_{h}d_pct"))) is not None]
        result["horizons"][f"{h}d"] = {
            "matured_events": len(valid),
            "mfe_count": len(mfe), "mfe_mean_pct": sum(mfe)/len(mfe) if mfe else None,
            "mfe_median_pct": median(mfe) if mfe else None,
            "mae_count": len(mae), "mae_mean_pct": sum(mae)/len(mae) if mae else None,
            "mae_median_pct": median(mae) if mae else None,
        }
    return result
