"""Canonical board-selection parsing for the 14:40 pipeline."""
from __future__ import annotations
import os

BOARD_CODES = ("main_sh", "main_sz", "chinext", "star")
BOARD_NAMES = {"main_sh": "SH", "main_sz": "SZ", "chinext": "CY", "star": "STAR"}
CODE_TO_BOARD = {value: key for key, value in BOARD_NAMES.items()}

def parse_board_selection(value: str | None = None) -> tuple[str, ...]:
    raw = str(value if value is not None else os.getenv("BOARD_SELECTION", "ALL")).strip().upper()
    if not raw or raw == "ALL":
        return BOARD_CODES
    tokens = [item.strip() for item in raw.split(",") if item.strip()]
    if not tokens or any(item not in CODE_TO_BOARD for item in tokens):
        raise ValueError("board_selection must be ALL or a comma-separated list of SH,SZ,CY,STAR")
    selected = tuple(CODE_TO_BOARD[item] for item in tokens)
    if len(set(selected)) != len(selected):
        raise ValueError("board_selection contains duplicate boards")
    return tuple(board for board in BOARD_CODES if board in selected)

def selection_label(boards: tuple[str, ...]) -> str:
    return "ALL" if boards == BOARD_CODES else ",".join(BOARD_NAMES[item] for item in boards)
