"""09:45 collection-only orchestration for the frozen prior-session main-board limit-up pool."""
from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timedelta, timezone

from ashare.collectors.historical_opening_data import run_backfill
from ashare.collectors.market_context_sina import MarketIndexCollector

BJ = timezone(timedelta(hours=8))


def run_opening_0945(trade_date: str | None = None) -> dict:
    trade_date = trade_date or datetime.now(BJ).strftime("%Y-%m-%d")
    run_id = str(os.getenv("ASHARE_RUN_ID") or os.getenv("GITHUB_RUN_ID") or "manual")
    collect_market = os.getenv("COLLECT_MARKET", "true").strip().lower() in {"1", "true", "yes", "on"}

    market = {}
    market_error = None
    if collect_market:
        try:
            # Reuse the same-day 09:26 Sina snapshot; do not create board-specific market jobs.
            market = MarketIndexCollector().collect_snapshot("0926", trade_date=trade_date)
        except Exception as exc:
            market_error = f"{type(exc).__name__}: {exc}"

    collected = run_backfill(trade_date, run_id)
    market_source_status = market.get("sector_daily", {}).get("status")
    market_collection_status = (
        "NOT_REQUESTED" if not collect_market
        else ("PASS" if market_source_status in {"PASS", "AVAILABLE", "SKIPPED_ALREADY_COLLECTED"} else "FAIL")
    )
    collection_manifest_path = os.path.join(collected["output_dir"], "manifest.json")
    try:
        collection_manifest = json.loads(open(collection_manifest_path, encoding="utf-8").read())
        collection_manifest["collection_selection"] = {
            "collect_market": collect_market,
            "collect_intraday": True,
            "market_context_version": "0926" if collect_market else None,
        }
        collection_manifest["market_collection_status"] = market_collection_status
        collection_manifest["market_context_error"] = market_error
        with open(collection_manifest_path, "w", encoding="utf-8") as handle:
            json.dump(collection_manifest, handle, ensure_ascii=False, indent=2)
    except (OSError, json.JSONDecodeError):
        pass
    result = {
        "trade_date": trade_date,
        "run_id": run_id,
        "task": "09:45 collection-only",
        "collect_market": collect_market,
        "market_context_version": "0926" if collect_market else None,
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
