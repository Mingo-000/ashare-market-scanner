"""Pure board-universe classification rules shared by collectors and analysis."""

import re

BOARDS = ("main_sh", "main_sz", "chinext", "star")
MINIMUMS = {"main_sh": 1000, "main_sz": 900, "chinext": 900, "star": 400}
FIELDS = ("code", "name", "board")


def board_for(code: str) -> str | None:
    if re.fullmatch(r"sh\.60\d{4}", code):
        return "main_sh"
    if re.fullmatch(r"sh\.68\d{4}", code):
        return "star"
    if re.fullmatch(r"sz\.00\d{4}", code):
        return "main_sz"
    if re.fullmatch(r"sz\.30\d{4}", code):
        return "chinext"
    return None
