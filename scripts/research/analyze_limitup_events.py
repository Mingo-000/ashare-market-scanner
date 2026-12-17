"""R2 descriptive feature and startup-signal analysis for the provisional R1 event cohort."""
from __future__ import annotations

import csv
import json
import math
import os
import re
from collections import Counter, defaultdict
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from statistics import mean, median
from typing import Any, Iterable, Mapping

from ashare.research.strategy_lab.limitup_relaunch import build_model_readiness_matrix


SIGNAL_FIELDS = {
    "ma5_reclaim": "first_ma5_reclaim_date",
    "range_breakout": "first_range_breakout_date",
    "price_repair": "first_repair_date",
    "low_volume_strength": "first_low_volume_strength_date",
    "t3_t5_limit_up": "first_limit_up_t3_t5_date",
}


def _float(value: Any) -> float | None:
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (TypeError, ValueError):
        return None


def bucket_ma10_distance(value: Any) -> str:
    number = _float(value)
    if number is None:
        return "MISSING"
    if number <= 0:
        return "AT_OR_BELOW_MA10"
    if number <= 1:
        return "ABOVE_0_TO_1"
    if number <= 3:
        return "ABOVE_1_TO_3"
    if number <= 5:
        return "ABOVE_3_TO_5"
    return "ABOVE_5"


def bucket_volume_ratio(value: Any) -> str:
    number = _float(value)
    if number is None:
        return "MISSING"
    if number < 0.5:
        return "LT_0_5"
    if number < 0.8:
        return "0_5_TO_0_8"
    if number < 1.0:
        return "0_8_TO_1_0"
    return "GE_1_0"


def wilson_interval(successes: int, total: int, z: float = 1.96) -> tuple[float | None, float | None]:
    if total <= 0:
        return None, None
    p = successes / total
    denom = 1 + z * z / total
    center = (p + z * z / (2 * total)) / denom
    half = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denom
    return max(0.0, center - half), min(1.0, center + half)


def summarize_group(rows: list[Mapping[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {"event_count": len(rows)}
    for field in ("again_limit_up_3d", "again_limit_up_5d"):
        values = [row.get(field) for row in rows if row.get(field) is not None]
        successes = sum(bool(value) for value in values)
        lower, upper = wilson_interval(successes, len(values))
        result[field] = {
            "matured_n": len(values),
            "rate": successes / len(values) if values else None,
            "wilson_95_low": lower,
            "wilson_95_high": upper,
        }
    for field in ("t2_close_return_5d_pct", "t2_close_return_10d_pct", "t2_close_return_20d_pct"):
        values = [float(row[field]) for row in rows if row.get(field) not in (None, "")]
        result[field] = {
            "matured_n": len(values),
            "mean": mean(values) if values else None,
            "median": median(values) if values else None,
            "positive_rate": sum(value > 0 for value in values) / len(values) if values else None,
        }
    return result


def group_events(events: list[dict[str, Any]], field: str, bucket_fn) -> list[dict[str, Any]]:
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for event in events:
        if event.get("setup_status") != "READY":
            continue
        groups[bucket_fn(event.get(field))].append(event)
    output = []
    for label, rows in sorted(groups.items()):
        output.append({"bucket": label, **summarize_group(rows)})
    return output


def _daily_limit_price(previous_close: float, is_st: bool, direction: int) -> float:
    if direction > 0:
        multiplier = Decimal("1.05") if is_st else Decimal("1.10")
    else:
        multiplier = Decimal("0.95") if is_st else Decimal("0.90")
    return float((Decimal(str(previous_close)) * multiplier).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def load_daily_valid_rows(data_root: Path) -> dict[tuple[str, str], list[dict[str, Any]]]:
    by_code: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for board in ("main_sh", "main_sz"):
        folder = data_root / "boards" / board / "daily"
        for path in sorted(folder.glob("*.csv")):
            with path.open("r", encoding="utf-8-sig", newline="") as stream:
                for source in csv.DictReader(stream):
                    code = str(source.get("code") or "").strip()
                    day = str(source.get("date") or "")[:10]
                    status = str(source.get("tradestatus") or "").strip()
                    if not code or not day or status in {"-1", "0"}:
                        continue
                    values = {key: _float(source.get(key)) for key in ("open", "high", "low", "close", "volume")}
                    if any(value is None for value in values.values()):
                        continue
                    if any(values[key] <= 0 for key in ("open", "high", "low", "close")) or values["volume"] < 0:
                        continue
                    by_code[(board, code)].append({
                        "date": day, "name": source.get("name"),
                        **values, "amount": _float(source.get("amount")),
                    })
    for key in by_code:
        by_code[key].sort(key=lambda row: row["date"])
        previous_close = None
        valid_count = 0
        for row in by_code[key]:
            valid_count += 1
            row["previous_close"] = previous_close
            row["valid_session_index"] = valid_count
            name = str(row.get("name") or "").strip().upper()
            is_st = name.startswith(("ST", "*ST", "S*ST"))
            row["return_pct"] = (row["close"] / previous_close - 1) * 100 if previous_close else None
            if previous_close is not None and valid_count > 5:
                up_cap = _daily_limit_price(previous_close, is_st, 1)
                down_cap = _daily_limit_price(previous_close, is_st, -1)
                row["is_limit_up"] = round(row["close"], 2) == round(up_cap, 2)
                row["is_limit_down"] = round(row["close"], 2) == round(down_cap, 2)
                row["one_price_limit_up"] = (
                    row["is_limit_up"]
                    and round(row["high"], 2) == round(row["low"], 2) == round(row["close"], 2)
                )
            else:
                row["is_limit_up"] = False
                row["is_limit_down"] = False
                row["one_price_limit_up"] = False
            previous_close = row["close"]
    return by_code



def build_market_breadth(daily_by_code: Mapping[tuple[str, str], list[dict[str, Any]]]) -> list[dict[str, Any]]:
    by_date: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for rows in daily_by_code.values():
        for row in rows:
            if row.get("previous_close") is not None and row.get("valid_session_index", 0) > 5:
                by_date[row["date"]].append(row)
    dates = sorted(by_date)
    output: list[dict[str, Any]] = []
    for day in dates:
        rows = by_date[day]
        returns = [float(row["return_pct"]) for row in rows if row.get("return_pct") is not None]
        advancers = sum(value > 0 for value in returns)
        decliners = sum(value < 0 for value in returns)
        unchanged = sum(value == 0 for value in returns)
        total = len(returns)
        output.append({
            "date": day,
            "eligible_stock_count": total,
            "advancers": advancers,
            "decliners": decliners,
            "unchanged": unchanged,
            "advancer_ratio": advancers / total if total else None,
            "decliner_ratio": decliners / total if total else None,
            "equal_weight_return_pct": mean(returns) if returns else None,
            "median_return_pct": median(returns) if returns else None,
            "limit_up_count": sum(bool(row.get("is_limit_up")) for row in rows),
            "limit_down_count": sum(bool(row.get("is_limit_down")) for row in rows),
        })
    for index, row in enumerate(output):
        window = output[max(0, index - 4):index + 1]
        adv = [item["advancer_ratio"] for item in window if item["advancer_ratio"] is not None]
        ret = [item["equal_weight_return_pct"] for item in window if item["equal_weight_return_pct"] is not None]
        row["advancer_ratio_5d_mean"] = mean(adv) if adv else None
        row["equal_weight_return_5d_mean_pct"] = mean(ret) if ret else None
        breadth = row["advancer_ratio"]
        trend = row["equal_weight_return_5d_mean_pct"]
        if breadth is None or trend is None:
            regime = "MISSING"
        elif breadth >= 0.60 and trend > 0:
            regime = "BREADTH_STRONG_UP"
        elif breadth <= 0.40 and trend < 0:
            regime = "BREADTH_WEAK_DOWN"
        elif breadth >= 0.60:
            regime = "BREADTH_STRONG"
        elif breadth <= 0.40:
            regime = "BREADTH_WEAK"
        else:
            regime = "BREADTH_MIXED"
        row["market_regime"] = regime
    limit_counts = sorted(row["limit_up_count"] for row in output)
    if limit_counts:
        q25 = limit_counts[int((len(limit_counts) - 1) * 0.25)]
        q75 = limit_counts[int((len(limit_counts) - 1) * 0.75)]
    else:
        q25 = q75 = 0
    for row in output:
        count = row["limit_up_count"]
        row["limit_up_activity_bucket"] = "LOW" if count <= q25 else "HIGH" if count >= q75 else "MID"
    return output


def attach_event_market_context(
    events: list[dict[str, Any]], market_breadth: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    by_date = {row["date"]: row for row in market_breadth}
    output = []
    for event in events:
        t0 = by_date.get(event.get("t0_date"), {})
        t2 = by_date.get(event.get("t2_date"), {})
        output.append({
            "event_id": event.get("event_id"),
            "board": event.get("board"),
            "code": event.get("code"),
            "t0_date": event.get("t0_date"),
            "t2_date": event.get("t2_date"),
            "t0_market_regime": t0.get("market_regime", "MISSING"),
            "t2_market_regime": t2.get("market_regime", "MISSING"),
            "t2_advancer_ratio": t2.get("advancer_ratio"),
            "t2_advancer_ratio_5d_mean": t2.get("advancer_ratio_5d_mean"),
            "t2_limit_up_count": t2.get("limit_up_count"),
            "t2_limit_down_count": t2.get("limit_down_count"),
            "t2_limit_up_activity_bucket": t2.get("limit_up_activity_bucket", "MISSING"),
        })
    return output

def build_signal_outcomes(
    events: list[dict[str, Any]],
    daily_by_code: Mapping[tuple[str, str], list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    output: list[dict[str, Any]] = []
    index_by_code: dict[tuple[str, str], dict[str, int]] = {
        key: {row["date"]: index for index, row in enumerate(rows)}
        for key, rows in daily_by_code.items()
    }
    for event in events:
        key = (str(event.get("board")), str(event.get("code")))
        rows = daily_by_code.get(key) or []
        date_index = index_by_code.get(key) or {}
        for signal_name, signal_field in SIGNAL_FIELDS.items():
            signal_date = event.get(signal_field)
            if not signal_date or signal_date not in date_index:
                continue
            index = date_index[signal_date]
            signal = rows[index]
            future = rows[index + 1:]
            status = "ONE_PRICE_LIMIT_UP_UNFILLABLE" if signal["one_price_limit_up"] else "DAILY_CLOSE_PROXY_NOT_CONFIRMED_FILL"
            item: dict[str, Any] = {
                "event_id": event.get("event_id"),
                "board": event.get("board"),
                "code": event.get("code"),
                "signal_type": signal_name,
                "signal_date": signal_date,
                "t2_date": event.get("t2_date"),
                "signal_status": status,
                "signal_day_limit_up": signal["is_limit_up"],
                "future_valid_stock_sessions": len(future),
            }
            t_dates = [event.get("t3_date"), event.get("t4_date"), event.get("t5_date")]
            item["signal_delay_after_t2"] = next((i + 3 for i, day in enumerate(t_dates) if day == signal_date), None)
            for horizon in (2, 3, 5, 10, 20):
                path = future[:horizon]
                mature = len(path) == horizon
                endpoint = path[-1] if mature else None
                item[f"return_{horizon}d_pct"] = (
                    (endpoint["close"] / signal["close"] - 1) * 100 if endpoint else None
                )
                item[f"mfe_{horizon}d_pct"] = (
                    (max(row["high"] for row in path) / signal["close"] - 1) * 100
                    if mature else None
                )
                item[f"mae_{horizon}d_pct"] = (
                    (min(row["low"] for row in path) / signal["close"] - 1) * 100
                    if mature else None
                )
            output.append(item)
    return output


def summarize_signal_outcomes(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    output = []
    for signal_type in SIGNAL_FIELDS:
        group = [row for row in rows if row["signal_type"] == signal_type]
        proxy = [row for row in group if row["signal_status"] == "DAILY_CLOSE_PROXY_NOT_CONFIRMED_FILL"]
        locked = sum(row["signal_status"] == "ONE_PRICE_LIMIT_UP_UNFILLABLE" for row in group)
        item: dict[str, Any] = {
            "signal_type": signal_type,
            "signal_count": len(group),
            "daily_close_proxy_count": len(proxy),
            "one_price_limit_up_unfillable_count": locked,
            "delay_distribution": dict(sorted(Counter(str(row["signal_delay_after_t2"]) for row in group).items())),
        }
        for horizon in (2, 3, 5, 10, 20):
            values = [float(row[f"return_{horizon}d_pct"]) for row in proxy if row.get(f"return_{horizon}d_pct") is not None]
            item[f"return_{horizon}d"] = {
                "matured_n": len(values),
                "mean": mean(values) if values else None,
                "median": median(values) if values else None,
                "positive_rate": sum(value > 0 for value in values) / len(values) if values else None,
            }
        output.append(item)
    return output


def main() -> int:
    research_root = Path(os.getenv("ASHARE_RESEARCH_ROOT", "")).resolve()
    data_root = Path(os.getenv("ASHARE_DATA_ROOT", "")).resolve()
    source_run_id = os.getenv("ASHARE_SOURCE_EVENT_RUN_ID", "49598081486-1")
    run_id = os.getenv("ASHARE_RUN_ID") or os.getenv("GITHUB_RUN_ID") or "local"
    safe_run_id = re.sub(r"[^A-Za-z0-9_.-]", "_", str(run_id))
    r0_report_path = research_root / "r0-data-audit" / safe_run_id / "data-readiness.json"
    if not r0_report_path.is_file():
        raise FileNotFoundError(f"R0 data-readiness report is missing: {r0_report_path}")
    r0_report = json.loads(r0_report_path.read_text(encoding="utf-8"))
    intraday_audit = r0_report.get("intraday_inspection") or {}
    readiness = r0_report.get("readiness") or {}
    model_coverage = {
        "available_target_times": intraday_audit.get("intraday_1440_manifest_target_times", []),
        "intraday_session_count": len(intraday_audit.get("intraday_1440_manifest_dates", [])),
        "historical_5m_continuity_verified": bool(readiness.get("intraday_models_verified", False)),
        "point_in_time_security_status_verified": bool(
            readiness.get("historical_universe_integrity_verified", False)
            and readiness.get("delisted_and_historical_st_status_verified", False)
        ),
        "corporate_actions_verified": False,
    }
    model_readiness = build_model_readiness_matrix(model_coverage)
    source_dir = research_root / "r1-event-study" / source_run_id
    event_path = source_dir / "event_candidates.csv"
    manifest_path = source_dir / "dataset_manifest.json"
    if not event_path.is_file() or not manifest_path.is_file():
        raise FileNotFoundError(f"R1 source run is incomplete: {source_dir}")
    if not data_root.is_dir():
        raise FileNotFoundError(f"Missing daily data root: {data_root}")

    with event_path.open("r", encoding="utf-8-sig", newline="") as stream:
        events = list(csv.DictReader(stream))
    for row in events:
        for field in ("consecutive_limit_up_count", "t2_t1_volume_ratio", "t2_low_vs_ma10_pct",
                      "t2_close_vs_ma10_pct", "t2_close_return_5d_pct", "t2_close_return_10d_pct",
                      "t2_close_return_20d_pct"):
            row[field] = _float(row.get(field))
        for field in ("again_limit_up_3d", "again_limit_up_5d"):
            value = str(row.get(field, "")).strip().lower()
            row[field] = True if value == "true" else False if value == "false" else None

    ready = [row for row in events if row.get("setup_status") == "READY"]
    ma10_groups = group_events(ready, "t2_low_vs_ma10_pct", bucket_ma10_distance)
    volume_groups = group_events(ready, "t2_t1_volume_ratio", bucket_volume_ratio)
    joint_groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in ready:
        joint_groups[(bucket_ma10_distance(row.get("t2_low_vs_ma10_pct")),
                      bucket_volume_ratio(row.get("t2_t1_volume_ratio")))].append(row)
    joint = [
        {"ma10_bucket": key[0], "volume_ratio_bucket": key[1], **summarize_group(group)}
        for key, group in sorted(joint_groups.items())
    ]
    direction_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in ready:
        t1_down = row.get("t1_return_pct") not in (None, "") and float(row["t1_return_pct"]) < 0
        t2_down = row.get("t2_return_pct") not in (None, "") and float(row["t2_return_pct"]) < 0
        label = ("T1_DOWN_" if t1_down else "T1_NOT_DOWN_") + ("T2_DOWN" if t2_down else "T2_NOT_DOWN")
        direction_groups[label].append(row)
    direction = [{"pattern": key, **summarize_group(group)} for key, group in sorted(direction_groups.items())]

    daily_by_code = load_daily_valid_rows(data_root)
    market_breadth = build_market_breadth(daily_by_code)
    event_market_context = attach_event_market_context(ready, market_breadth)
    market_by_event = {row["event_id"]: row for row in event_market_context}
    ready_with_market = [{**event, **market_by_event.get(event.get("event_id"), {})} for event in ready]
    market_regime_groups = []
    for field, label in (("t0_market_regime", "t0_market_regime"), ("t2_market_regime", "t2_market_regime")):
        grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for event in ready_with_market:
            grouped[str(event.get(field) or "MISSING")].append(event)
        market_regime_groups.append({
            "dimension": label,
            "groups": [{"bucket": bucket, **summarize_group(group)} for bucket, group in sorted(grouped.items())],
        })
    activity_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for event in ready_with_market:
        activity_groups[str(event.get("t2_limit_up_activity_bucket") or "MISSING")].append(event)
    market_activity_groups = [
        {"bucket": bucket, **summarize_group(group)}
        for bucket, group in sorted(activity_groups.items())
    ]
    signal_outcomes = build_signal_outcomes(ready, daily_by_code)
    signal_summary = summarize_signal_outcomes(signal_outcomes)
    ma10_touch = {
        "AT_OR_BELOW_MA10": summarize_group([row for row in ready if row.get("t2_low_vs_ma10_pct") is not None and row["t2_low_vs_ma10_pct"] <= 0]),
        "ABOVE_MA10": summarize_group([row for row in ready if row.get("t2_low_vs_ma10_pct") is not None and row["t2_low_vs_ma10_pct"] > 0]),
    }
    summary = {
        "study_status": "EXPLORATORY_PROVISIONAL",
        "source_r1_run_id": source_run_id,
        "source_event_count": len(events),
        "ready_event_count": len(ready),
        "ma10_low_distance_groups": ma10_groups,
        "volume_ratio_groups": volume_groups,
        "ma10_volume_joint_groups": joint,
        "ma10_touch_vs_above": ma10_touch,
        "t1_t2_direction_groups": direction,
        "startup_signal_summary": signal_summary,
        "signal_outcome_count": len(signal_outcomes),
        "six_model_readiness": model_readiness,
        "six_model_blocked_count": sum(row["status"] == "BLOCKED_DATA" for row in model_readiness),
        "market_breadth_summary": {
            "date_count": len(market_breadth),
            "mean_advancer_ratio": mean([row["advancer_ratio"] for row in market_breadth if row["advancer_ratio"] is not None]) if market_breadth else None,
            "median_limit_up_count": median([row["limit_up_count"] for row in market_breadth]) if market_breadth else None,
            "regime_distribution": dict(sorted(Counter(row["market_regime"] for row in market_breadth).items())),
            "limit_up_activity_distribution": dict(sorted(Counter(row["limit_up_activity_bucket"] for row in market_breadth).items())),
            "interpretation": "DERIVED_FROM_AVAILABLE_MAIN_BOARD_DAILY_BARS_ONLY",
        },
        "market_regime_groups": market_regime_groups,
        "market_limitup_activity_groups": market_activity_groups,
        "performance_claims_allowed": False,
        "limitations": [
            "All group statistics are exploratory and use only the 134-session provisional daily dataset.",
            "Market breadth is derived from available main-board daily bars; no historical index or point-in-time sector membership is used.",
            "Limit-up activity quartiles are retrospective descriptive buckets over the full observed window and are not live signal thresholds.",
            "Forward returns from T2 close or signal-day close are not executable intraday entry results.",
            "Signal-day locked one-price limit-up cases are counted as unfillable, not treated as filled.",
            "Historical ST/delisting universe, corporate actions and adjustment factors remain unverified.",
            "No parameter optimization or model selection is performed in this phase.",
        ],
    }

    safe_run = re.sub(r"[^A-Za-z0-9_.-]", "_", str(run_id))
    output_dir = research_root / "r2-feature-analysis" / safe_run
    output_dir.mkdir(parents=True, exist_ok=False)
    (output_dir / "feature_analysis.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    with (output_dir / "ma10_volume_groups.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        rows = []
        for row in ma10_groups:
            rows.append({"dimension": "ma10_low_distance", **row})
        for row in volume_groups:
            rows.append({"dimension": "t2_t1_volume_ratio", **row})
        writer = csv.DictWriter(stream, fieldnames=sorted({key for row in rows for key in row}) if rows else ["dimension", "bucket"])
        writer.writeheader()
        writer.writerows(rows)
    with (output_dir / "six_model_readiness.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        fields = ["model_id", "target_id", "entry_method", "entry_time_points", "status",
                  "available_intraday_sessions", "missing_entry_times", "reasons",
                  "robust_sample_gate_met", "production_eligible"]
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in model_readiness:
            writer.writerow({**row,
                "entry_time_points": "|".join(row["entry_time_points"]),
                "missing_entry_times": "|".join(row["missing_entry_times"]),
                "reasons": "|".join(row["reasons"]),
            })
    with (output_dir / "market_breadth_daily.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        fields = sorted({key for row in market_breadth for key in row}) if market_breadth else ["date"]
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(market_breadth)
    with (output_dir / "event_market_context.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        fields = sorted({key for row in event_market_context for key in row}) if event_market_context else ["event_id", "t0_date", "t2_date"]
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(event_market_context)
    with (output_dir / "startup_signal_outcomes.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        fields = sorted({key for row in signal_outcomes for key in row}) if signal_outcomes else ["event_id", "signal_type"]
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(signal_outcomes)
    print(json.dumps({"output_dir": str(output_dir), "summary": summary}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
