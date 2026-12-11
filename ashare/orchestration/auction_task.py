"""09:26 collection-only orchestration: market context plus prior-day limit-up auction data."""
from __future__ import annotations

import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from ashare.collectors.auction import main as collect_auction_data
from ashare.collectors.market_context_sina import MarketIndexCollector
from ashare.storage.paths import data_root
from ashare.orchestration.run_receipts import current_run_identity, record_collection_receipt

BJ = timezone(timedelta(hours=8))


def run_auction_task(trade_date: str | None = None) -> dict:
    trade_date = trade_date or datetime.now(BJ).strftime("%Y-%m-%d")
    identity = current_run_identity()
    # Collection only. Market data is optional and must never block auction rows.
    collect_market = os.getenv("COLLECT_MARKET", "false").strip().lower() in {"1", "true", "yes", "on"}
    if collect_market:
        with ThreadPoolExecutor(max_workers=2) as pool:
            market_future = pool.submit(
                MarketIndexCollector().collect_snapshot, "0926", trade_date=trade_date
            )
            auction_future = pool.submit(collect_auction_data, trade_date=trade_date)
            try:
                market = market_future.result()
                market_error = None
            except Exception as exc:
                market = {}
                market_error = f"{type(exc).__name__}: {exc}"
            try:
                auction = auction_future.result()
                auction_error = None
            except Exception as exc:
                auction = {}
                auction_error = f"{type(exc).__name__}: {exc}"
    else:
        market = {}
        market_error = None
        try:
            auction = collect_auction_data(trade_date=trade_date)
            auction_error = None
        except Exception as exc:
            auction = {}
            auction_error = f"{type(exc).__name__}: {exc}"
    market_status = (
        "NOT_REQUESTED" if not collect_market else
        "PASS" if market.get("sector_daily", {}).get("status") == "PASS" else
        "REUSED_EXISTING" if market.get("sector_daily", {}).get("status") == "ALREADY_COLLECTED" else
        "PARTIAL" if market.get("sector_daily", {}).get("status") == "PARTIAL" else "FAIL"
    )
    if collect_market:
        sector = market.get("sector_daily", {})
        record_collection_receipt(
            "auction_0926", trade_date, "market_context_0926", market_status,
            {"snapshot_path": sector.get("file"), "report_path": market.get("report_path"),
             "source_status": sector.get("status"), "coverage": sector.get("coverage")},
        )
    else:
        record_collection_receipt("auction_0926", trade_date, "market_context_0926", "NOT_REQUESTED", {})
    auction_status = (
        "PASS" if auction.get("final_result_status") in {"COMPLETE", "EMPTY_POOL"} else
        "PARTIAL" if auction.get("final_result_status") == "PARTIAL" else "FAIL"
    )
    auction_root = data_root() / "auction_daily"
    record_collection_receipt(
        "auction_0926", trade_date, "auction_data", auction_status,
        {"snapshot_path": str(auction_root / f"{trade_date}_final.csv"),
         "report_path": str(auction_root / f"{trade_date}_report.json"),
         "source_status": auction.get("final_result_status"),
         "signal_date": auction.get("signal_date"),
         "pool_count": auction.get("pool_count"),
         "accounted_coverage": auction.get("final_result_accounted_coverage_rate")},
    )
    result = {
        "trade_date": trade_date,"run_id":identity["run_id"],
        "run_attempt":identity["run_attempt"],"commit_sha":identity["commit_sha"],
        "task": "09:26 optional-market-and-auction-collection-only",
        "collect_market": collect_market,
        "market_context_status": (
            "NOT_REQUESTED" if not collect_market
            else market.get("sector_daily", {}).get("status", "FAILED" if market_error else "UNKNOWN")
        ),
        "market_context_error": market_error,
        "auction_collection_status": auction.get("final_result_status", "FAILED" if auction_error else "UNKNOWN"),
        "auction_collection_error": auction_error,
        "auction_pool_count": auction.get("pool_count", 0),
        "auction_signal_date": auction.get("signal_date"),
        "auction_suspended_count": auction.get("final_result_suspended_stock_count", 0),
        "auction_accounted_coverage": auction.get("final_result_accounted_coverage_rate"),
        "analysis": "NOT_RUN",
        "strategy_report": "NOT_GENERATED",
        "notification": "NOT_SENT",
    }
    print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
    return result


def main() -> int:
    import argparse
    parser = argparse.ArgumentParser(description="Collect 09:26 market and auction data only.")
    parser.add_argument("--trade-date", default=os.getenv("TRADE_DATE"))
    args = parser.parse_args()
    result = run_auction_task(args.trade_date)
    # Always hand off to analysis: a partial/failed collection must become a durable diagnostic report.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
