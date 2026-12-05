#!/usr/bin/env python3
"""Compatibility CLI; 15:30 business implementation lives under ashare/."""

import json
from pathlib import Path

from ashare.analysis.daily_close import evaluate_daily_close
from ashare.scanners.daily_close import (
    load_board, main, make_chart, save_csv, send_email,
)

ROOT = Path(__file__).resolve().parent
CONFIG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
PARAMS = CONFIG["params"]
BOARD_NAMES = {
    "main_sh": "沪市主板",
    "main_sz": "深市主板",
    "chinext": "创业板",
    "star": "科创板",
}


def evaluate(board, stock, hist, trade_date):
    """Keep the legacy import contract for existing offline tests/callers."""
    return evaluate_daily_close(
        board, stock, hist, trade_date, PARAMS, BOARD_NAMES
    )


if __name__ == "__main__":
    main()
