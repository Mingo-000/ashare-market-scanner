"""Point-in-time research for the three-candidate stock-selection study.

This module is research-only. It reads persisted daily bars through the shared
read-only data-access layer and never changes source data or production strategy
registries.
"""
from __future__ import annotations

import argparse
import csv
import itertools
import json
import math
import re
import uuid
from bisect import bisect_right
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd

from ashare.analysis.data_access.daily_bars import load_board_daily_bars, list_board_daily_files
from ashare.research.experiments.artifacts import write_artifact_manifest
from ashare.research.experiments.registry import finalize_experiment, start_experiment, fail_experiment
from ashare.research.runtime import fingerprint_source_files, prepare_dataset
from ashare.storage.paths import REPO_ROOT

# Research universe: Shanghai and Shenzhen main boards only.
# ChiNext and STAR are excluded from loading, features, ranks, labels, and optimization.
BOARDS = ("main_sh", "main_sz")
SOURCE_FILE = REPO_ROOT / "ashare" / "候选票与买卖记录统计.json"
FEATURES = ("ret_5d_pct", "ma20_dev_pct", "volume_ratio_5d", "close_position", "turnover_ratio_5d")
WEIGHT_VALUES = (-1, 0, 1)


def _finite(value: Any) -> float | None:
    try:
        number = float(value)
        return number if math.isfinite(number) else None
    except (TypeError, ValueError):
        return None


def _code(value: str) -> str:
    """Normalize six-digit A-share codes across persisted board-file formats."""
    value = str(value).strip()
    if value.endswith(".0"):
        value = value[:-2]
    # Cloud snapshots may store 600000, 600000.SH, SH600000 or sh.600000.
    match = re.search(r"(?<!\d)(\d{6})(?!\d)", value)
    return match.group(1) if match else ""


def _norm_name(value: str) -> str:
    return re.sub(r"\s+", "", str(value)).replace("Ａ", "A").replace("（", "(").replace("）", ")")


def parse_publish_date(value: str, year: int = 2026) -> str | None:
    match = re.search(r"(\d{1,2})/(\d{1,2})", str(value))
    if not match:
        return None
    try:
        return date(year, int(match.group(1)), int(match.group(2))).isoformat()
    except ValueError:
        return None


def _split_candidate_list(section: str) -> list[str]:
    tokens = []
    start = 0
    depth = 0
    for index, char in enumerate(section):
        if char in "（(":
            depth += 1
        elif char in "）)" and depth:
            depth -= 1
        elif char in "、,，;；" and depth == 0:
            tokens.append(section[start:index].strip())
            start = index + 1
    tokens.append(section[start:].strip())
    return [token for token in tokens if token]


def parse_candidate_tokens(value: str) -> list[dict[str, str]]:
    text = str(value or "")
    # Explicit backup sections are kept separate from the core list.
    pieces = re.split(r"[；;]\s*备选\s*[:：]?", text, maxsplit=1)
    result: list[dict[str, str]] = []
    for section_index, section in enumerate(pieces):
        for token in _split_candidate_list(section):
            code_match = re.search(r"[（(]\s*(\d{6})\s*[，,：:]?[^）)]*[）)]", token)
            code = code_match.group(1) if code_match else ""
            name = re.sub(r"[（(].*?[）)]", "", token).strip()
            name = re.sub(r"\s*备选.*$", "", name).strip()
            if name:
                result.append({"name": name, "code": code, "group": "core" if section_index == 0 else "backup", "raw": token})
    return result


def load_source_records() -> list[dict[str, Any]]:
    if not SOURCE_FILE.is_file():
        raise FileNotFoundError(f"Candidate source file is missing: {SOURCE_FILE}")
    payload = json.loads(SOURCE_FILE.read_text(encoding="utf-8"))
    if not isinstance(payload, list):
        raise ValueError("Candidate source JSON must contain a list")
    return [dict(row) for row in payload]


def load_market_data():
    frames = []
    source_files = {}
    source_audit = {}
    for board in BOARDS:
        files = list_board_daily_files(board)
        source_files[board] = files
        frame = load_board_daily_bars(board)
        if frame.empty:
            raise RuntimeError(f"No daily bars loaded for board={board}")
        frame = frame.copy()
        raw_date = frame["date"].astype(str).str.strip()
        # Numeric YYYYMMDD values must be parsed as calendar dates, not Unix
        # nanoseconds (the default interpretation of integer timestamps).
        compact_date = raw_date.str.replace(r"\.0$", "", regex=True)
        is_yyyymmdd = compact_date.str.fullmatch(r"\d{8}")
        parsed_date = pd.Series(pd.NaT, index=frame.index, dtype="datetime64[ns]")
        parsed_date.loc[is_yyyymmdd] = pd.to_datetime(
            compact_date.loc[is_yyyymmdd], format="%Y%m%d", errors="coerce"
        )
        parsed_date.loc[~is_yyyymmdd] = pd.to_datetime(
            raw_date.loc[~is_yyyymmdd], errors="coerce", format="mixed"
        )
        frame["date"] = parsed_date.dt.strftime("%Y-%m-%d")
        frame["board"] = board
        frame["code"] = frame["code"].map(_code)
        frames.append(frame)
        source_audit[board] = {
            "file_count": len(files),
            "row_count": int(len(frame)),
            "valid_date_rows": int(frame["date"].notna().sum()),
            "valid_code_rows": int(frame["code"].ne("").sum()),
            "stock_count": int(frame["code"].nunique()),
            "first_file_date": min(files),
            "last_file_date": max(files),
        }
    market = pd.concat(frames, ignore_index=True)
    market = market.dropna(subset=["date"])
    market = market[market["code"].ne("")]
    if market.empty:
        audit = {
            board: {
                "file_count": item["file_count"],
                "rows": item["row_count"],
                "valid_dates": item["valid_date_rows"],
                "valid_codes": item["valid_code_rows"],
            }
            for board, item in source_audit.items()
        }
        raise RuntimeError(
            "No usable market rows after date/code normalization; "
            f"per-board source audit={json.dumps(audit, ensure_ascii=False)}"
        )
    market = market.sort_values(["board", "code", "date"]).drop_duplicates(
        ["board", "code", "date"], keep="last"
    ).reset_index(drop=True)
    source_versions = fingerprint_source_files(source_files)
    for board in BOARDS:
        source_audit[board]["source_sha256"] = source_versions[f"daily_source_files_{board}_sha256"]
    return market, source_files, source_versions, source_audit


def _resolve_candidates(records, market, trading_dates):
    date_values = sorted(trading_dates)
    resolved = []
    issues = []
    for source_index, record in enumerate(records, start=1):
        published = parse_publish_date(record.get("发帖日期（候选日）", ""))
        if not published:
            issues.append({"source_row": source_index, "issue": "unparsed_publish_date", "raw": record.get("发帖日期（候选日）")})
            continue
        date_pos = bisect_right(date_values, published) - 1
        if date_pos < 0:
            issues.append({"source_row": source_index, "issue": "no_prior_trading_date", "published_date": published})
            continue
        signal_date = date_values[date_pos]
        # Resolve names against the latest universe snapshot available on the
        # signal date, never against later names from the full historical file.
        snapshot = market.loc[market["date"].le(signal_date)].sort_values("date").drop_duplicates(
            ["board", "code"], keep="last"
        )
        snapshot_names = {
            (row.board, row.code): str(getattr(row, "name", "") or "")
            for row in snapshot.itertuples(index=False)
        }
        name_to_codes: dict[str, set[tuple[str, str]]] = defaultdict(set)
        for key, actual_name in snapshot_names.items():
            if actual_name:
                name_to_codes[_norm_name(actual_name)].add(key)

        tokens = parse_candidate_tokens(record.get("候选票（每晚三选一）", ""))
        candidates = []
        for token in tokens:
            key = None
            code = _code(token["code"])
            if code:
                matches = [item for item in snapshot_names if item[1] == code]
                if len(matches) == 1:
                    key = matches[0]
                    actual = _norm_name(snapshot_names[key])
                    expected = _norm_name(token["name"])
                    if expected and expected not in actual and actual not in expected:
                        issues.append({"source_row": source_index, "issue": "code_name_conflict", "candidate": token, "actual_name": snapshot_names[key]})
                        key = None
                elif len(matches) > 1:
                    issues.append({"source_row": source_index, "issue": "code_ambiguous_across_boards", "candidate": token})
            else:
                matches = name_to_codes.get(_norm_name(token["name"]), set())
                if len(matches) == 1:
                    key = next(iter(matches))
                elif len(matches) > 1:
                    issues.append({"source_row": source_index, "issue": "name_ambiguous_across_boards", "candidate": token, "matches": sorted(matches)})
                else:
                    issues.append({"source_row": source_index, "issue": "candidate_not_found_in_universe", "candidate": token})
            if key:
                has_signal_bar = bool(((market["board"] == key[0]) & (market["code"] == key[1]) & (market["date"] == signal_date)).any())
                if not has_signal_bar:
                    issues.append({"source_row": source_index, "issue": "candidate_missing_signal_day_bar", "candidate": token, "signal_date": signal_date})
                candidates.append({**token, "board": key[0], "code": key[1], "resolved_name": snapshot_names[key]})
        resolved.append({
            "source_row": source_index,
            "published_date": published,
            "signal_date": signal_date,
            "candidates": candidates,
            "raw_record": record,
        })
    return resolved, issues


def _feature_row(history: pd.DataFrame, board: str, code: str, signal_date: str) -> dict[str, Any] | None:
    history = history[history["date"].le(signal_date)].sort_values("date")
    if len(history) < 21 or str(history.iloc[-1]["date"]) != signal_date:
        return None
    rows = history.tail(21).reset_index(drop=True)
    current = rows.iloc[-1]
    close = _finite(current.get("close"))
    open_price = _finite(current.get("open"))
    high = _finite(current.get("high"))
    low = _finite(current.get("low"))
    volume = _finite(current.get("volume"))
    if not all(x is not None and x > 0 for x in (close, open_price, high, low, volume)):
        return None
    closes = [_finite(x) for x in rows["close"].tolist()]
    volumes = [_finite(x) for x in rows["volume"].tolist()]
    if any(x is None or x <= 0 for x in closes[-21:]) or any(x is None or x < 0 for x in volumes[-21:]):
        return None

    def ret(period):
        base = closes[-period - 1]
        return (close / base - 1) * 100 if base else None

    ma5 = sum(closes[-5:]) / 5
    ma20 = sum(closes[-20:]) / 20
    prev_volume_mean = sum(volumes[-6:-1]) / 5
    volume_ratio = volume / prev_volume_mean if prev_volume_mean > 0 else None
    spread = high - low
    turnover = _finite(current.get("turnover_rate"))
    if turnover is None:
        turnover = _finite(current.get("turnover"))
    prior_turnovers = [_finite(x) for x in history.tail(6).iloc[:-1].get("turnover_rate", pd.Series(dtype=float)).tolist()]
    prior_turnovers = [x for x in prior_turnovers if x is not None and x > 0]
    turnover_ratio = turnover / (sum(prior_turnovers) / len(prior_turnovers)) if turnover and prior_turnovers else None
    return {
        "signal_date": signal_date, "board": board, "code": code,
        "name": str(current.get("name", "")),
        "close": close,
        "ret_1d_pct": ret(1), "ret_3d_pct": ret(3), "ret_5d_pct": ret(5),
        "ret_10d_pct": ret(10), "ret_20d_pct": ret(20),
        "ma5_dev_pct": (close / ma5 - 1) * 100,
        "ma20_dev_pct": (close / ma20 - 1) * 100,
        "volume_ratio_5d": volume_ratio,
        "close_position": (close - low) / spread if spread > 0 else 0.5,
        "upper_shadow_pct": (high - max(open_price, close)) / close * 100,
        "amplitude_pct": spread / close * 100,
        "turnover_ratio_5d": turnover_ratio,
    }


def build_cross_sections(market: pd.DataFrame, resolved):
    dates = sorted({item["signal_date"] for item in resolved})
    groups = {(board, code): group for (board, code), group in market.groupby(["board", "code"], sort=False)}
    rows = []
    for signal_date in dates:
        for (board, code), history in groups.items():
            feature = _feature_row(history, board, code, signal_date)
            if feature is not None:
                rows.append(feature)
    cross = pd.DataFrame(rows)
    if cross.empty:
        raise RuntimeError("No cross-sectional feature rows; check daily history coverage and lookback")
    for feature in FEATURES:
        cross[feature + "_pct_rank"] = cross.groupby("signal_date")[feature].rank(pct=True, method="average")
    return cross


def attach_labels(cross: pd.DataFrame, resolved):
    labels = {(item["signal_date"], candidate["board"], candidate["code"])
              for item in resolved for candidate in item["candidates"] if candidate["group"] == "core"}
    cross = cross.copy()
    cross["candidate_label"] = [
        int((row.signal_date, row.board, row.code) in labels)
        for row in cross[["signal_date", "board", "code"]].itertuples(index=False)
    ]
    return cross


def _topk_for_day(day_rows: pd.DataFrame, weights: dict[str, int], k: int = 3):
    score = pd.Series(0.0, index=day_rows.index)
    for feature, weight in weights.items():
        score = score + weight * day_rows[feature + "_pct_rank"].fillna(0.5)
    ranked = day_rows.assign(_score=score).sort_values(["_score", "code"], ascending=[False, True])
    return set(zip(ranked.head(k)["board"], ranked.head(k)["code"]))


def _evaluate_dates(cross, targets, dates, weights):
    per_date = []
    for day in dates:
        day_rows = cross[cross["signal_date"].eq(day)]
        target = targets.get(day, set())
        if day_rows.empty or not target:
            continue
        selected = _topk_for_day(day_rows, weights)
        hits = len(selected & target)
        per_date.append({
            "signal_date": day, "target_count": len(target), "top3_hits": hits,
            "recall_at_3": hits / len(target),
            "precision_at_3": hits / 3,
            "exact_match": int(hits == len(target) == 3),
        })
    if not per_date:
        return {"date_count": 0, "mean_recall_at_3": None, "mean_precision_at_3": None, "exact_match_rate": None, "daily": []}
    return {
        "date_count": len(per_date),
        "mean_recall_at_3": round(sum(x["recall_at_3"] for x in per_date) / len(per_date), 6),
        "mean_precision_at_3": round(sum(x["precision_at_3"] for x in per_date) / len(per_date), 6),
        "exact_match_rate": round(sum(x["exact_match"] for x in per_date) / len(per_date), 6),
        "daily": per_date,
    }


def optimize_weights(cross: pd.DataFrame, resolved):
    targets: dict[str, set[tuple[str, str]]] = defaultdict(set)
    for item in resolved:
        for candidate in item["candidates"]:
            if candidate["group"] == "core":
                targets[item["signal_date"]].add((candidate["board"], candidate["code"]))
    dates = sorted(day for day, target in targets.items() if target and day in set(cross["signal_date"]))
    if len(dates) < 8:
        return {"status": "INSUFFICIENT_SAMPLE", "reason": "Need at least 8 resolved signal dates for chronological train/test split", "dates": dates}
    split = max(5, int(len(dates) * 0.65))
    train_dates, test_dates = dates[:split], dates[split:]
    best = None
    for values in itertools.product(WEIGHT_VALUES, repeat=len(FEATURES)):
        if not any(values):
            continue
        weights = dict(zip(FEATURES, values))
        result = _evaluate_dates(cross, targets, train_dates, weights)
        objective = result["mean_recall_at_3"]
        key = (objective, -sum(abs(v) for v in values), tuple(-v for v in values))
        if best is None or key > best["key"]:
            best = {"key": key, "weights": weights, "train": result}
    test = _evaluate_dates(cross, targets, test_dates, best["weights"])
    return {
        "status": "COMPLETED",
        "method": "deterministic_grid_search_on_cross_sectional_percentile_ranks",
        "features": list(FEATURES), "weight_values": list(WEIGHT_VALUES),
        "train_dates": train_dates, "test_dates": test_dates,
        "selected_weights": best["weights"], "train": best["train"], "out_of_sample_test": test,
        "test_used_for_selection": False,
        "warning": "Small labelled sample; this is an exploratory ranking baseline, not a validated strategy or proof of causal selection rules.",
    }


def run(mode: str = "all") -> dict[str, Any]:
    records = load_source_records()
    market, source_files, source_versions, source_audit = load_market_data()
    trading_dates = sorted(market["date"].dropna().unique().tolist())
    resolved, issues = _resolve_candidates(records, market, trading_dates)
    prepared = prepare_dataset(
        dataset_id="three-candidate-" + uuid.uuid4().hex,
        board_records={board: market[market["board"].eq(board)].to_dict("records") for board in BOARDS},
        source_versions={**source_versions, "candidate_source_json": "repository-branch-source"},
        start_date=min(trading_dates), end_date=max(trading_dates),
        data_families=("daily_bars", "candidate_records"),
        point_in_time_policy="latest completed session not after publication date; no post-signal bars in features",
    )
    experiment = start_experiment("three-candidate-reverse-study", metadata={
        "dataset_manifest_sha256": prepared["manifest_sha256"],
        "strategy_id": "three_candidate_research_ranker",
        "strategy_version": "0.1.0",
        "parameter_version": "grid-v1",
        "parameter_sha256": "exploratory-weights-" + ",".join(FEATURES),
        "execution_model_version": "selection-only-no-trade-execution",
        "date_range": [min(trading_dates), max(trading_dates)],
        "readiness": prepared["readiness"],
        "source_audit": source_audit,
        "source_record_count": len(records),
        "resolved_signal_dates": len({x["signal_date"] for x in resolved}),
        "mode": mode,
        "board_universe": list(BOARDS),
    })
    try:
        out: Path = experiment["output_dir"]
        (out / "dataset_manifest.json").write_text(json.dumps({
            **prepared["manifest"].payload(), "sha256": prepared["manifest_sha256"],
            "readiness": prepared["readiness"], "diagnostics": prepared["diagnostics"],
            "source_audit": source_audit,
        }, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        (out / "candidate_resolution.json").write_text(json.dumps({
            "source_record_count": len(records), "resolved_record_count": len(resolved),
            "board_universe": list(BOARDS),
            "resolved": [{k: v for k, v in item.items() if k != "raw_record"} for item in resolved],
            "issues": issues,
        }, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        cross = attach_labels(build_cross_sections(market, resolved), resolved)
        cross.to_csv(out / "cross_section_features.csv", index=False, encoding="utf-8-sig")
        labelled = cross[cross["candidate_label"].eq(1)]
        labelled.to_csv(out / "candidate_features.csv", index=False, encoding="utf-8-sig")
        optimization = optimize_weights(cross, resolved) if mode in ("all", "optimize") else {"status": "SKIPPED"}
        (out / "optimization.json").write_text(json.dumps(optimization, ensure_ascii=False, indent=2), encoding="utf-8")
        summary = {
            "experiment_id": experiment["experiment_id"],
            "status": "SUCCEEDED" if prepared["readiness"]["status"] != "BLOCKED" else "BLOCKED",
            "source_record_count": len(records), "resolved_record_count": len(resolved),
            "resolved_signal_dates": len({x["signal_date"] for x in resolved}),
            "cross_section_row_count": int(len(cross)), "labelled_candidate_row_count": int(len(labelled)),
            "resolution_issue_count": len(issues), "source_audit": source_audit,
            "readiness": prepared["readiness"], "optimization": optimization,
            "scope": "candidate-selection-only; no buy/sell rules inferred or executed",
        }
        (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        write_artifact_manifest(experiment["experiment_id"], out, [
            "dataset_manifest.json", "candidate_resolution.json", "cross_section_features.csv",
            "candidate_features.csv", "optimization.json", "summary.json",
        ])
        finalize_experiment(experiment, status="SUCCEEDED" if summary["status"] == "SUCCEEDED" else "BLOCKED",
                            metrics={"resolved_signal_dates": summary["resolved_signal_dates"],
                                     "candidate_row_count": summary["labelled_candidate_row_count"],
                                     "resolution_issue_count": len(issues)})
        return summary
    except BaseException as exc:
        fail_experiment(experiment, exc)
        raise


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Run the isolated three-candidate A-share research experiment.")
    parser.add_argument("--mode", choices=("audit", "optimize", "all"), default="all")
    args = parser.parse_args(argv)
    result = run(args.mode)
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str), flush=True)
    return 0 if result.get("status") == "SUCCEEDED" else 2


if __name__ == "__main__":
    raise SystemExit(main())
