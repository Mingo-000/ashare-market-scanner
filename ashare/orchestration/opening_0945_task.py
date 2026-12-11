"""09:45 collection-only orchestration for the frozen prior-session main-board limit-up pool."""
from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timedelta, timezone

from ashare.collectors.historical_opening_data import run_backfill
from ashare.collectors.market_context_sina import MarketIndexCollector
from ashare.orchestration.run_receipts import current_run_identity, record_collection_receipt

BJ = timezone(timedelta(hours=8))


def run_opening_0945(trade_date: str | None = None) -> dict:
    trade_date = trade_date or datetime.now(BJ).strftime("%Y-%m-%d")
    identity = current_run_identity()
    run_id = identity["run_id"]
    run_attempt = identity["run_attempt"]
    collect_market = os.getenv("COLLECT_MARKET", "false").strip().lower() in {"1", "true", "yes", "on"}

    market = {}
    market_error = None
    if collect_market:
        try:
            # Reuse the same-day 09:26 Sina snapshot; do not create board-specific market jobs.
            market = MarketIndexCollector().collect_snapshot("0945", trade_date=trade_date)
        except Exception as exc:
            market_error = f"{type(exc).__name__}: {exc}"

    market_source_status = market.get("sector_daily", {}).get("status")
    market_collection_status = (
        "NOT_REQUESTED" if not collect_market
        else ("PASS" if market_source_status in {"PASS", "AVAILABLE"} else
              "REUSED_EXISTING" if market_source_status == "ALREADY_COLLECTED" else "FAIL")
    )
    market_status = (
        "NOT_REQUESTED" if not collect_market else
        "PASS" if market_source_status in {"PASS", "AVAILABLE"} else
        "REUSED_EXISTING" if market_source_status == "ALREADY_COLLECTED" else
        "PARTIAL" if market_source_status == "PARTIAL" else "FAIL"
    )
    if collect_market:
        sector = market.get("sector_daily", {})
        record_collection_receipt(
            "opening_0945", trade_date, "market_context_0945", market_status,
            {"snapshot_path": sector.get("file"), "report_path": market.get("report_path"),
             "source_status": market_source_status, "coverage": sector.get("coverage")},
        )
    else:
        record_collection_receipt("opening_0945", trade_date, "market_context_0945", "NOT_REQUESTED", {})
    collected = run_backfill(trade_date, run_id, run_attempt)
    collection_manifest_path = os.path.join(collected["output_dir"], "manifest.json")
    try:
        collection_manifest = json.loads(open(collection_manifest_path, encoding="utf-8").read())
        collection_manifest["run_id"] = run_id
        collection_manifest["run_attempt"] = run_attempt
        collection_manifest["commit_sha"] = identity["commit_sha"]
        collection_manifest["collection_selection"] = {
            "collect_market": collect_market,
            "collect_intraday": True,
            "market_context_version": "0945" if collect_market else None,
        }
        collection_manifest["market_collection_status"] = market_collection_status
        collection_manifest["market_context_error"] = market_error
        with open(collection_manifest_path, "w", encoding="utf-8") as handle:
            json.dump(collection_manifest, handle, ensure_ascii=False, indent=2)
    except (OSError, json.JSONDecodeError) as manifest_error:
        market_error = (market_error + "; " if market_error else "") + "manifest_update_failed: " + repr(manifest_error)
    manifest_status = (
        "PASS" if int(collected["failed_stock_count"]) == 0 else
        "PARTIAL" if int(collected["complete_stock_count"]) > 0 else "FAIL"
    )
    record_collection_receipt(
        "opening_0945", trade_date, "opening_bars", manifest_status,
        {"snapshot_path": collection_manifest_path,
         "bars_path": os.path.join(collected["output_dir"], "opening_bars.csv"),
         "failures_path": os.path.join(collected["output_dir"], "failed_codes.csv"),
         "pool_count": collected["pool_count"],
         "complete_stock_count": collected["complete_stock_count"],
         "failed_stock_count": collected["failed_stock_count"]},
    )
    result = {
        "trade_date": trade_date,
        "run_id": run_id,
        "run_attempt": run_attempt,
        "commit_sha": identity["commit_sha"],
        "task": "09:45 collection-only",
        "collect_market": collect_market,
        "market_context_version": "0945" if collect_market else None,
        "market_context_status": (
            "NOT_REQUESTED" if not collect_market
            else market_source_status or ("FAILED" if market_error else "UNKNOWN")
        ),
        "market_context_error": market_error,
        "market_collection_status": market_collection_status,
        "signal_date": collected["signal_date"],
        "collection_status": (
            "PASS" if int(collected["failed_stock_count"]) == 0
            else ("PARTIAL" if int(collected["complete_stock_count"]) > 0 else "FAILED")
        ),
        "pool_count": collected["pool_count"],
        "complete_stock_count": collected["complete_stock_count"],
        "failed_stock_count": collected["failed_stock_count"],
        "saved_bar_count": collected["saved_bar_count"],
        "collection_manifest": os.path.join(collected["output_dir"], "manifest.json"),
        "output_dir": collected["output_dir"],
        "analysis": "PENDING_SEPARATE_TASK",
        "notification": "NOT_SENT_COLLECTION_ONLY",
        "archive": "NOT_HANDLED_BY_COLLECTOR",
    }
    print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
    # Partial collection is handed to the independent analysis/report task.
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Collect only the 09:45 first three 5-minute bars.")
    parser.add_argument("--trade-date", default=os.getenv("TRADE_DATE"))
    args = parser.parse_args(argv)
    run_opening_0945(args.trade_date)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
