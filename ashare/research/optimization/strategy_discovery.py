"""Broad daily-bar strategy discovery across entry families and holding periods.

Research only. Signals use information available at signal-day close; labels are
forward close-to-close returns. Execution costs are applied to each round trip.
"""
from __future__ import annotations

import csv
import gzip
import json
import os
import random
import time
from collections import Counter
from pathlib import Path

import numpy as np

from ashare.research.replay.execution import ExecutionModel

DISCOVERY_VERSION = "3.1"
# Conservative event-path guardrail. This is NOT portfolio/account max drawdown.
MAX_EVENT_DRAWDOWN_PCT = 35.0
BOARDS = ("main_sh", "main_sz", "star", "chinext")
HORIZONS = (1, 2, 3, 5, 8, 10)
COST_MODEL = ExecutionModel()
FAMILIES = ("trend_pullback", "breakout", "oversold_reversal", "second_launch", "momentum", "volume_dryup_reclaim", "support_reclaim")


def load_partition(root: Path, split: str) -> dict:
    names = (
        "date", "board", "code", "bull", "close_pos", "body_pct",
        "return_1d_pct", "return_3d_pct", "return_5d_pct", "return_10d_pct",
        "return_20d_pct", "ma5_dev_pct", "ma10_dev_pct", "ma20_dev_pct",
        "ma5_gt_ma10", "ma10_gt_ma20", "volume_to_ma5", "volume_to_ma10",
        "breakout10_pct", "breakout20_pct", "rebound_from_low10_pct",
        "rebound_from_low20_pct", "volatility10_pct", "gap_pct",
        "volume_to_prev", "prior_volume_to_prev5", "recent3_volume_to_prev3",
        "open_to_close_pct", "intraday_rebound_pct", "low_vs_prev_low_pct",
        "low_vs_prior3_low_pct", "close_vs_prior5_low_pct",
    )
    cols = {name: [] for name in names}
    labels = {h: [] for h in HORIZONS}
    for board in BOARDS:
        fp = root / f"{board}.{split}.features.jsonl.gz"
        lp = root / f"{board}.{split}.labels.jsonl.gz"
        if not fp.is_file() or not lp.is_file():
            raise FileNotFoundError(fp if not fp.is_file() else lp)
        count = 0
        with gzip.open(fp, "rt", encoding="utf-8") as f, gzip.open(lp, "rt", encoding="utf-8") as l:
            for fl, ll in zip(f, l):
                event = json.loads(fl)
                label = json.loads(ll)
                if (event.get("date"), event.get("board"), event.get("code")) != (
                    label.get("date"), label.get("board"), label.get("code")
                ):
                    raise RuntimeError(f"Feature/label event alignment failure: {board}/{split}/{count}")
                feature = event.get("features") or {}
                candle = event.get("candle") or {}
                values = {
                    "date": event["date"], "board": event["board"], "code": event["code"],
                    "bull": bool(candle.get("bull")),
                    "close_pos": float(candle.get("close_pos", 0)),
                    "body_pct": float(candle.get("body_pct", 0)),
                    **{key: float(feature.get(key, float("nan"))) for key in names[6:]},
                    "ma5_gt_ma10": bool(feature.get("ma5_gt_ma10")),
                    "ma10_gt_ma20": bool(feature.get("ma10_gt_ma20")),
                }
                for key in names:
                    cols[key].append(values[key])
                forward = label.get("forward") or {}
                for h in HORIZONS:
                    value = forward.get(str(h))
                    labels[h].append(float(value) if value is not None else float("nan"))
                count += 1
            if f.readline() or l.readline():
                raise RuntimeError(f"Feature/label line-count mismatch: {board}/{split}")
    out = {}
    for key, values in cols.items():
        if key in ("date", "board", "code"):
            out[key] = np.asarray(values, dtype=object)
        elif key in ("bull", "ma5_gt_ma10", "ma10_gt_ma20"):
            out[key] = np.asarray(values, dtype=bool)
        else:
            out[key] = np.asarray(values, dtype=float)
    out["forward"] = {h: np.asarray(values, dtype=float) for h, values in labels.items()}
    return out


def candidate_pool(count: int, seed: int) -> list[dict]:
    rng = random.Random(seed)
    out, seen = [], set()
    for _ in range(count * 8):
        family = rng.choice(FAMILIES)
        cfg = {
            "family": family,
            "holding_days": rng.choice(HORIZONS),
            "close_pos_min": rng.choice([0.45, 0.55, 0.65, 0.75, 0.85]),
            "body_min_pct": rng.choice([0.2, 0.5, 1.0, 1.5, 2.5]),
            "volume_min": rng.choice([0.8, 1.0, 1.2, 1.5, 1.8, 2.2]),
            "volume_max": rng.choice([1.2, 1.5, 2.0, 3.0, 5.0]),
            "ret3_min": rng.choice([-10, -7, -5, -3, -1, 0, 1, 3]),
            "ret3_max": rng.choice([1, 3, 5, 8, 12]),
            "ret5_min": rng.choice([-15, -10, -7, -5, -2, 0, 2, 5, 8]),
            "ret10_min": rng.choice([-10, -5, 0, 3, 5, 8, 12, 18]),
            "ret20_min": rng.choice([-5, 0, 3, 5, 8, 12, 18, 25]),
            "ma20_dev_min": rng.choice([-12, -8, -5, -2, 0, 2]),
            "ma20_dev_max": rng.choice([3, 6, 10, 15, 20, 30]),
            "breakout_window": rng.choice([10, 20]),
            "breakout_min": rng.choice([-1, 0, 0.5, 1, 2, 3, 5]),
            "rebound_min": rng.choice([0, 1, 2, 3, 5, 8]),
            "volatility_max": rng.choice([2, 3, 4, 6, 8, 12]),
            "gap_max": rng.choice([2, 4, 6, 8, 10]),
            "prev_volume_min": rng.choice([1.0, 1.1, 1.25, 1.5, 1.8, 2.1]),
            "prev_volume_max": rng.choice([0.55, 0.7, 0.85, 1.0, 1.2]),
            "recent_shrink_max": rng.choice([0.55, 0.7, 0.85, 1.0, 1.15]),
            "reclaim_min": rng.choice([1, 2, 3, 4, 6, 8]),
            "support_break_max": rng.choice([-5, -3, -1, 0, 1, 2]),
            "close_support_min": rng.choice([0, 1, 2, 3, 5]),
        }
        cfg["ret3_max"] = max(cfg["ret3_max"], cfg["ret3_min"] + 1)
        cfg["ma20_dev_max"] = max(cfg["ma20_dev_max"], cfg["ma20_dev_min"] + 2)
        cfg["volume_max"] = max(cfg["volume_max"], cfg["volume_min"] + 0.2)
        key = json.dumps(cfg, sort_keys=True)
        if key not in seen:
            seen.add(key)
            out.append(cfg)
        if len(out) >= count:
            break
    if len(out) != count:
        raise RuntimeError(f"Could not construct {count} unique candidates")
    return out


def signal_mask(d: dict, cfg: dict) -> np.ndarray:
    candle_base = (
        d["bull"] & (d["close_pos"] >= cfg["close_pos_min"])
        & (d["body_pct"] >= cfg["body_min_pct"])
        & (d["volatility10_pct"] <= cfg["volatility_max"])
        & (d["gap_pct"] <= cfg["gap_max"])
    )
    volume_ma_base = (d["volume_to_ma5"] >= cfg["volume_min"]) & (d["volume_to_ma5"] <= cfg["volume_max"])
    base = candle_base & volume_ma_base
    family = cfg["family"]
    if family == "trend_pullback":
        m = base & d["ma5_gt_ma10"] & d["ma10_gt_ma20"]
        m &= (d["ma20_dev_pct"] >= cfg["ma20_dev_min"]) & (d["ma20_dev_pct"] <= cfg["ma20_dev_max"])
        m &= (d["return_3d_pct"] >= cfg["ret3_min"]) & (d["return_3d_pct"] <= cfg["ret3_max"])
        m &= d["return_10d_pct"] >= cfg["ret10_min"]
    elif family == "breakout":
        breakout_key = "breakout20_pct" if cfg["breakout_window"] == 20 else "breakout10_pct"
        m = base & (d[breakout_key] >= cfg["breakout_min"])
        m &= d["return_1d_pct"] <= cfg["gap_max"] + 2
    elif family == "oversold_reversal":
        m = base & (d["return_5d_pct"] <= -abs(cfg["ret5_min"]))
        m &= d["rebound_from_low10_pct"] >= cfg["rebound_min"]
    elif family == "volume_dryup_reclaim":
        # Shrinking turnover during pullback, followed by a relative-volume
        # expansion and intraday recovery. Do not require volume > MA5:
        # a rebound can expand versus yesterday while staying below MA5.
        m = candle_base & (d["return_5d_pct"] <= -abs(cfg["ret5_min"]))
        m &= d["prior_volume_to_prev5"] <= cfg["prev_volume_max"]
        m &= d["recent3_volume_to_prev3"] <= cfg["recent_shrink_max"]
        m &= d["volume_to_prev"] >= cfg["prev_volume_min"]
        m &= d["intraday_rebound_pct"] >= cfg["reclaim_min"]
        m &= d["open_to_close_pct"] >= 0
    elif family == "support_reclaim":
        # Allow a probe below yesterday's low when the broader 3-5 session
        # support is respected and the close reclaims that structural zone.
        m = candle_base & (d["low_vs_prev_low_pct"] >= cfg["support_break_max"])
        m &= d["low_vs_prior3_low_pct"] >= cfg["support_break_max"]
        m &= d["close_vs_prior5_low_pct"] >= cfg["close_support_min"]
        m &= d["volume_to_prev"] >= cfg["prev_volume_min"]
        m &= d["intraday_rebound_pct"] >= cfg["reclaim_min"]
    elif family == "second_launch":
        m = base & (d["return_20d_pct"] >= cfg["ret20_min"])
        m &= (d["return_3d_pct"] >= cfg["ret3_min"]) & (d["return_3d_pct"] <= cfg["ret3_max"])
        m &= d["ma10_gt_ma20"]
    else:
        m = base & d["ma5_gt_ma10"] & d["ma10_gt_ma20"]
        m &= d["return_5d_pct"] >= cfg["ret5_min"]
        m &= d["return_10d_pct"] >= cfg["ret10_min"]
    return m


def _net_returns(gross: np.ndarray) -> np.ndarray:
    # Vectorized equivalent of net_return_after_costs for a unit entry price.
    slip = COST_MODEL.slippage_bps / 10000.0
    buy = (1.0 + slip) * (1.0 + COST_MODEL.commission_rate + COST_MODEL.transfer_rate)
    sell_factor = (1.0 - slip) * (1.0 - COST_MODEL.commission_rate
                                   - COST_MODEL.transfer_rate - COST_MODEL.stamp_duty_rate)
    return ((1.0 + gross / 100.0) * sell_factor / buy - 1.0) * 100.0


def metrics(d: dict, mask: np.ndarray, horizon: int) -> dict:
    idx = np.flatnonzero(mask)
    gross = d["forward"][horizon][idx]
    valid = np.isfinite(gross)
    idx, ret = idx[valid], _net_returns(gross[valid])
    if not len(ret):
        return {"signals": 0, "trade_days": 0, "mean_net_pct": None, "median_net_pct": None,
                "win_rate_pct": None, "profit_factor": None, "event_drawdown_pct": None}
    dates = d["date"][idx]
    unique, inverse = np.unique(dates, return_inverse=True)
    daily = np.bincount(inverse, weights=ret) / np.bincount(inverse)
    nav = np.cumprod(1 + daily / 100)
    peaks = np.maximum.accumulate(np.maximum(nav, 1.0))
    dd = float(np.min((nav / peaks - 1) * 100))
    gains = float(ret[ret > 0].sum())
    losses = float(-ret[ret < 0].sum())
    return {
        "signals": int(len(ret)), "trade_days": int(len(unique)),
        "mean_net_pct": round(float(ret.mean()), 4),
        "median_net_pct": round(float(np.median(ret)), 4),
        "win_rate_pct": round(float((ret > 0).mean() * 100), 2),
        "profit_factor": round(gains / losses, 4) if losses else (99 if gains else None),
        "event_drawdown_pct": round(dd, 3),
    }


def objective(m: dict, *, validation: bool = False) -> float:
    """Conservative event-level ranking; never interpret event DD as account DD."""
    min_signals, min_days = (15, 5) if validation else (40, 12)
    median = m.get("median_net_pct")
    win_rate = m.get("win_rate_pct")
    if (m["signals"] < min_signals or m["trade_days"] < min_days
            or m["mean_net_pct"] is None or m["mean_net_pct"] <= 0
            or median is None or median <= 0
            or win_rate is None or win_rate < 50
            or (m["profit_factor"] or 0) <= 1):
        return -999.0
    event_dd = m.get("event_drawdown_pct")
    if event_dd is None or event_dd < -MAX_EVENT_DRAWDOWN_PCT:
        return -999.0
    pf = min(m["profit_factor"] or 0, 5)
    # Median and win rate prevent a small number of extreme winners from
    # dominating. The event-DD penalty is deliberately modest because this
    # statistic is based on daily mean event returns, not account NAV.
    return (m["mean_net_pct"] + 0.20 * (pf - 1)
            + 0.015 * (win_rate - 50)
            + 0.10 * median
            - 0.01 * abs(m["event_drawdown_pct"] or 0))


def optimize(root: Path, output: Path, count: int, seed: int) -> dict:
    started = time.time()
    output.mkdir(parents=True, exist_ok=True)
    train, validation = load_partition(root, "train"), load_partition(root, "validation")
    pool = candidate_pool(count, seed)
    rows = []
    for i, cfg in enumerate(pool, 1):
        mt = metrics(train, signal_mask(train, cfg), cfg["holding_days"])
        mv = metrics(validation, signal_mask(validation, cfg), cfg["holding_days"])
        rows.append({"candidate": i, "config": cfg, "train": mt, "validation": mv,
                     "train_objective": objective(mt), "validation_objective": objective(mv, validation=True)})
        if i % 500 == 0:
            print(f"strategy discovery progress {i}/{count}", flush=True)
    rows.sort(key=lambda x: (x["train_objective"], x["validation_objective"]), reverse=True)
    train_viable = [x for x in rows if x["train_objective"] > -900]
    # Count validation survivors across every train-viable candidate. The
    # selection shortlist remains capped by train rank to limit selection bias.
    validation_viable_all = [x for x in train_viable if x["validation_objective"] > -900]
    selection_universe = train_viable[:200]
    shortlist = sorted(
        [x for x in selection_universe if x["validation_objective"] > -900],
        key=lambda x: x["validation_objective"], reverse=True,
    )
    chosen = shortlist[0] if shortlist else None

    # Diagnose why candidates fail validation instead of loosening gates blindly.
    failure_counts = Counter()
    family_diagnostics = {}
    for family in FAMILIES:
        members = [x for x in train_viable if x["config"]["family"] == family]
        viable = [x for x in members if x["validation_objective"] > -900]
        best = max(members, key=lambda x: x["validation_objective"], default=None)
        family_diagnostics[family] = {
            "train_viable_candidates": len(members),
            "validation_viable_candidates": len(viable),
            "best_validation_objective": best["validation_objective"] if best else None,
            "best_validation_metrics": best["validation"] if best else None,
            "best_candidate_config": best["config"] if best else None,
        }
    for candidate in train_viable:
        m = candidate["validation"]
        if m["signals"] < 15:
            failure_counts["insufficient_signals"] += 1
        if m["trade_days"] < 5:
            failure_counts["insufficient_trade_days"] += 1
        if m["mean_net_pct"] is None or m["mean_net_pct"] <= 0:
            failure_counts["non_positive_mean_return"] += 1
        if (m["profit_factor"] or 0) <= 1:
            failure_counts["profit_factor_not_above_1"] += 1
        if m.get("median_net_pct") is None or m["median_net_pct"] <= 0:
            failure_counts["non_positive_median_return"] += 1
        if m.get("win_rate_pct") is None or m["win_rate_pct"] < 50:
            failure_counts["win_rate_below_50_pct"] += 1
        if m.get("event_drawdown_pct") is None or m["event_drawdown_pct"] < -MAX_EVENT_DRAWDOWN_PCT:
            failure_counts["event_drawdown_exceeds_guardrail"] += 1

    # Split validation chronologically into three non-overlapping subperiods.
    # These are stability diagnostics only; they do not change selection.
    validation_dates = np.asarray(sorted(set(validation["date"].tolist())), dtype=object)
    date_blocks = [x for x in np.array_split(validation_dates, 3) if len(x)]
    fold_diagnostics = []
    for candidate in train_viable:
        cfg = candidate["config"]
        fold_metrics = []
        for fold_index, block in enumerate(date_blocks, 1):
            mask = np.isin(validation["date"], block) & signal_mask(validation, cfg)
            fold_metrics.append({
                "fold": fold_index,
                "date_start": str(block[0]),
                "date_end": str(block[-1]),
                "metrics": metrics(validation, mask, cfg["holding_days"]),
            })
        fold_diagnostics.append({
            "candidate": candidate["candidate"],
            "config": cfg,
            "folds": fold_metrics,
            "positive_all_folds": all(
                item["metrics"]["signals"] >= 5
                and item["metrics"]["trade_days"] >= 2
                and item["metrics"]["mean_net_pct"] is not None
                and item["metrics"]["mean_net_pct"] > 0
                and (item["metrics"]["profit_factor"] or 0) > 1
                for item in fold_metrics
            ),
        })
    diagnostics = {
        "candidate_count": len(rows),
        "train_viable_count": len(train_viable),
        "validation_viable_count_all_train_viable": len(validation_viable_all),
        "validation_viable_count_selection_universe": len(shortlist),
        "validation_failure_reason_counts_non_exclusive": dict(failure_counts),
        "family_diagnostics": family_diagnostics,
        "top_validation_candidates": [
            {"candidate": x["candidate"], "config": x["config"],
             "train": x["train"], "validation": x["validation"],
             "train_objective": x["train_objective"],
             "validation_objective": x["validation_objective"]}
            for x in sorted(train_viable, key=lambda x: x["validation_objective"], reverse=True)[:30]
        ],
        "validation_subperiod_diagnostics_top200_train_ranked": fold_diagnostics,
        "validation_date_blocks": [
            {"fold": i, "start": str(block[0]), "end": str(block[-1]), "sessions": len(block)}
            for i, block in enumerate(date_blocks, 1)
        ],
        "selection_policy": "Top 200 by robust train objective; requires positive train/validation mean and median, win rate >=50%, PF>1, minimum sample gates, and event drawdown no worse than -35%; no OOS information used.",
        "event_drawdown_guardrail_pct": MAX_EVENT_DRAWDOWN_PCT,
        "event_drawdown_guardrail_note": "Screening guardrail only; event drawdown is not account/portfolio maximum drawdown. Portfolio NAV/DD requires a separate daily mark-to-market simulation.",
    }
    (output / "strategy_discovery_diagnostics.json").write_text(
        json.dumps(diagnostics, ensure_ascii=False, indent=2), encoding="utf-8")
    csv_path = output / "strategy_discovery_candidates.csv"
    with csv_path.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=("candidate", "config", "train", "validation",
                                                    "train_objective", "validation_objective"))
        writer.writeheader()
        for row in rows:
            writer.writerow({k: json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v
                             for k, v in row.items()})
    family_counts = Counter(x["config"]["family"] for x in shortlist)
    horizon_counts = Counter(str(x["config"]["holding_days"]) for x in shortlist)
    result = {
        "candidate_count": len(rows), "train_viable_count": len(train_viable),
        "validation_viable_count": len(validation_viable_all),
        "validation_viable_count_selection_universe": len(shortlist),
        "shortlist_family_counts": dict(family_counts),
        "shortlist_horizon_counts": dict(horizon_counts), "selected": chosen,
        "execution_cost_model": COST_MODEL.__dict__,
        "entry_convention": "signal-day-close proxy; signal uses only data available through that close",
        "limitations": [
            "Fixed holding-period event returns; overlapping positions are not merged into an account NAV.",
            "Event drawdown is a daily mean-event-return diagnostic, not portfolio maximum drawdown; a -35% screening guardrail is applied but does not guarantee account drawdown control.",
            "Daily OHLC cannot establish intraday stop/target ordering; this discovery pass uses close exits only."
        ],
        "elapsed_seconds": round(time.time() - started, 2),
    }
    (output / "strategy_discovery_selected.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"candidate_count": len(rows), "train_viable": len(train_viable),
                      "validation_viable": len(shortlist), "selected": chosen,
                      "elapsed_seconds": result["elapsed_seconds"]}, ensure_ascii=False), flush=True)
    return result


def evaluate_oos(root: Path, output: Path) -> dict:
    selected = json.loads((output / "strategy_discovery_selected.json").read_text(encoding="utf-8"))
    chosen = selected.get("selected")
    if not chosen:
        report = {"status": "NO_VALIDATION_VIABLE_CANDIDATE", "selected": None}
    else:
        oos = load_partition(root, "oos")
        cfg = chosen["config"]
        mask = signal_mask(oos, cfg)
        result = metrics(oos, mask, cfg["holding_days"])
        horizon_sensitivity = {
            str(h): metrics(oos, mask, h) for h in HORIZONS
        }
        oos_pass = (result["signals"] >= 15 and result["trade_days"] >= 5
                    and result["mean_net_pct"] is not None and result["mean_net_pct"] > 0
                    and (result["profit_factor"] or 0) > 1)
        report = {"status": "EVALUATED", "selected_config": cfg, "selected_horizon_oos": result,
                  "oos_event_screen_pass": oos_pass,
                  "same_entry_rule_horizon_sensitivity_oos": horizon_sensitivity,
                  "selection_source": "train plus validation only",
                  "execution_cost_model": COST_MODEL.__dict__,
                  "warning": "Event metrics are not account-level portfolio NAV or drawdown; horizon sensitivity is diagnostic and does not change the selected rule."}
    (output / "strategy_discovery_oos.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False), flush=True)
    return report


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", choices=("optimize", "oos"), required=True)
    parser.add_argument("--count", type=int, default=int(os.getenv("ASHARE_PARAMETER_SETS", "12000")))
    parser.add_argument("--seed", type=int, default=int(os.getenv("ASHARE_SEARCH_SEED", "20261217")))
    args = parser.parse_args()
    root = Path(os.environ["ASHARE_PREPARED_DATASET_ROOT"])
    output = Path(os.environ["ASHARE_R001_OUTPUT_ROOT"])
    if args.stage == "optimize":
        optimize(root, output, args.count, args.seed)
    else:
        evaluate_oos(root, output)
