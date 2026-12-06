"""Legacy filename retained as a compatibility CLI for stock-only history backfill.

Market-context collection is independent and uses the dedicated Sina tasks.
"""
from ashare.orchestration.historical_backfill import main


if __name__ == "__main__":
    raise SystemExit(main())
