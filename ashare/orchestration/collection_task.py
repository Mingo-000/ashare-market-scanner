"""Independent market-data and four-board collection entry points."""
from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timedelta, timezone

BJ = timezone(timedelta(hours=8))
BOARDS = ("main_sh", "main_sz", "chinext", "star")


def main(task: str | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run one isolated collection component.")
    parser.add_argument("--board", choices=BOARDS, default=os.getenv("BOARD"))
    parser.add_argument("--trade-date", default=os.getenv("TRADE_DATE"))
    parser.add_argument("--mode", choices=("baseline", "weekly"), default="weekly")
    args, _ = parser.parse_known_args()
    trade_date = args.trade_date or datetime.now(BJ).date().isoformat()

    if task in ("market-constituents-baseline", "market-constituents-weekly"):
        from ashare.collectors.market_context_sina import MarketConstituentsCollector
        mode = "baseline" if task == "market-constituents-baseline" else "weekly"
        result = MarketConstituentsCollector().collect_members_snapshot(trade_date, mode=mode)
        print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
        return 0 if result.get("status") in (
            "PASS", "SKIPPED_ALREADY_COLLECTED", "ALREADY_INITIALIZED",
            "SKIPPED_NOT_LAST_TRADING_DAY",
        ) else 2

    if task == "market-context-members-weekly":
        # Backward-compatible task alias; the active source is now Sina.
        from ashare.collectors.market_context_sina import MarketConstituentsCollector
        result = MarketConstituentsCollector().collect_members_snapshot(
            trade_date, mode=args.mode
        )
        print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
        return 0 if result.get("status") in (
            "PASS", "SKIPPED_ALREADY_COLLECTED", "SKIPPED_NOT_LAST_TRADING_DAY",
        ) else 2

    if task in ("market-context-0926", "market-context-1440", "market-context-1530"):
        from ashare.collectors.market_context_sina import MarketIndexCollector
        version = task.rsplit("-", 1)[1]
        result = MarketIndexCollector().collect_snapshot(version, trade_date=trade_date)
        print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
        status = result.get("sector_daily", {}).get("status")
        return 0 if status in (
            "PASS", "ALREADY_COLLECTED", "SKIPPED_NOT_TRADING_DAY",
        ) else 2

    if task == "daily-board":
        if args.board not in BOARDS:
            raise SystemExit("--board must be one of: " + ", ".join(BOARDS))
        from ashare.collectors.daily import main as collect_daily_board
        result = collect_daily_board(
            args.board, as_of_date=trade_date,
            history_days=int(os.getenv("HISTORY_DAYS", "1")),
        )
        print(json.dumps({
            key: value for key, value in result.items()
            if key not in ("errors_sample", "invalid_examples")
        }, ensure_ascii=False, indent=2), flush=True)
        return 0 if result.get("verdict") == "PASS_100_PERCENT_COVERAGE" else 2

    raise SystemExit("Unsupported collection task: " + str(task))


if __name__ == "__main__":
    raise SystemExit(main())
