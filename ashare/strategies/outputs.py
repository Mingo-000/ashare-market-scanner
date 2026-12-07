"""Stable strategy-result envelope with legacy report-payload preservation."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any


def build_strategy_result(
    *,
    strategy_id: str,
    strategy_version: str,
    trade_date: str,
    payload: Mapping[str, Any] | None,
    reason: str,
    parameter_version: str | None = None,
    parameter_sha256: str | None = None,
    data_status: str = "AVAILABLE",
) -> dict[str, Any]:
    record = dict(payload) if payload is not None else None
    candidate = False
    score = None
    details: dict[str, Any] = {}
    stock_code = ""
    if record is not None:
        candidate = bool(
            record.get("final_candidate")
            or record.get("pattern_A")
            or record.get("pattern_B")
            or record.get("A")
            or record.get("B")
        )
        score = record.get("score_total", record.get("score"))
        stock_code = str(record.get("code", ""))
        details = {
            key: value for key, value in record.items()
            if key.startswith("score_")
        }
    return {
        "result_contract": "strategy_result_v1",
        "strategy_id": strategy_id,
        "strategy_version": strategy_version,
        "parameter_version": parameter_version,
        "parameter_sha256": parameter_sha256,
        "trade_date": trade_date,
        "stock_code": stock_code,
        "passed": record is not None,
        "candidate": candidate,
        "score": score,
        "score_details": details,
        "rank": None,
        "buy_condition": None,
        "risk_flags": [],
        "reject_reasons": [] if record is not None else ([reason] if reason else []),
        "reason": reason,
        "data_status": data_status,
        "payload": record,
    }


def to_report_payload(result: Mapping[str, Any]) -> dict[str, Any] | None:
    """Return the unchanged legacy record expected by current report builders."""
    if result.get("result_contract") != "strategy_result_v1":
        raise ValueError("Unsupported strategy result contract")
    payload = result.get("payload")
    return dict(payload) if isinstance(payload, Mapping) else None


def rank_candidates(results: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Rank qualified candidates only; never changes hard-filter pass/fail state."""
    ranked = [dict(item) for item in results if item.get("candidate") is True]
    ranked.sort(
        key=lambda item: (
            -(float(item["score"]) if item.get("score") is not None else float("-inf")),
            str(item.get("stock_code", "")),
        )
    )
    for index, item in enumerate(ranked, start=1):
        item["rank"] = index
    return ranked


def to_report_payloads(results: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Unwrap a batch of standard results for existing report consumers."""
    return [payload for item in results if (payload := to_report_payload(item)) is not None]
