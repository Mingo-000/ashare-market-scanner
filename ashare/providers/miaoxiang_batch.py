"""Quota-efficient planners for Miaoxiang board market and membership data.

Only industry/concept board-level data belongs here. Individual-stock quotes
are intentionally handled by the project's other market-data providers.
The functions plan requests only; they do not make network calls.
"""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from typing import Any


MIAOXIANG_MAX_BOARDS_PER_REQUEST = 500
DEFAULT_DAILY_CALL_LIMIT = 50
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


def _group_by_type(rows: Sequence[dict[str, str]]) -> dict[str, list[dict[str, str]]]:
    grouped: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        grouped[row["board_type"]].append(row)
    return grouped


def build_board_market_queries(
    boards: Sequence[Mapping[str, Any]],
    *,
    batch_size: int = MIAOXIANG_MAX_BOARDS_PER_REQUEST,
    fields: str = DEFAULT_BOARD_MARKET_FIELDS,
) -> list[dict[str, Any]]:
    """Build board-index market queries, batched by board type and <=500 boards."""
    if not isinstance(fields, str) or not fields.strip():
        raise ValueError("fields must be a non-empty string")
    unique = _unique_boards(boards)
    planned = []
    labels = {"industry": "行业板块", "concept": "概念板块"}
    for kind, rows in _group_by_type(unique).items():
        for batch in _chunks(rows, batch_size):
            board_list = "；".join(
                f"{row['board_name']}（{row['board_code']}）" for row in batch
            )
            planned.append({
                "board_type": kind,
                "board_count": len(batch),
                "board_codes": [row["board_code"] for row in batch],
                "query": (
                    f"请批量查询以下A股{labels[kind]}的最新行情，"
                    f"字段包括：{fields.strip()}。板块清单：{board_list}。"
                    "请按板块代码逐一返回结构化行情数据，不要个股行情和投资分析。"
                ),
            })
    return planned


def build_constituent_queries(
    boards: Sequence[Mapping[str, Any]],
    *,
    known_membership_keys: Iterable[tuple[str, str]] = (),
    batch_size: int = MIAOXIANG_MAX_BOARDS_PER_REQUEST,
) -> list[dict[str, Any]]:
    """Build cached-aware constituent refresh queries, grouped by type in <=500-board batches."""
    unique = _unique_boards(boards, known_keys=known_membership_keys)
    planned = []
    labels = {"industry": "行业板块", "concept": "概念板块"}
    for kind, rows in _group_by_type(unique).items():
        for batch in _chunks(rows, batch_size):
            board_list = "；".join(
                f"{row['board_name']}（{row['board_code']}）" for row in batch
            )
            planned.append({
                "board_type": kind,
                "board_count": len(batch),
                "board_codes": [row["board_code"] for row in batch],
                "query": (
                    f"请批量查询以下A股{labels[kind]}的全部当前有效成分股，"
                    "每个板块分别返回板块代码、板块名称、成分股证券代码和证券简称。"
                    f"板块清单：{board_list}。"
                    "请完整列出各板块成分关系，不需要行情、估值或投资分析。"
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
    """Prioritize daily board quotes; schedule memberships daily only if budget fits.

    The two board types are separate query families. If membership refresh
    cannot fit alongside daily market requests, it is moved to the weekend.
    Weekend work is split across days if it exceeds one day's quota.
    """
    if isinstance(daily_call_limit, bool) or not isinstance(daily_call_limit, int) or daily_call_limit < 1:
        raise ValueError("daily_call_limit must be a positive integer")

    market_queries = build_board_market_queries(boards, batch_size=batch_size)
    constituent_queries = build_constituent_queries(
        boards,
        known_membership_keys=known_membership_keys,
        batch_size=batch_size,
    )
    market_calls = len(market_queries)
    constituent_calls = len(constituent_queries)
    total_if_daily = market_calls + constituent_calls
    if total_if_daily <= daily_call_limit:
        schedule = "daily"
        weekend_days = 0
        weekend_calls_per_day = 0
    else:
        schedule = "weekend"
        weekend_days = (
            (constituent_calls + daily_call_limit - 1) // daily_call_limit
            if constituent_calls else 0
        )
        weekend_calls_per_day = min(constituent_calls, daily_call_limit)

    return {
        "daily_market_queries": market_queries,
        "constituent_queries": constituent_queries,
        "daily_market_calls": market_calls,
        "constituent_refresh_calls": constituent_calls,
        "calls_if_constituents_daily": total_if_daily,
        "daily_call_limit": daily_call_limit,
        "constituent_schedule": schedule,
        "weekday_calls": market_calls,
        "weekend_constituent_days_required": weekend_days,
        "weekend_constituent_calls_per_day": weekend_calls_per_day,
    }
