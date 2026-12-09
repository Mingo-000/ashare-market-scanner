"""Validated read-only access to immutable 14:40 K-line collection snapshots."""
from __future__ import annotations
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any
from ashare.storage.paths import data_root
from ashare.collectors.trading_status import fetch_trading_statuses

BOARDS = ("main_sh", "main_sz", "chinext", "star")

def collection_manifest_path(
    trade_date: str, run_id: str, root: Path | None = None,
    run_attempt: str | None = None,
) -> Path:
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(trade_date)):
        raise ValueError(f"Invalid trade_date: {trade_date!r}")
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,120}", str(run_id)):
        raise ValueError(f"Invalid collection run_id: {run_id!r}")
    attempt = str(run_attempt or __import__("os").getenv("ASHARE_RUN_ATTEMPT")
                  or __import__("os").getenv("GITHUB_RUN_ATTEMPT") or "1")
    if not attempt.isdigit() or int(attempt) < 1:
        raise ValueError(f"Invalid collection run_attempt: {attempt!r}")
    base = Path(root) if root is not None else data_root()
    return base / "market_snapshots" / "intraday_1440" / trade_date / f"{run_id}-attempt-{attempt}.json"

def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def load_intraday_collection_manifest(trade_date: str, run_id: str, target_time: str | None = None, root: Path | None = None):
    base = Path(root) if root is not None else data_root()
    path = collection_manifest_path(trade_date, run_id, base)
    if not path.is_file():
        raise FileNotFoundError(f"14:40 collection manifest is missing: {path}")
    manifest = json.loads(path.read_text(encoding="utf-8"))
    expected = {"schema_version": "ashare_intraday_collection_manifest_v1",
                "trade_date": trade_date, "run_id": run_id}
    if target_time is not None:
        expected["target_time"] = target_time
    for key, value in expected.items():
        if manifest.get(key) != value:
            raise ValueError(f"Collection manifest {key} mismatch: {manifest.get(key)!r} != {value!r}")
    if not manifest.get("target_time"):
        raise ValueError("Collection manifest is missing collection-owned target_time")
    return manifest, path

def load_intraday_board_snapshot(board: str, trade_date: str, run_id: str, target_time: str | None = None, root: Path | None = None) -> dict[str, Any]:
    if board not in BOARDS:
        raise ValueError(f"Unsupported board: {board!r}")
    base = Path(root) if root is not None else data_root()
    manifest, manifest_path = load_intraday_collection_manifest(trade_date, run_id, target_time, base)
    target_time = str(manifest["target_time"])
    snapshot_version = str(manifest.get("snapshot_version") or target_time.replace(":", ""))
    selected_boards = tuple(manifest.get("selected_boards") or (item.get("board") for item in manifest.get("boards", [])))
    if board not in selected_boards:
        raise ValueError(f"Board {board} was not selected for this run")
    entry = next((item for item in manifest.get("boards", []) if item.get("board") == board), None)
    if entry is None:
        raise FileNotFoundError(f"Selected board {board} is absent from collection manifest {manifest_path}")
    relative = entry.get("collection_file")
    if not relative:
        raise FileNotFoundError(f"Board {board} has no persisted collection file")
    artifact = (base / relative).resolve()
    base_resolved = base.resolve()
    if artifact != base_resolved and base_resolved not in artifact.parents:
        raise ValueError("Collection artifact path escapes the canonical data root")
    if not artifact.is_file():
        raise FileNotFoundError(f"Persisted {board} collection file is missing: {artifact}")
    actual_hash = _sha256(artifact)
    if actual_hash != entry.get("sha256"):
        raise ValueError(f"Persisted {board} collection SHA256 mismatch")
    payload = json.loads(artifact.read_text(encoding="utf-8"))
    for key, value in (("board", board), ("trade_date", trade_date), ("target_time", target_time),
                       ("target_interval", manifest.get("target_interval"))):
        if payload.get(key) != value:
            raise ValueError(f"Persisted {board} collection {key} mismatch")
    stocks = list(payload.get("universe") or [item.get("stock") or {} for item in payload.get("stocks", [])])
    results = []
    for item in payload.get("stocks", []):
        stock = item.get("stock") or {}
        bars = []
        for bar in item.get("bars", []):
            normalized = dict(bar)
            normalized["dt"] = datetime.fromisoformat(str(bar["dt"]))
            bars.append(normalized)
        stats = dict(item.get("parse_stats") or {})
        stats["session_summary"] = dict(item.get("session_summary") or {})
        results.append((stock, bars, stats))
    if len(stocks) != int(payload.get("universe_count", -1)):
        raise ValueError(f"Persisted {board} collection universe count mismatch")
    raw_failures = list(payload.get("failures") or payload.get("request_errors") or [])
    suspended = list(payload.get("suspended") or [])
    if "suspended" not in payload:
        legacy_missing = [
            item for item in raw_failures
            if "target_bar_missing" in str(item.get("error", "")).lower()
            and item.get("data_status") != "REQUEST_FAILED"
        ]
        legacy_status = fetch_trading_statuses([item.get("code", "") for item in legacy_missing], trade_date) if legacy_missing else {}
        for item in legacy_missing:
            lookup = legacy_status.get(str(item.get("code", "")).zfill(6), {})
            item["status_lookup"] = lookup
            item["tradestatus"] = lookup.get("tradestatus")
            if lookup.get("status") == "SUSPENDED":
                suspended.append({**item, "data_status": "SUSPENDED", "status_source": lookup.get("source", "baostock")})
    suspended_codes = {str(item.get("code", "")) for item in suspended}
    for item in raw_failures:
        if item.get("data_status") == "SUSPENDED":
            suspended_codes.add(str(item.get("code", "")))
    errors = [item for item in raw_failures if str(item.get("code", "")) not in suspended_codes]
    failed_codes = {str(item.get("code", "")) for item in errors}
    verified_results = []
    for stock, bars, stats in results:
        code = str(stock.get("code", ""))
        target_count = sum(1 for bar in bars if bar["dt"].strftime("%Y-%m-%d %H:%M") == f"{trade_date} {target_time}")
        if target_count == 1 and code not in failed_codes:
            verified_results.append((stock, bars, stats))
        elif code not in failed_codes:
            errors.append({"code":code,"name":stock.get("name",""),"board":board,
                "failure_stage":"collection","error":"target_bar_missing_or_duplicated_in_snapshot"})
            failed_codes.add(code)
    results = verified_results
    seen_codes = {str(stock.get("code", "")) for stock, _, _ in results} | failed_codes | suspended_codes
    for stock in stocks:
        code = str(stock.get("code", ""))
        if code and code not in seen_codes:
            errors.append({"code":code,"name":stock.get("name",""),"board":board,
                "failure_stage":"collection","error":"stock_missing_from_collection_payload"})
            seen_codes.add(code)
    valid = len(results)
    universe = len(stocks)
    suspended_count = len(suspended_codes)
    coverage = valid / max(universe, 1)
    accounted_coverage = (valid + suspended_count) / max(universe, 1)
    tradable_universe = universe - suspended_count
    tradable_coverage = valid / tradable_universe if tradable_universe > 0 else None
    failed_count = len(errors)
    request_error_count = sum(item.get("data_status") == "REQUEST_FAILED" for item in errors)
    missing_target_bar_count = sum(item.get("data_status") in {"MISSING_TARGET_BAR", "UNKNOWN_STATUS_MISSING_BAR"} for item in errors)
    status = "PASS" if universe > 0 and valid + suspended_count == universe and failed_count == 0 else ("PARTIAL" if valid + suspended_count > 0 else "FAILED")
    return {
        "stocks": stocks, "results": results, "errors": errors, "failures": errors,
        "suspended": suspended, "suspended_count": suspended_count, "suspended_codes": sorted(suspended_codes),
        "failed_count": failed_count, "request_error_count": request_error_count,
        "missing_target_bar_count": missing_target_bar_count,
        "valid_target_bars": valid, "raw_rows": int(payload.get("raw_rows", 0)),
        "parsed_rows": int(payload.get("parsed_rows", 0)), "bad_rows": int(payload.get("bad_rows", 0)),
        "collection_file": str(artifact), "collection_sha256": actual_hash,
        "collection_manifest_file": str(manifest_path),
        "collection_manifest_status": manifest.get("status"),
        "collected_at_bj": entry.get("collected_at_bj") or payload.get("collected_at"),
        "universe_count": universe, "coverage": round(coverage, 6),
        "accounted_coverage": round(accounted_coverage, 6),
        "tradable_coverage": round(tradable_coverage, 6) if tradable_coverage is not None else None,
        "status": status, "collection_run_id": run_id, "target_time": target_time,
        "target_interval": manifest.get("target_interval"), "snapshot_version": snapshot_version,
    }
