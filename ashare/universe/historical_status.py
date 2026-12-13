"""Strict historical listing/trading-state classification for daily-bar coverage."""
from __future__ import annotations

from datetime import date
from typing import Mapping

NORMAL = "NORMAL"
SUSPENDED = "SUSPENDED"
NOT_LISTED = "NOT_LISTED"
DELISTED = "DELISTED"
UNKNOWN = "UNKNOWN"


def _iso(value: str | None) -> date | None:
    value = (value or "").strip()
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def classify_historical_status(
    trade_date: str,
    basic: Mapping[str, str] | None,
    daily_universe_row: Mapping[str, str] | None,
) -> str:
    """Classify one security/date without inferring status from an absent bar.

    Missing/malformed metadata or unknown tradeStatus is UNKNOWN and must remain
    in the audit failure set. The caller must validate API result field schemas.
    """
    day = _iso(trade_date)
    if day is None or basic is None:
        return UNKNOWN

    ipo = _iso(basic.get("ipoDate"))
    out = _iso(basic.get("outDate"))
    listing_status = (basic.get("status") or "").strip()
    if ipo is None or not (basic.get("code_name") or "").strip() or listing_status not in {"0", "1"}:
        return UNKNOWN
    if listing_status == "0" and out is None:
        return UNKNOWN
    if day < ipo:
        return NOT_LISTED
    if out is not None and day >= out:
        return DELISTED

    if daily_universe_row is None:
        return UNKNOWN

    trade_status = (daily_universe_row.get("tradeStatus") or "").strip()
    if trade_status == "1":
        return NORMAL
    if trade_status == "0":
        return SUSPENDED
    return UNKNOWN


def validate_stock_basic_fields(fields: list[str]) -> None:
    required = {"code", "code_name", "ipoDate", "outDate", "type", "status"}
    missing = sorted(required.difference(fields))
    if missing:
        raise RuntimeError("BaoStock query_stock_basic missing fields: " + ",".join(missing))


def validate_all_stock_fields(fields: list[str]) -> None:
    required = {"code", "code_name", "tradeStatus"}
    missing = sorted(required.difference(fields))
    if missing:
        raise RuntimeError("BaoStock query_all_stock missing fields: " + ",".join(missing))


def validate_daily_fields(fields: list[str]) -> None:
    required = {
        "date", "code", "open", "high", "low", "close",
        "volume", "amount", "tradestatus",
    }
    missing = sorted(required.difference(fields))
    if missing:
        raise RuntimeError("BaoStock daily query missing fields: " + ",".join(missing))
