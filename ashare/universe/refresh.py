"""Legacy CLI facade; the canonical universe collector lives in ashare.collectors.preparation.universe."""

from ashare.collectors.preparation.universe import (
    BJ, fetch_all, main, refresh, resolve_as_of, stage_csv,
)
from ashare.universe.rules import BOARDS, FIELDS, MINIMUMS, board_for

if __name__ == "__main__":
    raise SystemExit(main())
