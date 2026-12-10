"""14:40 collection-only task; persists a run-scoped immutable manifest."""
from __future__ import annotations
import hashlib
import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from ashare.collectors.afternoon_1440 import collect_board
from ashare.reporting.files import write_json_report
from ashare.storage.paths import data_root
from ashare.analysis.data_access.intraday_snapshots import collection_manifest_path
from ashare.orchestration.board_selection import BOARD_CODES, parse_board_selection, selection_label
from ashare.orchestration.run_receipts import current_run_identity, record_collection_receipt

BJ = timezone(timedelta(hours=8))
BOARDS = BOARD_CODES
COLLECTION_TIME = os.getenv("COLLECTION_TIME", os.getenv("TARGET_TIME", "14:40")).strip()
MARKET_CONTEXT_VERSION = os.getenv("MARKET_CONTEXT_VERSION", "").strip()


def parse_collection_window(value: str) -> tuple[str, str, str]:
    raw = str(value or "14:40").strip()
    if "-" in raw:
        start_time, target_time = [item.strip() for item in raw.split("-", 1)]
    else:
        start_time = target_time = raw
    start = datetime.strptime(start_time, "%H:%M")
    end = datetime.strptime(target_time, "%H:%M")
    if start > end:
        raise ValueError("collection_time range start must be <= end")
    if start.minute % 5 or end.minute % 5:
        raise ValueError("collection_time must use 5-minute boundaries")
    if start_time == target_time:
        interval = f"{(end - timedelta(minutes=5)).strftime('%H:%M')}-{target_time}"
    else:
        interval = f"{start_time}-{target_time}"
    return start_time, target_time, interval


def validate_market_context_cutoff(target_time: str, market_version: str, collect_market: bool = True) -> None:
    """Require a run-time live snapshot identifier, independent of the stock-bar cutoff."""
    if collect_market and not re.fullmatch(r"live_\\d{12}", str(market_version or "")):
        raise ValueError(
            "14:40 market context must use the live Sina snapshot captured by this run; "
            "it is intentionally independent of the selected 5-minute stock-bar cutoff"
        )


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def main(trade_date: str | None = None) -> int:
    trade_date = trade_date or os.getenv("TRADE_DATE") or datetime.now(BJ).date().isoformat()
    identity = current_run_identity()
    run_id = identity["run_id"]
    if not run_id or run_id == "local":
        raise RuntimeError("ASHARE_RUN_ID or GITHUB_RUN_ID is required to freeze 14:40 collection inputs")
    root = data_root()
    started = datetime.now(BJ)
    selected_boards = parse_board_selection(os.getenv("BOARD_SELECTION", "ALL"))
    collection_start_time, target_time, target_interval = parse_collection_window(COLLECTION_TIME)
    collect_market = os.getenv("COLLECT_MARKET", "true").strip().lower() in {"1", "true", "yes", "on"}
    validate_market_context_cutoff(target_time, MARKET_CONTEXT_VERSION, collect_market)
    results = []
    for board in selected_boards:
        try:
            result = collect_board(board, trade_date, target_time=target_time,
                collection_start_time=collection_start_time, max_workers=12)
            artifact = Path(result["collection_file"]).resolve()
            relative = artifact.relative_to(root.resolve()).as_posix()
            universe = len(result["stocks"])
            valid = int(result["valid_target_bars"])
            errors = list(result.get("errors") or [])
            suspended = list(result.get("suspended") or [])
            failed_count = int(result.get("failed_count", len(errors))) or (1 if universe == 0 else 0)
            status = result.get("status") or ("PASS" if universe > 0 and valid + len(suspended) == universe and failed_count == 0 else ("PARTIAL" if valid + len(suspended) > 0 else "FAILED"))
            results.append({
                "board": board, "status": status, "universe_count": universe,
                "valid_target_bars": valid, "suspended_count": len(suspended),
                "suspended_codes": list(result.get("suspended_codes") or [item.get("code") for item in suspended]),
                "failed_count": failed_count, "failure_stage": "collection" if failed_count else None,
                "missing_target_bars": int(result.get("missing_target_bar_count", len(result.get("missing_target_codes") or []))),
                "missing_target_codes": list(result.get("missing_target_codes") or []),
                "target_bar_retry_attempts": dict(result.get("target_bar_retry_attempts") or {}),
                "coverage": round(float(result.get("coverage", valid/max(universe, 1))), 6),
                "accounted_coverage": result.get("accounted_coverage", round((valid+len(suspended))/max(universe,1), 6)),
                "tradable_coverage": result.get("tradable_coverage"),
                "raw_5m_rows": int(result.get("raw_rows", 0)),
                "parsed_5m_rows": int(result.get("parsed_rows", 0)),
                "bad_5m_rows": int(result.get("bad_rows", 0)),
                "request_errors": int(result.get("request_error_count", 0)),
                "request_error_count": int(result.get("request_error_count", 0)),
                "missing_target_bar_count": int(result.get("missing_target_bar_count", 0)),
                "errors_sample": errors[:10],
                "collection_file": relative, "sha256": _sha256(artifact),
                "collected_at_bj": datetime.now(BJ).isoformat(timespec="seconds"),
                "elapsed_seconds": result.get("elapsed_seconds"),
            })
        except Exception as exc:
            results.append({
                "board": board, "status": "FAILED", "universe_count": 0,
                "valid_target_bars": 0, "failed_count": 1, "failure_stage": "collection",
                "missing_target_bars": 0, "coverage": 0.0,
                "request_errors": 0, "errors_sample": [repr(exc)[:500]],
                "collection_file": None, "sha256": None,
                "collected_at_bj": datetime.now(BJ).isoformat(timespec="seconds"),
            })
    valid_boards = [item for item in results if item.get("valid_target_bars", 0) > 0]
    overall = "PASS" if results and all(item["status"] == "PASS" for item in results) else ("PARTIAL" if valid_boards else "FAILED")
    manifest = {
        "schema_version": "ashare_intraday_collection_manifest_v1",
        "trade_date": trade_date, "run_id": str(run_id),
        "run_attempt": identity["run_attempt"], "commit_sha": identity["commit_sha"],
        "target_time": target_time,
        "snapshot_version": target_time.replace(":", ""),
        "market_context_version": MARKET_CONTEXT_VERSION,
        "market_context_snapshot_mode": "live_request_time" if MARKET_CONTEXT_VERSION.startswith("live_") else "NOT_REQUESTED",
        "market_context_collected_at_bj": os.getenv("MARKET_CONTEXT_COLLECTED_AT_BJ", ""),
        "collection_start_time": collection_start_time,
        "collection_end_time": target_time,
        "target_interval": target_interval,
        "source": "tencent_native_5m_kline",
        "code_sha": identity["commit_sha"], "status": overall,
        "board_selection": selection_label(selected_boards),
        "selected_boards": list(selected_boards),
        "unselected_boards": [board for board in BOARDS if board not in selected_boards],
        "started_at_bj": started.isoformat(timespec="seconds"),
        "completed_at_bj": datetime.now(BJ).isoformat(timespec="seconds"),
        "boards": results,
    }
    manifest_path = collection_manifest_path(trade_date, str(run_id), root)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    write_json_report(manifest_path, manifest)
    record_collection_receipt(
        "afternoon_1440", trade_date, "intraday_bars", overall,
        {"snapshot_path": str(manifest_path), "target_time": target_time,
         "target_interval": target_interval, "selected_boards": list(selected_boards),
         "boards": [{"board": item.get("board"), "status": item.get("status"),
                     "valid_target_bars": item.get("valid_target_bars"),
                     "failed_count": item.get("failed_count")} for item in results]},
    )
    print(json.dumps({"status": overall, "trade_date": trade_date, "target_time": target_time,
                      "board_selection": selection_label(selected_boards), "run_id": run_id,
                      "boards": [{"board": x["board"], "status": x["status"],
                          "universe_count": x["universe_count"], "valid_target_bars": x["valid_target_bars"],
                          "failed_count": x.get("failed_count", 0), "elapsed_seconds": x.get("elapsed_seconds")}
                          for x in results]}, ensure_ascii=False, indent=2), flush=True)
    # PARTIAL manifests are frozen inputs; downstream analysis gates delivery.
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
