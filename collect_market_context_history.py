"""Compatibility CLI for the cloud-first historical backfill orchestrator.

The orchestrator owns stock daily and THS market-context backfills. This legacy
entry point contains no data-source implementation.
"""
from ashare.orchestration.historical_backfill import main


if __name__ == "__main__":
    raise SystemExit(main())
