"""Single command-line entry point for all scheduled business tasks."""
from __future__ import annotations

import argparse
import json
import os


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run a task through the unified orchestration layer.")
    parser.add_argument("--task", required=True, choices=(
        "afternoon-1440", "daily-close", "market-context-0926",
        "market-context-1440", "market-context-1530",
        "market-context-members-weekly", "market-constituents-baseline",
        "market-constituents-weekly", "daily-board", "auction",
        "historical-backfill",
    ))
    parser.add_argument("--trade-date", default=None)
    parser.add_argument("--board", default=None, choices=("main_sh", "main_sz", "chinext", "star"))
    parser.add_argument("--mode", default="weekly", choices=("baseline", "weekly"))
    args = parser.parse_args(argv)
    if args.trade_date:
        os.environ["TRADE_DATE"] = args.trade_date
    if args.board:
        os.environ["BOARD"] = args.board

    if args.task == "afternoon-1440":
        from ashare.orchestration.afternoon_1440_task import main as task_main
        return task_main()
    if args.task == "daily-close":
        from ashare.orchestration.daily_close_task import main as task_main
        return task_main()
    if args.task in (
        "market-context-0926", "market-context-1440", "market-context-1530",
        "market-context-members-weekly",
        "market-constituents-baseline", "market-constituents-weekly", "daily-board",
    ):
        from ashare.orchestration.collection_task import main as task_main
        return task_main(args.task)
    if args.task == "historical-backfill":
        from ashare.orchestration.historical_backfill import main as task_main
        return task_main()

    from ashare.orchestration.auction_task import run_auction_task
    result = run_auction_task(args.trade_date, notification_enabled=False)
    print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
    return 0 if result.get("auction_collection_status") in ("COMPLETE", "EMPTY_POOL") else 2


if __name__ == "__main__":
    raise SystemExit(main())
