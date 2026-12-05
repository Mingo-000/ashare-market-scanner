"""Collect signal-session sector context from the existing 15:30 four-board task.

This CLI does not create a schedule. It runs only when explicitly called by the
existing daily-close workflow, and refuses to label a non-current session as a
same-day membership snapshot.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone

from ashare.collectors.market_context import MarketContextCollector
from ashare.storage.paths import data_root, results_root
from ashare.storage.availability import load_authoritative_trade_calendar

BJ = timezone(timedelta(hours=8))
BOARDS = ("main_sh", "main_sz", "chinext", "star")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def common_daily_dates(root):
    board_dates = []
    for board in BOARDS:
        folder = root / "boards" / board / "daily"
        if not folder.is_dir():
            raise RuntimeError(f"Missing canonical daily folder for {board}: {folder}")
        dates = {path.stem for path in folder.glob("*.csv") if DATE_RE.fullmatch(path.stem)}
        if not dates:
            raise RuntimeError(f"No canonical daily CSV dates found for {board}")
        board_dates.append(dates)
    return sorted(set.intersection(*board_dates))


def main():
    now = datetime.now(BJ)
    today = now.date().isoformat()
    root = data_root()
    try:
        dates = common_daily_dates(root)
    except RuntimeError as exc:
        report = {
            "created_at": now.isoformat(),
            "signal_date": None,
            "common_board_date_count": 0,
            "status": "SKIPPED_INCOMPLETE_FOUR_BOARD_CALENDAR",
            "reason": str(exc),
        }
        path = results_root("market-context-daily") / "collection_status.json"
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
        return 0
    if not dates:
        report = {
            "created_at": now.isoformat(),
            "signal_date": None,
            "common_board_date_count": 0,
            "status": "SKIPPED_NO_COMMON_SESSION",
        }
        path = results_root("market-context-daily") / "collection_status.json"
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
        return 0
    report = {
        "created_at": now.isoformat(),
        "signal_date": None,
        "common_board_date_count": len(dates),
        "status": "NOT_STARTED",
    }
    try:
        calendar_dates = load_authoritative_trade_calendar(root, available_before=now)
    except ValueError as exc:
        report.update({
            "status": "SKIPPED_UNVERIFIED_TRADE_CALENDAR",
            "reason": str(exc),
        })
        path = results_root("market-context-daily") / "collection_status.json"
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
        return 0

    if not calendar_dates or calendar_dates[-1] != today:
        report.update({
            "status": "SKIPPED_NO_SAME_DAY_AUTHORITATIVE_SESSION",
            "reason": "The latest BaoStock calendar session is not today.",
            "latest_calendar_session": calendar_dates[-1] if calendar_dates else None,
        })
        path = results_root("market-context-daily") / "collection_status.json"
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
        return 0

    if today not in dates:
        report.update({
            "status": "SKIPPED_INCOMPLETE_SAME_DAY_BOARD_BARS",
            "signal_date": today,
            "reason": "At least one board has no same-day canonical daily CSV.",
        })
        path = results_root("market-context-daily") / "collection_status.json"
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
        return 0

    signal_date = today
    trade_dates = calendar_dates[-6:]
    report.update({
        "signal_date": signal_date,
        "authoritative_calendar_session_count": len(calendar_dates),
        "trade_dates_requested": trade_dates,
        "status": "NOT_STARTED",
    })
    if len(trade_dates) < 6:
        report["warning"] = "Fewer than six common sessions; five-session comparisons may remain unavailable."
    collector = MarketContextCollector()
    result = collector.collect(
        start_date=trade_dates[0],
        end_date=signal_date,
        trade_dates=trade_dates,
        now=now,
        snapshot_date=signal_date,
    )
    report.update({
        "status": "PASS" if (
            result.get("sector_master", {}).get("status") == "PASS"
            and result.get("sector_daily", {}).get("status") == "PASS"
            and result.get("sector_capital_flow", {}).get("status") == "PASS"
            and result.get("sector_membership", {}).get("status") == "PASS"
        ) else "PARTIAL",
        "sector_master": result.get("sector_master"),
        "sector_daily": result.get("sector_daily"),
        "sector_capital_flow": result.get("sector_capital_flow"),
        "sector_membership": result.get("sector_membership"),
        "source_audit_path": result.get("report_path"),
    })
    path = results_root("market-context-daily") / "collection_status.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
