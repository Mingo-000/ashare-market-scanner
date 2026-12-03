"""Pure stock-universe helpers extracted from legacy fetch_board_history.py.

These helpers are a parallel refactor surface only. The legacy entrypoint is
not wired to them until fixed-sample regression and explicit acceptance.
"""

import re


VALID_BOARDS = ("main_sh", "main_sz", "star", "chinext")
BOARD_MINIMUMS = {"main_sh": 1000, "main_sz": 900, "star": 400, "chinext": 900}


def board_for_code(code: str):
    """Return the legacy board mapping for a BaoStock-prefixed stock code."""
    if re.fullmatch(r"sh\.(60|68)\d{4}", code):
        return "star" if code.startswith("sh.68") else "main_sh"
    if re.fullmatch(r"sz\.00\d{4}", code):
        return "main_sz"
    if re.fullmatch(r"sz\.30\d{4}", code):
        return "chinext"
    return None


def is_eligible_stock(code: str, name: str, trade_status: str, target_board: str) -> bool:
    """Apply the legacy active-stock, ST/delisting-name and board filters."""
    mapped_board = board_for_code(code)
    return (
        mapped_board == target_board
        and trade_status == "1"
        and "ST" not in name.upper()
        and "退" not in name
    )


def build_eligible_universe(rows, target_board: str):
    """Build the legacy sorted stock metadata list and board-count dictionary.

    Like the original stock_meta dictionary, duplicate codes overwrite earlier
    rows; output is sorted by code after filtering.
    """
    stock_meta = {}
    for row in rows:
        code = row.get("code", "")
        name = row.get("code_name", "")
        mapped_board = board_for_code(code)
        if (
            mapped_board == target_board
            and row.get("tradeStatus") == "1"
            and "ST" not in name.upper()
            and "退" not in name
        ):
            stock_meta[code] = {"code": code, "name": name, "board": mapped_board}

    universe = sorted(stock_meta.values(), key=lambda item: item["code"])
    counts = {
        board: sum(1 for item in universe if item["board"] == board)
        for board in ("main_sh", "star", "main_sz", "chinext")
    }
    return universe, counts


def validate_minimum_universe(target_board: str, count: int) -> None:
    """Raise the exact legacy small-universe error when the gate is not met."""
    if count < BOARD_MINIMUMS[target_board]:
        raise RuntimeError(
            "Eligible " + target_board + " universe unexpectedly small: " + str(count)
            + " (minimum " + str(BOARD_MINIMUMS[target_board]) + ")"
        )
