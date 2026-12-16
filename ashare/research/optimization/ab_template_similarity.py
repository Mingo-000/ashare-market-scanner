"""Research-only A/B template reconstruction and matched-control study.

All features are computed at the signal-day close from that day's and prior
daily bars only. Forward returns are attached in a separate label pass.
"""
from __future__ import annotations

# R001 syntax-corrected research execution revision

import argparse
import csv
import json
import math
import os
import random
from collections import defaultdict
from pathlib import Path
from statistics import median
from typing import Any, Mapping, Sequence

from ashare.analysis.data_access.daily_bars import load_board_daily_bars, list_board_daily_files
from ashare.research.datasets.manifest import build_dataset_manifest
from ashare.research.runtime import fingerprint_source_files, prepare_dataset
from ashare.research.replay.execution import ExecutionModel, net_return_after_costs
from ashare.storage.paths import research_root

BOARDS = ("main_sh", "main_sz", "chinext", "star")
HORIZONS = (1, 2, 3, 5, 8, 10)
THRESHOLDS = (0.55, 0.65, 0.75, 0.85)
CASE_SPECS = (
    {"case_id": "A_DEEPKEADA_0708", "name_contains": "深科达", "month_day": "07-08", "role": "template_A"},
    {"case_id": "B_DINGYANG_0916", "name_contains": "鼎阳科技", "month_day": "09-16", "role": "template_B"},
    {"case_id": "B_DINGYANG_1123", "name_contains": "鼎阳科技", "month_day": "11-23", "role": "holdout_case_B"},
)
A_KEYS = (
    "trend_10d_pct", "trend_5d_pct", "prior3_volume_vs_prior10",
    "prior5_volume_vs_prior10", "prev_volume_vs_prior5",
    "signal_volume_vs_prev", "signal_volume_vs_prior5",
    "signal_low_vs_prior5_low_pct", "signal_low_vs_prior10_low_pct",
    "close_vs_prior5_low_pct", "close_position", "rebound_from_low_pct",
    "open_to_close_pct", "lower_shadow_ratio", "close_vs_ma5_pct",
)
B_KEYS = (
    "trend_10d_pct", "prior3_volume_vs_prior10", "prior5_volume_vs_prior10",
    "prior5_range_pct", "prior10_range_pct", "signal_low_vs_prior5_low_pct",
    "close_vs_prior5_high_pct", "close_vs_ma5_pct", "signal_volume_vs_prev",
    "signal_volume_vs_prior5", "close_position", "rebound_from_low_pct",
    "open_to_close_pct",
)
WEIGHTS_A = {k: 1.0 for k in A_KEYS}
WEIGHTS_B = {k: 1.0 for k in B_KEYS}


def finite(value: Any) -> float | None:
    try:
        x = float(value)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def pct(a: float | None, b: float | None) -> float | None:
    if a is None or b is None or b == 0:
        return None
    return (a / b - 1.0) * 100.0


def mean(values: Sequence[float]) -> float | None:
    return sum(values) / len(values) if values else None


def _candle(row: Mapping[str, Any]) -> dict[str, float] | None:
    op, hi, lo, close = (finite(row.get(k)) for k in ("open", "high", "low", "close"))
    if any(x is None for x in (op, hi, lo, close)) or hi <= lo:
        return None
    span = hi - lo
    return {
        "close_position": min(1.0, max(0.0, (close - lo) / span)),
        "lower_shadow_ratio": min(1.0, max(0.0, (min(op, close) - lo) / span)),
        "upper_shadow_ratio": min(1.0, max(0.0, (hi - max(op, close)) / span)),
        "range_pct": span / close * 100.0 if close else 0.0,
    }


def extract_signal_features(
    history: Sequence[Mapping[str, Any]], signal: Mapping[str, Any],
    *, board: str, code: str,
) -> dict[str, Any] | None:
    """Build a point-in-time feature vector; history must end before signal date."""
    if len(history) < 20:
        return None
    prior = list(history[-20:])
    closes = [finite(x.get("close")) for x in prior]
    highs = [finite(x.get("high")) for x in prior]
    lows = [finite(x.get("low")) for x in prior]
    volumes = [finite(x.get("volume")) for x in prior]
    amounts = [finite(x.get("amount")) for x in prior]
    op, hi, lo, close, volume = (
        finite(signal.get(k)) for k in ("open", "high", "low", "close", "volume")
    )
    if any(x is None for x in (op, hi, lo, close, volume)) or hi <= lo or close <= 0 or volume <= 0:
        return None
    if any(x is None for x in closes + highs + lows + volumes):
        return None
    c = _candle(signal)
    if c is None:
        return None
    pclose = closes[-1]
    prev_vol = volumes[-1]
    prior3 = mean(volumes[-3:])
    prior5 = mean(volumes[-5:])
    prior5_before_previous_day = mean(volumes[-6:-1])
    prior10 = mean(volumes[-10:])
    prior20_amount = mean([x for x in amounts[-20:] if x is not None])
    ma5 = mean(list(closes[-4:]) + [close])
    p5_low, p10_low = min(lows[-5:]), min(lows[-10:])
    p5_high = max(highs[-5:])
    p5_range = (max(highs[-5:]) / min(lows[-5:]) - 1) * 100
    p10_range = (max(highs[-10:]) / min(lows[-10:]) - 1) * 100
    close_5ago = closes[-5]
    close_10ago = closes[-10]
    result = {
        "date": str(signal.get("date", ""))[:10],
        "board": board, "code": str(code), "name": str(signal.get("name", "")),
        "open": op, "high": hi, "low": lo, "close": close, "volume": volume,
        "amount": finite(signal.get("amount")),
        "avg_amount_20": prior20_amount,
        "trend_5d_pct": pct(close, close_5ago),
        "trend_10d_pct": pct(close, close_10ago),
        "prior3_volume_vs_prior10": prior3 / prior10 if prior10 else None,
        "prior5_volume_vs_prior10": prior5 / prior10 if prior10 else None,
        "prev_volume_vs_prior5": prev_vol / prior5_before_previous_day if prior5_before_previous_day else None,
        "signal_volume_vs_prev": volume / prev_vol if prev_vol else None,
        "signal_volume_vs_prior5": volume / prior5 if prior5 else None,
        "signal_low_vs_prior5_low_pct": pct(lo, p5_low),
        "signal_low_vs_prior10_low_pct": pct(lo, p10_low),
        "close_vs_prior5_low_pct": pct(close, p5_low),
        "close_vs_prior5_high_pct": pct(close, p5_high),
        "prior5_range_pct": p5_range, "prior10_range_pct": p10_range,
        "close_position": c["close_position"],
        "lower_shadow_ratio": c["lower_shadow_ratio"],
        "upper_shadow_ratio": c["upper_shadow_ratio"],
        "signal_range_pct": c["range_pct"],
        "rebound_from_low_pct": pct(close, lo),
        "open_to_close_pct": pct(close, op),
        "close_vs_ma5_pct": pct(close, ma5),
    }
    return result


def _mad_scale(values: Sequence[float]) -> float:
    clean = [x for x in values if math.isfinite(x)]
    if len(clean) < 3:
        return max(1.0, abs(median(clean)) * 0.1) if clean else 1.0
    center = median(clean)
    mad = median([abs(x - center) for x in clean])
    if mad > 1e-9:
        return 1.4826 * mad
    ordered = sorted(clean)
    q1 = ordered[len(ordered) // 4]
    q3 = ordered[(3 * len(ordered)) // 4]
    return max((q3 - q1) / 1.349, 1e-3)


def fit_scales(train_rows: Sequence[Mapping[str, Any]], keys: Sequence[str]) -> dict[str, float]:
    return {key: _mad_scale([x for row in train_rows if (x := finite(row.get(key))) is not None])
            for key in keys}


def similarity_score(
    row: Mapping[str, Any], anchor: Mapping[str, Any], keys: Sequence[str],
    scales: Mapping[str, float], weights: Mapping[str, float],
) -> tuple[float | None, dict[str, float | None]]:
    distances = {}
    weighted = []
    for key in keys:
        x, target = finite(row.get(key)), finite(anchor.get(key))
        if x is None or target is None:
            distances[key] = None
            continue
        distance = min(5.0, abs(x - target) / max(float(scales.get(key, 1.0)), 1e-6))
        distances[key] = distance
        weighted.append((distance, float(weights.get(key, 1.0))))
    total_weight = sum(w for _, w in weighted)
    if not total_weight:
        return None, distances
    avg_distance = sum(d * w for d, w in weighted) / total_weight
    return math.exp(-0.75 * avg_distance), distances


def _case_matches(features: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    results = []
    for spec in CASE_SPECS:
        matches = [dict(x) for x in features
                   if spec["name_contains"] in str(x.get("name", ""))
                   and str(x.get("date", "")).endswith(spec["month_day"])]
        if len(matches) == 1:
            results.append({**spec, "status": "RESOLVED", "match": matches[0],
                            "candidate_dates": [matches[0]["date"]]})
        elif not matches:
            results.append({**spec, "status": "NOT_FOUND", "match": None, "candidate_dates": []})
        else:
            results.append({**spec, "status": "AMBIGUOUS", "match": None,
                            "candidate_dates": sorted({x["date"] for x in matches})})
    return results


def _label_forward(
    row: Mapping[str, Any], by_day: Mapping[str, Mapping[str, Any]],
    dates: Sequence[str], date_index: Mapping[str, int],
    *, model: ExecutionModel, split_end_index: int,
) -> dict[str, Any]:
    out = {}
    i = date_index[row["date"]]
    entry_day = dates[i + 1] if i + 1 <= split_end_index else None
    entry_bar = by_day.get(entry_day) if entry_day else None
    entry = finite(entry_bar.get("open")) if entry_bar else None
    if entry_bar and entry is not None:
        # A one-price limit-up bar is not treated as an executable buy.
        prev_close = finite(row.get("close"))
        board = row["board"]
        is_st = "ST" in str(row.get("name", "")).upper() or str(row.get("isST", "")) == "1"
        limit_pct = 0.20 if board in ("star", "chinext") else (0.05 if is_st else 0.10)
        cap = round(prev_close * (1 + limit_pct) + 1e-9, 2) if prev_close else None
        one_price = (finite(entry_bar.get("high")) == finite(entry_bar.get("low"))
                     == finite(entry_bar.get("close")) == entry)
        if cap is not None and one_price and entry >= cap - 0.011:
            entry = None
    for horizon in HORIZONS:
        exit_index = i + 1 + horizon
        if exit_index > split_end_index:
            out[f"net_{horizon}d_pct"] = None
            continue
        exit_day = dates[exit_index] if exit_index < len(dates) else None
        exit_bar = by_day.get(exit_day) if exit_day else None
        exit_price = finite(exit_bar.get("close")) if exit_bar else None
        value = net_return_after_costs(entry, exit_price, model=model) if entry and exit_price else None
        out[f"net_{horizon}d_pct"] = value * 100 if value is not None else None
    out["entry_date"] = entry_day
    out["entry_price_proxy"] = entry
    return out


def _liquidity_buckets(rows: Sequence[dict[str, Any]]) -> None:
    groups = defaultdict(list)
    for row in rows:
        amount = finite(row.get("avg_amount_20"))
        if amount is not None and amount > 0:
            groups[(row["date"], row["board"])].append((amount, row))
    for items in groups.values():
        items.sort(key=lambda x: (x[0], x[1]["code"]))
        n = len(items)
        for i, (_, row) in enumerate(items):
            row["liquidity_bucket"] = min(4, int(i * 5 / max(n, 1)))
    for row in rows:
        row.setdefault("liquidity_bucket", -1)


def _clustered_bootstrap_interval(
    pairs: Sequence[tuple[Mapping[str, Any], Mapping[str, Any]]],
    return_key: str, *, seed: int, rounds: int = 1000,
) -> dict[str, Any]:
    """Resample whole signal dates, retaining within-date dependence."""
    by_date = defaultdict(list)
    for candidate, control in pairs:
        a, b = finite(candidate.get(return_key)), finite(control.get(return_key))
        if a is not None and b is not None:
            by_date[str(candidate["date"])].append(a - b)
    clusters = [(sum(values), len(values)) for values in by_date.values() if values]
    if len(clusters) < 2:
        return {"clusters": len(clusters), "n": sum(n for _, n in clusters),
                "lower": None, "upper": None, "method": "signal_date_cluster_bootstrap"}
    rng = random.Random(seed)
    estimates = []
    for _ in range(rounds):
        sampled = [rng.choice(clusters) for _ in range(len(clusters))]
        count = sum(n for _, n in sampled)
        estimates.append(sum(total for total, _ in sampled) / count if count else 0.0)
    estimates.sort()
    return {"clusters": len(clusters), "n": sum(n for _, n in clusters),
            "lower": estimates[max(0, int(rounds * 0.025))],
            "upper": estimates[min(rounds - 1, int(rounds * 0.975))],
            "confidence": 0.95, "rounds": rounds, "seed": seed,
            "method": "signal_date_cluster_bootstrap",
            "warning": "Repeated-stock dependence across dates is not fully clustered."}


def _return_stats(values: Sequence[float]) -> dict[str, Any]:
    clean = [float(x) for x in values if finite(x) is not None]
    if not clean:
        return {"n": 0, "mean_pct": None, "median_pct": None, "win_rate_pct": None, "profit_factor": None}
    wins = [x for x in clean if x > 0]
    losses = [-x for x in clean if x < 0]
    return {"n": len(clean), "mean_pct": mean(clean), "median_pct": median(clean),
            "win_rate_pct": len(wins) / len(clean) * 100,
            "profit_factor": sum(wins) / sum(losses) if losses else (None if not wins else "inf")}


def matched_control_report(rows: Sequence[dict[str, Any]], family: str, threshold: float,
                           horizon: int, *, seed: int) -> dict[str, Any]:
    score_key = "similarity_A" if family == "A" else "similarity_B"
    ret_key = f"net_{horizon}d_pct"
    eligible = [x for x in rows if finite(x.get(ret_key)) is not None
                and finite(x.get(score_key)) is not None and int(x.get("liquidity_bucket", -1)) >= 0]
    groups = defaultdict(list)
    for row in eligible:
        groups[(row["date"], row["board"], int(row["liquidity_bucket"]))].append(row)
    pairs = []
    for key, items in sorted(groups.items()):
        high = sorted([x for x in items if x[score_key] >= threshold],
                      key=lambda x: (-x[score_key], x["code"]))
        controls = [x for x in items if x[score_key] < threshold]
        used = set()
        for candidate in high:
            amount = finite(candidate.get("avg_amount_20")) or 0.0
            choices = [x for x in controls if x["code"] not in used]
            if not choices:
                continue
            control = min(choices, key=lambda x: (
                abs(math.log(max(finite(x.get("avg_amount_20")) or 1.0, 1.0)
                             / max(amount, 1.0))), -float(x.get(score_key) or 0), x["code"]))
            used.add(control["code"])
            pairs.append((candidate, control))
    high_values = [float(a[ret_key]) for a, _ in pairs]
    control_values = [float(b[ret_key]) for _, b in pairs]
    diffs = [a - b for a, b in zip(high_values, control_values)]
    return {"family": family, "threshold": threshold, "horizon_days": horizon,
            "matched_pairs": len(pairs), "high_similarity": _return_stats(high_values),
            "matched_control": _return_stats(control_values),
            "paired_mean_difference_pct": mean(diffs),
            "paired_difference_95ci": _clustered_bootstrap_interval(pairs, ret_key, seed=seed),
            "matching": "same signal date + board + prior-20-session average-amount quintile; 1:1 without replacement",
            "limitations": ["Controls may still differ on unobserved characteristics.",
                            "Signal-date clusters are resampled; repeated-stock dependence across dates remains."]}


def build_study() -> tuple[list[dict[str, Any]], dict[str, Any], dict[str, Any]]:
    board_rows = {}
    all_date_sets = []
    source_files = {}
    for board in BOARDS:
        source_files[board] = list_board_daily_files(board)
        frame = load_board_daily_bars(board)
        if frame.empty:
            raise RuntimeError(f"No persisted daily bars for {board}")
        records = frame.to_dict("records")
        by_code = defaultdict(dict)
        date_set = set()
        for record in records:
            day = str(record.get("date", ""))[:10]
            code = str(record.get("code", "")).strip()
            if not day or not code:
                continue
            by_code[code][day] = record
            date_set.add(day)
        board_rows[board] = by_code
        all_date_sets.append(date_set)
    common_dates = sorted(set.intersection(*all_date_sets))
    if len(common_dates) < 80:
        raise RuntimeError(f"Need at least 80 common sessions for train/validation/test; found {len(common_dates)}")
    train_end = int(len(common_dates) * 0.60)
    validation_end = int(len(common_dates) * 0.80)
    source_versions = fingerprint_source_files(source_files)
    board_records = {board: [row for by_day in stocks.values() for row in by_day.values()]
                     for board, stocks in board_rows.items()}
    prepared = prepare_dataset(
        dataset_id="r001-ab-template-similarity-v1", board_records=board_records,
        source_versions={**source_versions, "loader": "ashare.analysis.data_access.daily_bars"},
        start_date=common_dates[0], end_date=common_dates[-1],
        data_families=("daily_bars", "amount_turnover"),
        point_in_time_policy="signal-date-only; forward-labels-separated; historical-universe-caveat")
    if prepared["readiness"]["status"] == "BLOCKED":
        raise RuntimeError("A/B research dataset readiness BLOCKED: " + json.dumps(prepared["readiness"], ensure_ascii=False))
    split = {"train": [common_dates[0], common_dates[train_end - 1]],
             "validation": [common_dates[train_end], common_dates[validation_end - 1]],
             "test": [common_dates[validation_end], common_dates[-1]],
             "common_session_count": len(common_dates),
             "split_rule": "chronological 60% train / 20% validation / 20% sealed test"}
    all_features = []
    for board, stocks in board_rows.items():
        for code, by_day in stocks.items():
            for i in range(20, len(common_dates)):
                day = common_dates[i]
                if day not in by_day:
                    continue
                if "ST" in str(by_day[day].get("name", "")).upper():
                    continue
                history_days = common_dates[i - 20:i]
                if any(d not in by_day for d in history_days):
                    continue
                feature = extract_signal_features(
                    [by_day[d] for d in history_days], by_day[day], board=board, code=code)
                if feature:
                    all_features.append(feature)
    all_features.sort(key=lambda x: (x["date"], x["board"], x["code"]))
    cases = _case_matches(all_features)
    train_start, train_last = split["train"]
    train_rows = [x for x in all_features if train_start <= x["date"] <= train_last]
    anchors = {}
    anchor_status = {}
    for case in cases:
        anchor_status[case["case_id"]] = {k: v for k, v in case.items() if k != "match"}
        if case["role"] in ("template_A", "template_B") and case["status"] == "RESOLVED":
            if not (train_start <= case["match"]["date"] <= train_last):
                anchor_status[case["case_id"]]["status"] = "OUTSIDE_TRAIN_WINDOW"
                continue
            anchors[case["role"]] = case["match"]
    if "template_A" not in anchors or "template_B" not in anchors:
        raise RuntimeError("Template anchors not resolved uniquely inside training window: "
                           + json.dumps(anchor_status, ensure_ascii=False))
    scales_a, scales_b = fit_scales(train_rows, A_KEYS), fit_scales(train_rows, B_KEYS)
    for row in all_features:
        row["similarity_A"], row["A_feature_distances"] = similarity_score(
            row, anchors["template_A"], A_KEYS, scales_a, WEIGHTS_A)
        row["similarity_B"], row["B_feature_distances"] = similarity_score(
            row, anchors["template_B"], B_KEYS, scales_b, WEIGHTS_B)
        if row["date"] <= train_last:
            row["split"] = "train"
        elif row["date"] <= split["validation"][1]:
            row["split"] = "validation"
        else:
            row["split"] = "test_sealed"
    _liquidity_buckets(all_features)
    by_stock = {board: stocks for board, stocks in board_rows.items()}
    date_index = {d: i for i, d in enumerate(common_dates)}
    model = ExecutionModel(slippage_bps=10.0, commission_rate=0.0003,
                           stamp_duty_rate=0.0005, transfer_rate=0.00001,
                           max_participation_rate=0.05)
    for row in all_features:
        # Test outcomes remain deliberately absent in the discovery stage.
        if row["split"] == "test_sealed":
            continue
        by_day = by_stock[row["board"]][row["code"]]
        split_end_index = train_end - 1 if row["split"] == "train" else validation_end - 1
        row.update(_label_forward(row, by_day, common_dates, date_index, model=model,
                                  split_end_index=split_end_index))
    audit = {"split": split, "dataset_manifest": {**prepared["manifest"].payload(), "sha256": prepared["manifest_sha256"]},
             "source_file_fingerprints": source_versions, "readiness": prepared["readiness"],
             "data_quality": prepared["diagnostics"], "anchors": anchor_status,
             "anchor_features": {k: {key: v for key, v in val.items()
                                     if key not in ("A_feature_distances", "B_feature_distances")}
                                 for k, val in anchors.items()},
             "feature_count": len(all_features),
             "feature_count_by_split": {s: sum(x["split"] == s for x in all_features)
                                        for s in ("train", "validation", "test_sealed")},
             "data_policy": "source daily CSVs read-only; ST stocks excluded; features through signal close; test forward labels not calculated"}
    return all_features, audit, {"model": model, "board_rows": board_rows, "dates": common_dates}


def run_discovery() -> dict[str, Any]:
    rows, audit, _ = build_study()
    validation = [x for x in rows if x["split"] == "validation"]
    reports = []
    for family in ("A", "B"):
        for threshold in THRESHOLDS:
            for horizon in HORIZONS:
                reports.append(matched_control_report(validation, family, threshold, horizon,
                                                      seed=20261216 + int(threshold * 100) + horizon))
    root_value = os.getenv("ASHARE_RESEARCH_ROOT")
    if root_value:
        root = Path(root_value)
    else:
        root = research_root("r001-ab-template-similarity")
    root.mkdir(parents=True, exist_ok=True)
    candidate_path = root / "ab_template_candidates.csv"
    safe_rows = []
    for row in rows:
        safe = {k: v for k, v in row.items() if not k.endswith("_feature_distances")}
        safe["A_feature_distances_json"] = json.dumps(row.get("A_feature_distances", {}), ensure_ascii=False)
        safe["B_feature_distances_json"] = json.dumps(row.get("B_feature_distances", {}), ensure_ascii=False)
        safe_rows.append(safe)
    fields = sorted({k for row in safe_rows for k in row})
    with candidate_path.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(safe_rows)
    (root / "ab_template_case_audit.json").write_text(
        json.dumps(audit, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    (root / "ab_template_matched_controls.json").write_text(
        json.dumps(reports, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    summary = {
        "status": "DISCOVERY_COMPLETE",
        "split": audit["split"],
        "anchors": audit["anchors"],
        "feature_count_by_split": audit["feature_count_by_split"],
        "validation_thresholds": list(THRESHOLDS),
        "horizons": list(HORIZONS),
        "matched_control_rows": len(reports),
        "test_policy": "test_sealed: no forward outcome labels or test-based selection in this stage",
        "outputs": [candidate_path.name, "ab_template_case_audit.json", "ab_template_matched_controls.json"],
        "warnings": [
            "Each family currently has one anchor exemplar; similarity is distance to that case, not a learned multi-example archetype.",
            "Similarity scores are normalized indices, not probabilities of profit.",
            "Similarity is a research feature, not a standalone buy signal.",
            "Matching controls only match date, board and prior-20-session liquidity bucket; residual confounding remains.",
            "Matched-difference confidence intervals use signal-date cluster bootstrap; repeated-stock dependence across dates remains.",
            "Matched-control forward labels use proportional cost rates without the portfolio simulator minimum commission; absolute event returns are not account P&L.",
            "Daily OHLC cannot prove intraday order priority or executable fills.",
            "If historical point-in-time universe membership is unavailable, survivorship bias remains."
        ]
    }
    (root / "ab_template_discovery_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", choices=("discovery",), default="discovery")
    args = parser.parse_args()
    if args.stage == "discovery":
        print(json.dumps(run_discovery(), ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
