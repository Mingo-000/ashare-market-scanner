"""Compatibility facade for the active THS market-context collector.

All production market-context collection now uses Tonghuashun (10jqka).
"""
from ashare.collectors.market_context_ths import (
    MarketContextCollector,
    collect_market_context,
    main,
)

__all__ = ["MarketContextCollector", "collect_market_context", "main"]

if __name__ == "__main__":
    raise SystemExit(main())
