"""14:40 collection-only task; persists a run-scoped immutable manifest."""
from __future__ import annotations
import hashlib
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from ashare.collectors.afternoon_1440 import collect_board
from ashare.reporting.files import write_json_report
from ashare.storage.paths import data_root
from ashare.analysis.data_access.intraday_snapshots import collection_manifest_path

BJ = timezone(timedelta(hours=8))
BOARDS = ("main_sh", "main_sz", "chinext", "star")
TARGET_TIME = os.getenv("TARGET_TIME", "14:40").strip()

def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def main(trade_date: str | None = None) -> int:
    trade_date = trade_date or os.getenv("TRADE_DATE") or datetime.now(BJ).date().isoformat()
    run_id = os.getenv("ASHARE_RUN_ID") or os.getenv("GITHUB_RUN_ID")
    if not run_id:
        raise RuntimeError("ASHARE_RUN_ID or GITHUB_RUN_ID is required to freeze 14:40 collection inputs")
    root = data_root()
    started = datetime.now(BJ)
    results = []
    for board in BOARDS:
        try:
            result = collect_board(board, trade_date, target_time=TARGET_TIME, max_workers=12)
            artifact = Path(result["collection_file"]).resolve()
            relative = artifact.relative_to(root.resolve()).as_posix()
            universe = len(result["stocks"])
            valid = int(result["valid_target_bars"])
            errors = list(result.get("errors") or [])
            status = "PASS" if universe > 0 and valid == universe and not errors else "FAILED"
            results.append({
                "board": board, "status": status, "universe_count": universe,
                "valid_target_bars": valid, "missing_target_bars": max(universe-valid, 0),
                "missing_target_codes": list(result.get("missing_target_codes") or []),
                "target_bar_retry_attempts": dict(result.get("target_bar_retry_attempts") or {}),
                "coverage": round(valid/max(universe, 1), 4),
                "raw_5m_rows": int(result.get("raw_rows", 0)),
                "parsed_5m_rows": int(result.get("parsed_rows", 0)),
                "bad_5m_rows": int(result.get("bad_rows", 0)),
                "request_errors": len(errors), "errors_sample": errors[:10],
                "collection_file": relative, "sha256": _sha256(artifact),
                "collected_at_bj": datetime.now(BJ).isoformat(timespec="seconds"),
                "elapsed_seconds": result.get("elapsed_seconds"),
            })
        except Exception as exc:
            results.append({
                "board": board, "status": "FAILED", "universe_count": 0,
                "valid_target_bars": 0, "missing_target_bars": 0, "coverage": 0.0,
                "request_errors": 0, "errors_sample": [repr(exc)[:500]],
                "collection_file": None, "sha256": None,
                "collected_at_bj": datetime.now(BJ).isoformat(timespec="seconds"),
            })
    overall = "PASS" if all(item["status"] == "PASS" for item in results) else "INCOMPLETE"
    manifest = {
        "schema_version": "ashare_intraday_collection_manifest_v1",
        "trade_date": trade_date, "run_id": str(run_id), "target_time": TARGET_TIME,
        "snapshot_version": TARGET_TIME.replace(":", ""),
        "target_interval": f"{(datetime.strptime(TARGET_TIME, '%H:%M') - timedelta(minutes=5)).strftime('%H:%M')}-{TARGET_TIME}", "source": "tencent_native_5m_kline",
        "code_sha": os.getenv("GITHUB_SHA", ""), "status": overall,
        "started_at_bj": started.isoformat(timespec="seconds"),
        "completed_at_bj": datetime.now(BJ).isoformat(timespec="seconds"),
        "boards": results,
    }
    manifest_path = collection_manifest_path(trade_date, str(run_id), root)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    write_json_report(manifest_path, manifest)
    print(json.dumps({"status": overall, "trade_date": trade_date, "target_time": TARGET_TIME,
                      "run_id": run_id, "manifest_file": str(manifest_path), "boards": results},
                     ensure_ascii=False, indent=2), flush=True)
    # An INCOMPLETE manifest is retained for diagnosis; analysis consumes it
    # and blocks formal delivery instead of silently collecting again.
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
