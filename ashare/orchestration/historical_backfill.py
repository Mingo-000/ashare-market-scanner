"""Coordinate historical stock daily-bar backfills only.

Market-wide industry/concept membership and index snapshots are handled by
their two independent Sina collection tasks, never by this stock-history job.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from ashare.collectors.daily_backfill import backfill_stock_history
from ashare.providers.baostock import get_trade_dates
from ashare.storage.paths import diagnostics_root

BJ = timezone(timedelta(hours=8))


def run_historical_backfill(
    start_date: str,
    end_date: str,
    calendar_provider: Callable[[str, str], list[str]] = get_trade_dates,
    stock_backfill: Callable = backfill_stock_history,
    now: datetime | None = None,
    report_dir: Path | None = None,
) -> dict:
    now = now or datetime.now(BJ)
    snapshot_date = now.astimezone(BJ).date().isoformat()
    audit = {
        "created_at": now.isoformat(),
        "period": {"start": start_date, "end": end_date},
        "task": "historical_stock_daily_backfill",
        "source_policy": "BaoStock stock daily history; market-context collection is independent.",
        "existing_data_policy": "Compare coverage and required-field completeness independently; replace the existing snapshot when either metric improves, after preserving prior bytes and SHA256 and validating a staged atomic write.",
        "stock_daily": {"status": "NOT_STARTED"},
        "verdict": "IN_PROGRESS",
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
        status = audit.get("stock_daily", {}).get("status")
        audit["verdict"] = (
            "PASS" if status in ("PASS", "NO_MISSING_DATES")
            else ("PARTIAL" if status in ("PARTIAL", "INCOMPLETE") else "FAILED")
        )
    except Exception as exc:
        audit["fatal_error"] = repr(exc)
        audit["verdict"] = "FAILED"

    target_dir = Path(report_dir) if report_dir is not None else diagnostics_root() / "historical-stock-backfill"
    target_dir.mkdir(parents=True, exist_ok=True)
    run_id = os.getenv("ASHARE_RUN_ID") or os.getenv("GITHUB_RUN_ID") or "local"
    report_path = target_dir / f"{snapshot_date}_{run_id}.json"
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
        "period": audit.get("period"),
    }, ensure_ascii=False), flush=True)
    stock = audit.get("stock_daily", {})
    execution_ok = (
        audit["verdict"] in ("PASS", "PARTIAL")
        and stock.get("fetch_error_count", 0) == 0
        and stock.get("persistence_error_count", 0) == 0
        and len(stock.get("date_results", [])) > 0
        and stock.get("max_requests_observed", 0) <= 2
    )
    return 0 if execution_ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
