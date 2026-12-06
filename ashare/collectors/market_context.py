"""Sina market-context compatibility entry point.

Membership baselines and timepoint index snapshots are separate collectors.
This module contains no legacy-source adapter.
"""
from ashare.collectors.market_context_sina import (
    MarketConstituentsCollector,
    MarketContextCollector,
    MarketIndexCollector,
    main,
)

__all__ = [
    "MarketConstituentsCollector",
    "MarketContextCollector",
    "MarketIndexCollector",
    "main",
]

if __name__ == "__main__":
    raise SystemExit(main())
