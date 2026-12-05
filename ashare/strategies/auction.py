"""Pure qualification scaffold for the two next-day auction strategies.

Only user-confirmed shared gates are applied here. Strategy-specific buy/risk
rules and scoring remain explicitly unconfigured until recovered from a
traceable historical implementation or confirmed by the user.
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any


AB_STRATEGY = "前一日A/B形态次日竞价策略"
LIMIT_UP_STRATEGY = "普通涨停股次日竞价策略"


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


def evaluate_auction_record(
    record: Mapping[str, Any],
    *,
    prior_signal: Mapping[str, Any] | None = None,
    max_auction_change_pct: float = 3.0,
) -> dict[str, Any]:
    """Apply data readiness, the shared 3% gate, and strategy eligibility.

    This function deliberately does not invent buy conditions, stop-loss rules,
    take-profit rules, or score weights. Eligible rows remain PENDING_RULES.
    """
    maximum = _number(max_auction_change_pct)
    if maximum is None or maximum < 0:
        raise ValueError("max_auction_change_pct must be a finite non-negative number")

    result: dict[str, Any] = {
        "ab_pattern_strategy": AB_STRATEGY,
        "ordinary_limit_up_strategy": LIMIT_UP_STRATEGY,
        "auction_gate_status": "NOT_EVALUATED",
        "ab_pattern_eligible": False,
        "ab_pattern_strategy_status": "NOT_EVALUATED",
        "ordinary_limit_up_strategy_status": "NOT_EVALUATED",
        "buy_decision": "NOT_EVALUATED",
        "auction_score": None,
        "score_status": "NOT_CONFIGURED",
        "strategy_reason": "",
    }

    if str(record.get("row_status", "")) != "COMPLETE":
        result.update({
            "auction_gate_status": "NOT_EVALUATED_DATA_INCOMPLETE",
            "ab_pattern_strategy_status": "NOT_EVALUATED_DATA_INCOMPLETE",
            "ordinary_limit_up_strategy_status": "NOT_EVALUATED_DATA_INCOMPLETE",
            "buy_decision": "NOT_EVALUATED_DATA_INCOMPLETE",
            "strategy_reason": "Auction source record is not COMPLETE",
        })
        return result

    change = _number(record.get("auction_change_pct"))
    if change is None:
        result.update({
            "auction_gate_status": "NOT_EVALUATED_INVALID_CHANGE",
            "ab_pattern_strategy_status": "NOT_EVALUATED_INVALID_CHANGE",
            "ordinary_limit_up_strategy_status": "NOT_EVALUATED_INVALID_CHANGE",
            "buy_decision": "NOT_EVALUATED_INVALID_CHANGE",
            "strategy_reason": "auction_change_pct is missing or non-finite",
        })
        return result

    if change > maximum:
        result.update({
            "auction_gate_status": "REJECTED_CHANGE_ABOVE_MAX",
            "ab_pattern_strategy_status": "REJECTED_CHANGE_ABOVE_MAX",
            "ordinary_limit_up_strategy_status": "REJECTED_CHANGE_ABOVE_MAX",
            "buy_decision": "REJECTED_CHANGE_ABOVE_MAX",
            "strategy_reason": f"Auction change {change:.6g}% exceeds {maximum:.6g}%",
        })
        return result

    result["auction_gate_status"] = "PASS"
    prior_signal = prior_signal or {}
    pattern_a = _as_bool(prior_signal.get("pattern_A", prior_signal.get("pattern_a", False)))
    pattern_b = _as_bool(prior_signal.get("pattern_B", prior_signal.get("pattern_b", False)))
    ab_eligible = pattern_a or pattern_b
    result["ab_pattern_eligible"] = ab_eligible

    if ab_eligible:
        result["ab_pattern_strategy_status"] = "PENDING_RULES"
    else:
        result["ab_pattern_strategy_status"] = "NOT_APPLICABLE_NO_PRIOR_AB_SIGNAL"

    result["ordinary_limit_up_strategy_status"] = "PENDING_RULES"
    result["buy_decision"] = "NOT_EVALUATED_RULES_UNCONFIRMED"
    result["strategy_reason"] = (
        "Shared auction gate passed; strategy-specific buy/risk rules and scoring "
        "are not configured. No buy recommendation is generated."
    )
    return result
