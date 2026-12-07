"""Compatibility facade; universe collection lives in ashare.collectors.universe."""

from ashare.collectors.universe import (
    BJ, fetch_all, main, refresh, resolve_as_of, stage_csv,
)
from ashare.universe.rules import BOARDS, FIELDS, MINIMUMS, board_for

if __name__ == "__main__":
    raise SystemExit(main())
