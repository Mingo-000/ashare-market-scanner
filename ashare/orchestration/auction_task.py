"""09:26 collection-only orchestration: market context plus prior-day limit-up auction data."""
from __future__ import annotations

import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from ashare.collectors.auction import main as collect_auction_data
from ashare.collectors.market_context_sina import MarketIndexCollector

BJ = timezone(timedelta(hours=8))


def run_auction_task(trade_date: str | None = None) -> dict:
    trade_date = trade_date or datetime.now(BJ).strftime("%Y-%m-%d")
    # Both are collection operations. No strategy evaluation, analysis or report.
    with ThreadPoolExecutor(max_workers=2) as pool:
        market_future = pool.submit(
            MarketIndexCollector().collect_snapshot, "0926", trade_date=trade_date
        )
        auction_future = pool.submit(collect_auction_data, trade_date=trade_date)
        market = market_future.result()
        auction = auction_future.result()
    result = {
        "trade_date": trade_date,
        "task": "09:26 market-and-auction-collection-only",
        "market_context_status": market.get("sector_daily", {}).get("status"),
        "auction_collection_status": auction.get("final_result_status"),
        "auction_pool_count": auction.get("pool_count", 0),
        "auction_signal_date": auction.get("signal_date"),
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
    return 0 if result["auction_collection_status"] in ("COMPLETE", "EMPTY_POOL") else 2


if __name__ == "__main__":
    raise SystemExit(main())
