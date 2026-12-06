"""Independent 15:30 collection entry points for the unified orchestration layer."""
from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timedelta, timezone


BJ = timezone(timedelta(hours=8))
BOARDS = ("main_sh", "main_sz", "chinext", "star")


def main(task: str | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run one isolated 15:30 collection component.")
    parser.add_argument("--board", choices=BOARDS, default=os.getenv("BOARD"))
    parser.add_argument("--trade-date", default=os.getenv("TRADE_DATE"))
    args, _ = parser.parse_known_args()
    trade_date = args.trade_date or datetime.now(BJ).date().isoformat()

    if task == "market-context-members-weekly":
        from ashare.collectors.market_context import MarketContextCollector
        result = MarketContextCollector().collect_members_snapshot(trade_date=trade_date)
        print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
        return 0 if result.get("status") in ("PASS", "SKIPPED_ALREADY_COLLECTED_THIS_WEEK", "PARTIAL_USING_PREVIOUS_SNAPSHOT") else 2

    if task == "market-context-1530":
        from ashare.collectors.market_context import MarketContextCollector
        result = MarketContextCollector().collect_snapshot("1530", trade_date=trade_date)
        print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
        daily_ok = result.get("sector_daily", {}).get("status") == "PASS"
        membership = result.get("sector_membership", {})
        members_ok = (
            bool(membership.get("current_snapshot_rows"))
            and not membership.get("current_snapshot_errors")
            and membership.get("sectors_missing", 0) == 0
        )
        return 0 if daily_ok and members_ok else 2

    if task == "daily-board":
        if args.board not in BOARDS:
            raise SystemExit("--board must be one of: " + ", ".join(BOARDS))
        from ashare.collectors.daily import main as collect_daily_board
        result = collect_daily_board(
            args.board,
            as_of_date=trade_date,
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
