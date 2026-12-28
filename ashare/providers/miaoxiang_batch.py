"""Quota-efficient planners for Miaoxiang board market and membership data.

Only industry/concept board-level data belongs here. Individual-stock quotes
are intentionally handled by the project's other market-data providers.
The functions plan requests only; they do not make network calls.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any


MIAOXIANG_MAX_BOARDS_PER_REQUEST = 500
# Observed Skills entity resolution handles five named indices per query.
MIAOXIANG_DEFAULT_BOARDS_PER_QUERY = 5
DEFAULT_DAILY_CALL_LIMIT = 500
MIAOXIANG_MAX_DAILY_CALL_LIMIT = 500
DEFAULT_BOARD_MARKET_FIELDS = (
    "最新点位、涨跌幅、涨跌额、成交量、成交额、上涨家数、下跌家数、"
    "平盘家数、领涨股票及其涨跌幅"
)


def _board_identity(board: Mapping[str, Any]) -> tuple[str, str, str]:
    kind = str(board.get("board_type") or board.get("sector_type") or "").strip().lower()
    code = str(board.get("board_code") or board.get("sector_code") or "").strip()
    name = str(board.get("board_name") or board.get("sector_name") or "").strip()
    if kind not in {"industry", "concept"} or not code or not name:
        raise ValueError(f"Invalid board descriptor: {dict(board)!r}")
    return kind, code, name


def _unique_boards(
    boards: Sequence[Mapping[str, Any]],
    *,
    known_keys: Iterable[tuple[str, str]] = (),
) -> list[dict[str, str]]:
    known = {(str(kind).strip().lower(), str(code).strip()) for kind, code in known_keys}
    seen = set(known)
    result = []
    for board in boards:
        kind, code, name = _board_identity(board)
        key = (kind, code)
        if key in seen:
            continue
        seen.add(key)
        result.append({"board_type": kind, "board_code": code, "board_name": name})
    return result


def _chunks(rows: Sequence[dict[str, str]], batch_size: int) -> list[list[dict[str, str]]]:
    if isinstance(batch_size, bool) or not isinstance(batch_size, int):
        raise TypeError("batch_size must be an integer")
    if not 1 <= batch_size <= MIAOXIANG_MAX_BOARDS_PER_REQUEST:
        raise ValueError(
            f"batch_size must be between 1 and {MIAOXIANG_MAX_BOARDS_PER_REQUEST}"
        )
    return [list(rows[i:i + batch_size]) for i in range(0, len(rows), batch_size)]


def build_all_board_market_query() -> dict[str, Any]:
    """One request for the complete Eastmoney industry+concept board market snapshot.

    The returned board list is intended to become the persisted board universe
    used by the weekly constituent refresh, avoiding a separate catalog call.
    """
    return {
        "board_type": "mixed",
        "board_count": None,
        "board_codes": [],
        "query": (
            "请查询东方财富A股市场全部行业板块和全部概念板块的最新行情数据，"
            "尽可能一次性完整返回所有板块。每条记录必须包含板块类型、"
            "板块代码、板块名称、最新点位、涨跌幅、涨跌额、成交量、成交额、"
            "上涨家数、下跌家数、平盘家数、领涨股票及其涨跌幅。"
            "请按板块类型和板块代码返回结构化数据，不要个股行情、"
            "不要只给涨幅榜或跌幅榜，不需要投资分析。"
        ),
    }


def build_all_board_constituent_query() -> dict[str, Any]:
    """Request the full-market industry/concept directory, not a stock's affiliations."""
    return {
        "board_type": "mixed",
        "board_count": None,
        "board_codes": [],
        "query": (
            "请查询中国A股市场的全市场板块目录，分别列出全部行业板块目录和全部概念板块目录。"
            "每个目录必须逐项返回板块代码和板块名称，并明确标注板块类型为行业或概念。"
            "只查询全市场板块目录，不要查询任何证券所属的行业或概念，不要只返回单只股票的关联板块。"
            "不要成分股、不要行情、不要排行榜、不要投资分析；请按结构化表格完整返回。"
        ),
    }


def build_board_market_queries(
    boards: Sequence[Mapping[str, Any]],
    *,
    batch_size: int = MIAOXIANG_DEFAULT_BOARDS_PER_QUERY,
    fields: str = DEFAULT_BOARD_MARKET_FIELDS,
) -> list[dict[str, Any]]:
    """Build mixed industry+concept market queries in the fewest <=500-board calls."""
    if not isinstance(fields, str) or not fields.strip():
        raise ValueError("fields must be a non-empty string")
    unique = _unique_boards(boards)
    planned = []
    for batch in _chunks(unique, batch_size):
        # Skills resolves several index entities when their names are contiguous;
        # punctuation/codes in the same list were observed to resolve only the last item.
        board_list = "".join(row["board_name"] for row in batch)
        planned.append({
            "board_type": "mixed",
            "board_count": len(batch),
            "board_codes": [row["board_code"] for row in batch],
            "board_keys": [(row["board_type"], row["board_code"]) for row in batch],
            "query": (
                "请查询以下A股指数的最新行情："
                f"{board_list}。请逐一返回每个指数的结构化行情，"
                f"字段包括：{fields.strip()}。不要个股行情和投资分析。"
            ),
        })
    return planned

def build_constituent_queries(
    boards: Sequence[Mapping[str, Any]],
    *,
    known_membership_keys: Iterable[tuple[str, str]] = (),
    batch_size: int = MIAOXIANG_DEFAULT_BOARDS_PER_QUERY,
) -> list[dict[str, Any]]:
    """Build small entity-resolvable index batches, skipping cached boards."""
    unique = _unique_boards(boards, known_keys=known_membership_keys)
    planned = []
    for batch in _chunks(unique, batch_size):
        # Keep entity names contiguous to match the Skills resolver's observed
        # multi-index task expression (e.g. HS300参股期货基金重仓深成500长江三角).
        board_list = "".join(row["board_name"] for row in batch)
        planned.append({
            "board_type": "mixed",
            "board_count": len(batch),
            "board_codes": [row["board_code"] for row in batch],
            "board_keys": [(row["board_type"], row["board_code"]) for row in batch],
            "query": (
                "请查询以下A股指数的成分详情："
                f"{board_list}。请分别返回每个指数的全部当前有效成分股，"
                "字段包括证券代码和证券简称。不要行情、估值或投资分析。"
            ),
        })
    return planned

def plan_miaoxiang_daily_budget(
    *,
    boards: Sequence[Mapping[str, Any]],
    known_membership_keys: Iterable[tuple[str, str]] = (),
    daily_call_limit: int = DEFAULT_DAILY_CALL_LIMIT,
    batch_size: int = MIAOXIANG_MAX_BOARDS_PER_REQUEST,
) -> dict[str, Any]:
    """Plan a constituents-first run under a strict daily request budget."""
    if (isinstance(daily_call_limit, bool) or not isinstance(daily_call_limit, int)
            or not 1 <= daily_call_limit <= MIAOXIANG_MAX_DAILY_CALL_LIMIT):
        raise ValueError(
            f"daily_call_limit must be between 1 and {MIAOXIANG_MAX_DAILY_CALL_LIMIT}"
        )

    constituent_queries = (
        build_constituent_queries(
            boards, known_membership_keys=known_membership_keys, batch_size=batch_size
        )
        if boards else [build_all_board_constituent_query()]
    )
    market_queries = (
        build_board_market_queries(boards, batch_size=batch_size)
        if boards else [build_all_board_market_query()]
    )
    constituent_calls = len(constituent_queries)
    market_calls = len(market_queries)
    total_calls = constituent_calls + market_calls
    if total_calls <= daily_call_limit:
        schedule = "daily"
    elif constituent_calls > daily_call_limit:
        schedule = "weekend"
    else:
        schedule = "market_deferred"

    membership_days = (
        (constituent_calls + daily_call_limit - 1) // daily_call_limit
        if constituent_calls > daily_call_limit else 0
    )
    market_calls_today = min(
        market_calls, max(0, daily_call_limit - min(constituent_calls, daily_call_limit))
    )
    return {
        "constituent_queries": constituent_queries,
        "daily_market_queries": market_queries,
        "constituent_refresh_calls": constituent_calls,
        "daily_market_calls": market_calls,
        "calls_if_constituents_daily": total_calls,
        "daily_call_limit": daily_call_limit,
        "constituent_schedule": schedule,
        "weekday_calls": min(constituent_calls, daily_call_limit) + market_calls_today,
        "daily_market_fits_quota": market_calls <= max(0, daily_call_limit - constituent_calls),
        "weekend_constituent_days_required": membership_days,
        "weekend_constituent_calls_per_day": min(constituent_calls, daily_call_limit),
    }
