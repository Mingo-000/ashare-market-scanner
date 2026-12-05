"""Pure analysis entry points for the two next-day auction strategies.

This layer applies only user-confirmed shared rules. Strategy-specific buy/risk
rules and scoring remain explicitly unconfigured until recovered from a
traceable historical implementation or confirmed by the user.
"""
from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from typing import Any


AB_STRATEGY = "前一日A/B形态次日竞价策略"
LIMIT_UP_STRATEGY = "普通涨停股次日竞价策略"
FINAL_RESULT_TYPE = "auction_final_result_source_0926"


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "y"}


def _number(value: Any) -> float | None:
    try:
        if value is None or str(value).strip() in {"", "-", "None", "nan"}:
            return None
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def _pool_key(row: Mapping[str, Any]) -> tuple[str, str, str]:
    signal_date = str(row.get("signal_date", "")).strip()
    board = str(row.get("board", "")).strip()
    code = str(row.get("code", "")).strip().split(".")[0].zfill(6)
    return signal_date, board, code


def _index_unique(rows: Iterable[Mapping[str, Any]], label: str) -> dict[tuple[str, str, str], Mapping[str, Any]]:
    indexed: dict[tuple[str, str, str], Mapping[str, Any]] = {}
    for row in rows:
        key = _pool_key(row)
        if not all(key):
            raise ValueError(f"{label} contains a row without signal_date/board/code")
        if key in indexed:
            raise ValueError(f"{label} contains duplicate stock key: {key}")
        indexed[key] = row
    return indexed


def _not_evaluated(status: str, reason: str) -> dict[str, Any]:
    return {
        "auction_gate_status": status,
        "ab_pattern_eligible": False,
        "ab_pattern_strategy_status": status,
        "ordinary_limit_up_strategy_status": status,
        "buy_decision": status,
        "auction_score": None,
        "score_status": "NOT_CONFIGURED",
        "strategy_reason": reason,
    }


def evaluate_auction_record(
    record: Mapping[str, Any],
    *,
    prior_signal: Mapping[str, Any] | None,
    auction_change_reference_pct: float = 3.0,
    min_auction_change_exclusive_pct: float = 0.0,
    market_context: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Apply source/pool gates; 3% is a context reference, never a hard rejection."""
    reference = _number(auction_change_reference_pct)
    minimum = _number(min_auction_change_exclusive_pct)
    if reference is None or reference < 0:
        raise ValueError("auction_change_reference_pct must be finite and non-negative")
    if minimum is None or minimum < 0:
        raise ValueError("min_auction_change_exclusive_pct must be finite and non-negative")

    result: dict[str, Any] = {
        "ab_pattern_strategy": AB_STRATEGY,
        "ordinary_limit_up_strategy": LIMIT_UP_STRATEGY,
        "source_semantics_status": record.get("source_semantics_status"),
        "source_semantics_basis": record.get("source_semantics_basis"),
        **_not_evaluated("NOT_EVALUATED", ""),
    }

    if str(record.get("row_status", "")) != "COMPLETE":
        result.update(_not_evaluated(
            "NOT_EVALUATED_DATA_INCOMPLETE",
            "Auction source record is not COMPLETE",
        ))
        return result

    if str(record.get("record_type", "")) != FINAL_RESULT_TYPE:
        result.update(_not_evaluated(
            "NOT_EVALUATED_SOURCE_CONTRACT_MISMATCH",
            "Record is not the standardized AKShare 09:26 final-result record",
        ))
        return result

    if str(record.get("source_semantics_status", "")) != "VALIDATED":
        result.update(_not_evaluated(
            "NOT_EVALUATED_SOURCE_SEMANTICS_UNVERIFIED",
            "09:26 field semantics have not passed full-pool validation; no strategy evaluation is allowed",
        ))
        return result

    if str(record.get("business_signal_time", "")) != "09:25":
        result.update(_not_evaluated(
            "NOT_EVALUATED_SIGNAL_TIME_MISMATCH",
            "Business signal time must remain 09:25",
        ))
        return result

    if "09:26" not in str(record.get("source_timestamp", "")):
        result.update(_not_evaluated(
            "NOT_EVALUATED_SOURCE_TIME_MISMATCH",
            "Source timestamp must retain 09:26",
        ))
        return result

    if prior_signal is None:
        result.update(_not_evaluated(
            "NOT_EVALUATED_PRIOR_POOL_MISSING",
            "Prior-session main-board limit-up pool membership was not supplied",
        ))
        return result

    if not _as_bool(prior_signal.get("limit_up_close", False)):
        result.update(_not_evaluated(
            "NOT_APPLICABLE_NOT_PRIOR_LIMIT_UP",
            "Stock is not confirmed in the prior-session closing limit-up pool",
        ))
        return result

    change = _number(record.get("auction_change_pct"))
    if change is None:
        result.update(_not_evaluated(
            "NOT_EVALUATED_INVALID_CHANGE",
            "auction_change_pct is missing or non-finite",
        ))
        return result

    result["auction_price"] = _number(record.get("auction_price"))
    result["auction_change_pct"] = change
    result["auction_volume_to_prevday_pct"] = _number(
        record.get("auction_volume_to_prevday_pct")
    )
    result["auction_gate_status"] = "PASS"

    if change <= minimum:
        result.update({
            "auction_gate_status": "REJECTED_NON_POSITIVE_GAP",
            "ab_pattern_strategy_status": "REJECTED_NON_POSITIVE_GAP",
            "ordinary_limit_up_strategy_status": "REJECTED_NON_POSITIVE_GAP",
            "buy_decision": "REJECTED_NON_POSITIVE_GAP",
            "strategy_reason": (
                f"Auction change {change:.6g}% must be greater than "
                f"{minimum:.6g}% under the recovered next-day-open baseline"
            ),
        })
        return result

    result["auction_change_reference_pct"] = reference
    result["auction_change_vs_reference"] = (
        "ABOVE_REFERENCE" if change > reference
        else "AT_OR_BELOW_3_PERCENT_REFERENCE"
    )
    context = market_context or {}
    context_fields = (
        "industry_context", "concept_context",
        "industry_change_1d_pct", "industry_change_5d_pct",
        "industry_amount_change_1d_pct", "industry_volume_change_1d_pct",
        "industry_volume_vs_prev5_avg_pct", "industry_amount_vs_prev5_avg_pct",
        "industry_reversal_signal", "industry_volume_price_confirmation",
        "industry_close_position_pct",
        "industry_lower_shadow_pct_range", "industry_rank_universe_count", "industry_universe_expected_count", "industry_universe_master_complete", "industry_daily_received_count", "industry_daily_coverage_pct", "industry_flow_received_count", "industry_flow_coverage_pct",
        "industry_rank_scope", "industry_rank_5d_scope", "industry_rank_5d_universe_count", "industry_breadth_up_count", "industry_breadth_down_count",
        "industry_breadth_flat_count", "industry_breadth_sample_count",
        "industry_breadth_member_count", "industry_breadth_members_received_count", "industry_breadth_membership_complete", "industry_breadth_coverage_pct",
        "industry_breadth_up_pct", "industry_breadth_down_pct",
        "industry_top_constituent_change_pct",
        "industry_main_net_inflow",
        "industry_flow_methodology", "industry_leader_change_pct", "industry_rank", "industry_rank_5d",
        "concept_change_1d_pct", "concept_change_5d_pct",
        "concept_amount_change_1d_pct", "concept_volume_change_1d_pct",
        "concept_volume_vs_prev5_avg_pct", "concept_amount_vs_prev5_avg_pct",
        "concept_reversal_signal", "concept_volume_price_confirmation",
        "concept_close_position_pct",
        "concept_lower_shadow_pct_range", "concept_rank_universe_count", "concept_universe_expected_count", "concept_universe_master_complete", "concept_daily_received_count", "concept_daily_coverage_pct", "concept_flow_received_count", "concept_flow_coverage_pct",
        "concept_rank_scope", "concept_rank_5d_scope", "concept_rank_5d_universe_count", "concept_breadth_up_count", "concept_breadth_down_count",
        "concept_breadth_flat_count", "concept_breadth_sample_count",
        "concept_breadth_member_count", "concept_breadth_members_received_count", "concept_breadth_membership_complete", "concept_breadth_coverage_pct",
        "concept_breadth_up_pct", "concept_breadth_down_pct",
        "concept_top_constituent_change_pct",
        "concept_main_net_inflow",
        "concept_flow_methodology", "concept_leader_change_pct", "concept_rank", "concept_rank_5d",
        "stock_vs_industry_1d", "stock_vs_industry_5d",
        "stock_vs_concept_1d", "stock_vs_concept_5d",
        "stock_reversal_signal", "stock_volume_price_confirmation", "stock_close_position_pct",
        "stock_lower_shadow_pct_range", "stock_volume_change_1d_pct",
        "stock_volume_vs_prev5_avg_pct", "stock_amount_change_1d_pct",
        "stock_amount_vs_prev5_avg_pct", "stock_volume_vs_industry_pct",
        "stock_amount_vs_industry_pct", "market_context_reason", "available_at",
    )
    for field in context_fields:
        result[field] = context.get(field)
    supplied_status = context.get("market_context_status")
    if supplied_status in {"AVAILABLE", "NOT_AVAILABLE"}:
        result["market_context_status"] = supplied_status
    else:
        context_available = any(context.get(field) not in (None, "") for field in context_fields)
        result["market_context_status"] = "AVAILABLE" if context_available else "NOT_AVAILABLE"

    pattern_a = _as_bool(prior_signal.get("pattern_A", prior_signal.get("pattern_a", False)))
    pattern_b = _as_bool(prior_signal.get("pattern_B", prior_signal.get("pattern_b", False)))
    ab_eligible = pattern_a or pattern_b
    result["ab_pattern_eligible"] = ab_eligible
    result["ab_pattern_strategy_status"] = "PENDING_RULES" if ab_eligible else (
        "NOT_APPLICABLE_NO_PRIOR_AB_SIGNAL"
    )
    result["ordinary_limit_up_strategy_status"] = "PENDING_RULES"
    result["buy_decision"] = "NOT_EVALUATED_RULES_UNCONFIRMED"
    result["score_status"] = "NOT_CONFIGURED"
    result["strategy_reason"] = (
        "Positive opening gap passed. The 3% level is a reference/risk feature, "
        "not an exclusion. Industry/concept strength and relative-strength context "
        "must be evaluated with auction data; entry/risk rules and scoring remain "
        "unconfigured, so no buy recommendation is generated."
    )
    return result


def evaluate_auction_batch(
    auction_records: Iterable[Mapping[str, Any]],
    *,
    prior_limit_up_pool: Iterable[Mapping[str, Any]],
    ab_pattern_candidates: Iterable[Mapping[str, Any]],
    auction_change_reference_pct: float = 3.0,
    min_auction_change_exclusive_pct: float = 0.0,
    market_context_rows: Iterable[Mapping[str, Any]] = (),
) -> list[dict[str, Any]]:
    """Join 09:26 records to the prior limit-up pool and the separate A/B subset.

    The ordinary strategy is applicable to every member of the prior limit-up
    pool. The A/B strategy is applicable only to members also found in the
    15:30 A/B-and-limit-up intersection file.
    """
    limit_up_index = _index_unique(prior_limit_up_pool, "prior_limit_up_pool")
    ab_index = _index_unique(ab_pattern_candidates, "ab_pattern_candidates")
    context_index = _index_unique(market_context_rows, "market_context_rows") if market_context_rows else {}
    results = []
    for record in auction_records:
        key = _pool_key(record)
        prior = limit_up_index.get(key)
        if prior is None:
            result = _not_evaluated(
                "NOT_EVALUATED_PRIOR_POOL_MISMATCH",
                f"No prior-session limit-up pool row matches {key}",
            )
            result.update({
                "ab_pattern_strategy": AB_STRATEGY,
                "ordinary_limit_up_strategy": LIMIT_UP_STRATEGY,
            })
        else:
            ab = ab_index.get(key, {})
            prior_signal = {
                **prior,
                "limit_up_close": True,
                "pattern_A": _as_bool(ab.get("pattern_A", ab.get("pattern_a", False))),
                "pattern_B": _as_bool(ab.get("pattern_B", ab.get("pattern_b", False))),
            }
            result = evaluate_auction_record(
                record,
                prior_signal=prior_signal,
                auction_change_reference_pct=auction_change_reference_pct,
                min_auction_change_exclusive_pct=min_auction_change_exclusive_pct,
                market_context=context_index.get(key),
            )
        results.append({
            "trade_date": record.get("trade_date", ""),
            "signal_date": record.get("signal_date", ""),
            "board": record.get("board", ""),
            "code": str(record.get("code", "")).zfill(6),
            "name": record.get("name", ""),
            **result,
        })
    return results
