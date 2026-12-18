"""Quota-aware query planning for Miaoxiang A-share board and quote data.

This module only plans requests; it never performs network I/O. Board
constituents are queried independently until multi-board query semantics are
verified. Quote requests deduplicate stock codes and batch at <= 500 symbols.
"""
from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from typing import Any


MIAOXIANG_MAX_STOCKS_PER_REQUEST = 500
DEFAULT_QUOTE_FIELDS = (
    "最新价、涨跌幅、成交量、成交额、换手率、开盘价、最高价、最低价、昨收"
)


def normalize_stock_codes(stock_codes: Iterable[Any]) -> list[str]:
    """Normalize six-digit A-share codes, deduplicating while preserving order."""
    normalized: list[str] = []
    seen: set[str] = set()
    for raw in stock_codes:
        value = str(raw or "").strip().upper()
        value = re.sub(r"^(SH|SZ|BJ)[.:]?", "", value)
        value = re.sub(r"[.]?(SH|SZ|BJ)$", "", value)
        if not re.fullmatch(r"\d{6}", value):
            raise ValueError(f"Invalid six-digit A-share stock code: {raw!r}")
        if value not in seen:
            seen.add(value)
            normalized.append(value)
    return normalized


def chunk_stock_codes(
    stock_codes: Iterable[Any],
    batch_size: int = MIAOXIANG_MAX_STOCKS_PER_REQUEST,
) -> list[list[str]]:
    """Return stable, deduplicated batches; never exceed the documented cap."""
    if isinstance(batch_size, bool) or not isinstance(batch_size, int):
        raise TypeError("batch_size must be an integer")
    if not 1 <= batch_size <= MIAOXIANG_MAX_STOCKS_PER_REQUEST:
        raise ValueError(
            f"batch_size must be between 1 and {MIAOXIANG_MAX_STOCKS_PER_REQUEST}"
        )
    codes = normalize_stock_codes(stock_codes)
    return [codes[i:i + batch_size] for i in range(0, len(codes), batch_size)]


def build_stock_quote_queries(
    stock_codes: Iterable[Any],
    *,
    batch_size: int = MIAOXIANG_MAX_STOCKS_PER_REQUEST,
    fields: str = DEFAULT_QUOTE_FIELDS,
) -> list[str]:
    """Build one natural-language quote query per deduplicated <=500-code batch."""
    if not isinstance(fields, str) or not fields.strip():
        raise ValueError("fields must be a non-empty string")
    queries = []
    for batch in chunk_stock_codes(stock_codes, batch_size):
        joined_codes = "、".join(batch)
        queries.append(
            "请查询以下A股股票截至最新可用交易时点的行情数据，"
            f"字段包括：{fields.strip()}。"
            f"股票代码：{joined_codes}。"
            "请逐只按股票代码返回结构化数据，不要遗漏，不需要投资分析。"
        )
    return queries


def build_board_constituent_queries(
    boards: Sequence[Mapping[str, Any]],
    *,
    known_membership_keys: Iterable[tuple[str, str]] = (),
) -> list[dict[str, str]]:
    """Plan one constituent lookup per uncached board.

    A single request per board is deliberate: public documentation confirms
    the 500-stock ceiling, but does not establish a multi-board request schema.
    """
    known = {(str(kind).strip().lower(), str(code).strip()) for kind, code in known_membership_keys}
    seen: set[tuple[str, str]] = set()
    planned: list[dict[str, str]] = []
    for board in boards:
        kind = str(board.get("board_type") or board.get("sector_type") or "").strip().lower()
        code = str(board.get("board_code") or board.get("sector_code") or "").strip()
        name = str(board.get("board_name") or board.get("sector_name") or "").strip()
        if kind not in {"industry", "concept"} or not code or not name:
            raise ValueError(f"Invalid board descriptor: {dict(board)!r}")
        key = (kind, code)
        if key in seen or key in known:
            continue
        seen.add(key)
        kind_label = "行业板块" if kind == "industry" else "概念板块"
        planned.append({
            "board_type": kind,
            "board_code": code,
            "board_name": name,
            "query": (
                f"请查询A股{kind_label}“{name}”的全部成分股，"
                "返回每只股票的证券代码和证券简称；"
                "只返回当前有效成分，不需要行情或分析。"
            ),
        })
    return planned


def estimate_request_count(
    *,
    boards_to_refresh: Sequence[Mapping[str, Any]],
    stock_codes: Iterable[Any],
    batch_size: int = MIAOXIANG_MAX_STOCKS_PER_REQUEST,
) -> dict[str, int]:
    """Estimate calls before execution, with deduplication applied to quotes."""
    board_calls = len(boards_to_refresh)
    quote_batches = chunk_stock_codes(stock_codes, batch_size)
    return {
        "board_constituent_calls": board_calls,
        "quote_calls": len(quote_batches),
        "unique_stock_count": sum(len(batch) for batch in quote_batches),
        "estimated_total_calls": board_calls + len(quote_batches),
    }
