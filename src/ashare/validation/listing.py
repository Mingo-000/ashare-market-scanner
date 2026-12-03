"""Listing-date sentinel handling."""

from ashare.constants import PRE_LISTING


def is_pre_listing(value: object) -> bool:
    """Return True only for the explicit pre-listing sentinel."""
    return value == PRE_LISTING or value == str(PRE_LISTING)


def usable_market_value(value: object) -> bool:
    """Reject pre-listing and absent values before feature/backtest calculations."""
    return value is not None and str(value).strip() != "" and not is_pre_listing(value)


def build_pre_listing_placeholder(date: str, code: str, name: str) -> dict:
    """Build an explicit -1 row; callers must only use it before listing date."""
    return {
        "date": date, "code": code, "name": name,
        "open": PRE_LISTING, "high": PRE_LISTING, "low": PRE_LISTING,
        "close": PRE_LISTING, "volume": PRE_LISTING, "amount": PRE_LISTING,
        "tradestatus": PRE_LISTING, "row_status": "pre_listing",
        "source": "listing_calendar",
    }
