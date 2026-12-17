"""Compatibility entry point for the BaoStock main-board historical backfill."""
from ashare.collectors.baostock_main_board_backfill import *

if __name__ == "__main__":
    outcome = run(
        os.getenv("START_DATE", START_DATE),
        os.getenv("END_DATE", END_DATE),
        os.getenv("OVERWRITE_FROM", OVERWRITE_FROM),
        workers=int(os.getenv("BAOSTOCK_BACKFILL_WORKERS", str(MAX_WORKERS))),
    )
    if outcome["status"] != "PASS":
        raise SystemExit("BaoStock main-board three-year backfill incomplete")
