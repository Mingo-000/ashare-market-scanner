"""Single command-line entry point for all scheduled business tasks."""
from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timedelta, timezone


BJ = timezone(timedelta(hours=8))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run a task through the unified orchestration layer.")
    parser.add_argument("--task", required=True, choices=(
        "universe-refresh", "daily-board", "market-context-0926", "market-context-0945", "market-context-1030", "market-context-1045", "market-context-1110", "market-context-1420", "market-context-1440",
        "market-context-1530", "market-constituents-baseline",
        "market-constituents-weekly", "auction-pool", "auction",
        "market-kline-1440", "historical-backfill", "afternoon-1440", "daily-close-analysis", "auction-analysis",
        "opening-0945", "opening-0945-analysis", "tencent-main-board-backfill",
    ))
    parser.add_argument("--trade-date", default=None)
    parser.add_argument("--board", default=None, choices=("main_sh", "main_sz", "chinext", "star"))
    parser.add_argument("--board-selection", default=None, help="ALL or comma-separated SH,SZ,CY,STAR")
    args = parser.parse_args(argv)
    raw_trade_date = args.trade_date or os.getenv("TRADE_DATE")
    if raw_trade_date:
        from ashare.orchestration.collection_task import normalize_trade_date
        args.trade_date = normalize_trade_date(raw_trade_date)
        os.environ["TRADE_DATE"] = args.trade_date
    if args.board:
        os.environ["BOARD"] = args.board
    if args.board_selection is not None:
        os.environ["BOARD_SELECTION"] = args.board_selection

    if args.task == "auction-pool":
        from ashare.collectors.preparation.auction_pool import build_prior_limit_up_pool_snapshot
        trade_date = args.trade_date or os.getenv("TRADE_DATE", "").strip()
        if not trade_date:
            from ashare.storage.paths import universe_data_root
            manifest_path = universe_data_root() / "universe" / "current_manifest.json"
            if not manifest_path.is_file():
                raise SystemExit("TRADE_DATE is unset and current universe manifest is unavailable")
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            trade_date = str(manifest.get("as_of_date") or "")
            if not trade_date:
                raise SystemExit("Current universe manifest has no as_of_date")
        result = build_prior_limit_up_pool_snapshot(trade_date)
        print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
        return 0 if result.get("status") in ("PASS", "ALREADY_EXISTS") else 2

    if args.task == "market-kline-1440":
        from ashare.orchestration.market_kline_task import main as task_main
        return task_main(args.trade_date)

    if args.task == "auction-analysis":
        from ashare.orchestration.auction_analysis_task import main as task_main
        return task_main(["--trade-date", args.trade_date] if args.trade_date else [])

    if args.task == "opening-0945":
        from ashare.orchestration.opening_0945_task import main as task_main
        return task_main(["--trade-date", args.trade_date] if args.trade_date else [])

    if args.task == "opening-0945-analysis":
        from ashare.orchestration.opening_0945_analysis_task import main as task_main
        return task_main(["--trade-date", args.trade_date] if args.trade_date else [])

    if args.task == "afternoon-1440":
        from ashare.orchestration.afternoon_1440_task import main as task_main
        return task_main()

    if args.task == "daily-close-analysis":
        if not os.environ.get("TRADE_DATE"):
            os.environ["TRADE_DATE"] = datetime.now(BJ).strftime("%Y-%m-%d")
        from ashare.orchestration.daily_close_task import main as task_main
        task_main()
        return 0

    if args.task == "auction":
        from ashare.orchestration.auction_task import run_auction_task
        result = run_auction_task(args.trade_date)
        # Continue to analysis for PARTIAL collection/context states so the
        # analysis manifest can preserve exact missing-source diagnostics.
        return 0 if result.get("auction_collection_status") in ("COMPLETE", "PARTIAL", "EMPTY_POOL") else 2

    if args.task == "universe-refresh":
        from ashare.collectors.preparation.universe import main as refresh_main
        return refresh_main()

    if args.task in (
        "market-context-0926", "market-context-0945", "market-context-1030", "market-context-1045", "market-context-1110", "market-context-1440", "market-context-1530",
        "market-constituents-baseline", "market-constituents-weekly", "daily-board",
    ):
        from ashare.orchestration.collection_task import main as task_main
        return task_main(args.task)

    if args.task == "historical-backfill":
        from ashare.orchestration.historical_backfill import main as task_main
        return task_main()

    if args.task == "tencent-main-board-backfill":
        from ashare.collectors.tencent_main_board_backfill import run
        result = run()
        print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
        return 0 if result.get("status") == "PASS" else 2

    raise SystemExit(f"Unsupported task: {args.task}")


if __name__ == "__main__":
    raise SystemExit(main())
