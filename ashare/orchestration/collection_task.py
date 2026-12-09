"""Independent market-data and four-board collection entry points."""
from __future__ import annotations

import argparse
import json
import os
from datetime import date, datetime, timedelta, timezone

BJ = timezone(timedelta(hours=8))
BOARDS = ("main_sh", "main_sz", "chinext", "star")


def normalize_trade_date(value: str | None) -> str:
    """Normalize workflow dates to ISO Beijing trading dates."""
    raw = (value or "").strip()
    today = datetime.now(BJ).date()
    if not raw:
        return today.isoformat()
    try:
        parsed = date.fromisoformat(raw)
    except ValueError:
        parsed = None
        for fmt in ("%m/%d", "%m-%d"):
            try:
                short_date = datetime.strptime(raw, fmt).date()
                parsed = date(today.year, short_date.month, short_date.day)
                break
            except ValueError:
                continue
        if parsed is None:
            raise SystemExit("Invalid trade_date. Use YYYY-MM-DD, or M/D for the current year.")
    if parsed > today:
        raise SystemExit(f"Future trade_date is not allowed: {parsed.isoformat()}")
    return parsed.isoformat()


def main(task: str | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run one isolated collection component.")
    parser.add_argument("--board", choices=BOARDS, default=os.getenv("BOARD"))
    parser.add_argument("--trade-date", default=os.getenv("TRADE_DATE"))
    args, _ = parser.parse_known_args()
    trade_date = normalize_trade_date(args.trade_date)

    if task in ("market-constituents-baseline", "market-constituents-weekly"):
        from ashare.collectors.preparation.board_pool import BoardPoolCollector
        from ashare.collectors.preparation.concept_pool import ConceptPoolCollector
        mode = "baseline" if task == "market-constituents-baseline" else "weekly"
        results = {
            "industry": BoardPoolCollector().collect(trade_date, mode=mode),
            "concept": ConceptPoolCollector().collect(trade_date, mode=mode),
        }
        print(json.dumps(results, ensure_ascii=False, indent=2), flush=True)
        accepted = {"PASS", "SKIPPED_ALREADY_COLLECTED", "ALREADY_INITIALIZED", "SKIPPED_NOT_LAST_TRADING_DAY"}
        return 0 if all(item.get("status") in accepted for item in results.values()) else 2

    if task in ("market-context-0926", "market-context-1030", "market-context-1045", "market-context-1110", "market-context-1420", "market-context-1440", "market-context-1530"):
        from ashare.collectors.market_context_sina import MarketIndexCollector
        version = os.getenv("MARKET_CONTEXT_VERSION", task.rsplit("-", 1)[1]).strip()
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
