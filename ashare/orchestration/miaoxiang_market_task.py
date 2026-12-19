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
    parser.add_argument("--mode", choices=("daily", "weekend"), default="daily")
    parser.add_argument("--stage", choices=("all", "constituents", "market"), default="all")
    parser.add_argument("--trade-date", default=None)
    parser.add_argument(
        "--daily-call-limit", type=int,
        default=int(os.getenv("MX_DAILY_CALL_LIMIT", "500")),
    )
    args = parser.parse_args(argv)
    trade_date = args.trade_date or datetime.now(BJ).date().isoformat()
    result = run_miaoxiang_market(
        args.mode, stage=args.stage, trade_date=trade_date, daily_call_limit=args.daily_call_limit
    )
    print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
    return 0 if result.get("status") in {
        "complete", "constituents_complete_market_skipped", "membership_not_complete_market_skipped", "market_skipped_weekend",
        "membership_partial_market_deferred",
        "memberships_complete_market_deferred", "market_partial",
    } else 2


if __name__ == "__main__":
    raise SystemExit(main())
