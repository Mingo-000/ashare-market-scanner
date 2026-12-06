"""Coordinate historical stock daily and THS sector-context backfills.

This task preserves the legacy execution order but delegates each complete
business pipeline to its own collector. It is not wired to a production workflow.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from ashare.collectors.daily_backfill import backfill_stock_history
from ashare.collectors.market_context_ths import MarketContextCollector  # legacy historical backfill only
from ashare.providers.baostock import get_trade_dates
from ashare.storage.paths import diagnostics_root

BJ = timezone(timedelta(hours=8))


def run_historical_backfill(
    start_date: str,
    end_date: str,
    calendar_provider: Callable[[str, str], list[str]] = get_trade_dates,
    stock_backfill: Callable = backfill_stock_history,
    market_collector=None,
    now: datetime | None = None,
    report_dir: Path | None = None,
) -> dict:
    now = now or datetime.now(BJ)
    snapshot_date = now.date().isoformat()
    audit = {
        "created_at": now.isoformat(),
        "period": {"start": start_date, "end": end_date},
        "source_policy": "Tonghuashun (10jqka) is the industry/concept taxonomy and board-index source; sector capital flow is not collected.",
        "existing_data_policy": "Never overwrite an existing daily stock, THS sector or membership file.",
        "warnings": [],
        "sector_universe": {},
        "stock_daily": {"status": "NOT_STARTED"},
        "sector_master": {},
        "sector_daily": {},
        "sector_membership": {},
    }
    try:
        trade_dates = calendar_provider(start_date, end_date)
        if not trade_dates:
            raise RuntimeError("No trading dates returned by BaoStock calendar")
        audit["period"].update({
            "trading_sessions": len(trade_dates),
            "first_session": trade_dates[0],
            "last_session": trade_dates[-1],
        })

        stock_backfill(trade_dates, audit)
        collector = market_collector or MarketContextCollector()
        context_audit = collector.collect(start_date, end_date, trade_dates, now=now)
        for key in (
            "warnings", "sector_universe", "sector_master", "sector_daily",
            "sector_membership",
        ):
            value = context_audit.get(key)
            if key == "warnings":
                audit[key].extend(value or [])
            elif value is not None:
                audit[key] = value
        audit["market_context_report_path"] = context_audit.get("report_path")
        audit["verdict"] = (
            "PASS"
            if audit["stock_daily"].get("status") in ("PASS", "NO_MISSING_DATES")
            and audit["sector_daily"].get("status") == "PASS"
            and bool(audit["sector_membership"].get("current_snapshot_rows"))
            and not audit["sector_membership"].get("current_snapshot_errors")
            else "PARTIAL"
        )
    except Exception as exc:
        audit["fatal_error"] = repr(exc)
        audit["verdict"] = "FAILED"

    target_dir = Path(report_dir) if report_dir is not None else diagnostics_root() / "historical-backfill"
    target_dir.mkdir(parents=True, exist_ok=True)
    report_path = target_dir / f"{snapshot_date}.json"
    report_path.write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")
    audit["report_path"] = str(report_path)
    return audit


def main() -> int:
    start_date = os.getenv("START_DATE", "2026-06-01")
    end_date = os.getenv("END_DATE", "2026-12-01")
    audit = run_historical_backfill(start_date, end_date)
    print(json.dumps({
        "verdict": audit["verdict"],
        "report": audit["report_path"],
        "stock_status": audit.get("stock_daily", {}).get("status"),
        "sectors": audit.get("sector_universe", {}).get("total_sectors"),
        "sector_rows": audit.get("sector_daily", {}).get("rows_total"),
    }, ensure_ascii=False), flush=True)
    return 0 if audit["verdict"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
