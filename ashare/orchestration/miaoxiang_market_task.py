"""CLI entry point for the isolated Miaoxiang board market collector."""
from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timedelta, timezone

from ashare.collectors.miaoxiang_market import run_miaoxiang_market

BJ = timezone(timedelta(hours=8))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Collect Eastmoney industry/concept board data via Miaoxiang.")
    parser.add_argument("--mode", choices=("daily", "weekend"), required=True)
    parser.add_argument("--trade-date", default=None)
    parser.add_argument(
        "--daily-call-limit", type=int,
        default=int(os.getenv("MX_DAILY_CALL_LIMIT", "50")),
    )
    args = parser.parse_args(argv)
    trade_date = args.trade_date or datetime.now(BJ).date().isoformat()
    result = run_miaoxiang_market(
        args.mode, trade_date=trade_date, daily_call_limit=args.daily_call_limit
    )
    print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
    return 0 if result.get("status") in {
        "complete", "partial", "market_complete_membership_deferred",\n        "market_incomplete_membership_deferred",
        "already_collected", "market_saved_but_board_catalog_empty",
        "skipped_membership_already_scheduled_daily",
    } else 2


if __name__ == "__main__":
    raise SystemExit(main())
