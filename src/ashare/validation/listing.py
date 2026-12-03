"""Listing-date sentinel handling."""

from ashare.constants import PRE_LISTING


def is_pre_listing(value: object) -> bool:
    """Return True only for the explicit pre-listing sentinel."""
    return value == PRE_LISTING or value == str(PRE_LISTING)


def usable_market_value(value: object) -> bool:
    """Pre-listing placeholders must never enter indicators or backtests."""
    return not is_pre_listing(value)
