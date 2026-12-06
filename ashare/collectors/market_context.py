"""Compatibility facade for active Sina market-context collection.

The daily membership and intraday index jobs are independent. Historical
sector backfills remain explicitly delegated to the legacy THS implementation.
"""
from ashare.collectors.market_context_sina import MarketContextCollector, main


def collect_market_context(start_date: str, end_date: str, trade_dates: list[str]) -> dict:
    from ashare.collectors.market_context_ths import collect_market_context as legacy_collect
    return legacy_collect(start_date, end_date, trade_dates)


__all__ = ["MarketContextCollector", "collect_market_context", "main"]

if __name__ == "__main__":
    raise SystemExit(main())
