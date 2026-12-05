"""Sequential task-1 pipeline entry point; deliberately not scheduled yet.

Order: 09:26 market context snapshot -> 09:26 auction collection -> auction
analysis/report -> notification dispatcher. Notifications remain disabled
until task 1 has been independently accepted and explicitly activated.
"""
from __future__ import annotations

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ashare.collectors.auction import main as collect_auction_data
from ashare.collectors.market_context import MarketContextCollector
from ashare.notifications.auction import notify_auction_report
from ashare.reporting.files import write_json_report
from ashare.scanners.auction import run_auction_analysis
from ashare.storage.paths import results_root

BJ = timezone(timedelta(hours=8))


def run_auction_task(
    trade_date: str | None = None,
    *,
    notification_enabled: bool = False,
) -> dict:
    trade_date = trade_date or datetime.now(BJ).strftime("%Y-%m-%d")
    # The time-sensitive auction source and market context are independent;
    # collect them concurrently, then analyze only after both collectors finish.
    with ThreadPoolExecutor(max_workers=2) as pool:
        market_future = pool.submit(
            MarketContextCollector().collect_snapshot,
            "0926",
            trade_date=trade_date,
        )
        auction_future = pool.submit(
            collect_auction_data,
            trade_date=trade_date,
        )
        market_context = market_future.result()
        collection = auction_future.result()
    analysis = run_auction_analysis(trade_date)
    notification_status = notify_auction_report(
        analysis, enabled=notification_enabled
    )
    analysis["notification_status"] = notification_status
    report_path = Path(analysis["json_report"])
    write_json_report(report_path, analysis)

    task_report = {
        "trade_date": trade_date,
        "market_context_version": "0926",
        "market_context_status": market_context.get("sector_daily", {}).get("status"),
        "auction_collection_status": collection.get("final_result_status"),
        "auction_pool_count": collection.get("pool_count", 0),
        "analysis_report": str(report_path),
        "notification_status": notification_status,
        "task1_activation": "PAUSED",
        "strategy_rules_status": analysis.get("strategy_rules_status"),
        "score_status": analysis.get("score_status", "NOT_CONFIGURED"),
    }
    output_dir = results_root("auction-task")
    write_json_report(output_dir / "auction_task_report.json", task_report)
    return task_report


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the paused 09:26 auction task pipeline.")
    parser.add_argument("--trade-date", default=None)
    args = parser.parse_args()
    result = run_auction_task(args.trade_date, notification_enabled=False)
    print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
    return 0 if result["auction_collection_status"] in ("COMPLETE", "EMPTY_POOL") else 2


if __name__ == "__main__":
    raise SystemExit(main())
