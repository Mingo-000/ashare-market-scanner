"""R2 descriptive feature and startup-signal analysis for the provisional R1 event cohort."""
from __future__ import annotations

import csv
import json
import math
import os
import re
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean, median
from typing import Any, Iterable, Mapping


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
            name = str(row.get("name") or "").strip().upper()
            is_st = name.startswith(("ST", "*ST", "S*ST"))
            if previous_close is not None and valid_count > 5:
                multiplier = 1.05 if is_st else 1.10
                cap = math.floor(previous_close * multiplier * 100 + 0.5000001) / 100
                row["is_limit_up"] = round(row["close"], 2) == round(cap, 2)
                row["one_price_limit_up"] = (
                    row["is_limit_up"]
                    and round(row["high"], 2) == round(row["low"], 2) == round(row["close"], 2)
                )
            else:
                row["is_limit_up"] = False
                row["one_price_limit_up"] = False
            previous_close = row["close"]
    return by_code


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
        "performance_claims_allowed": False,
        "limitations": [
            "All group statistics are exploratory and use only the 134-session provisional daily dataset.",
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
    with (output_dir / "startup_signal_outcomes.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        fields = sorted({key for row in signal_outcomes for key in row}) if signal_outcomes else ["event_id", "signal_type"]
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(signal_outcomes)
    print(json.dumps({"output_dir": str(output_dir), "summary": summary}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
