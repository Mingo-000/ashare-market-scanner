"""Pure cadence planner for Research feedback; it does not schedule or launch jobs."""
from __future__ import annotations

from datetime import date
from typing import Any


def review_schedule(
    as_of: str, *,
    last_weekly_review: str | None = None,
    last_monthly_review: str | None = None,
    last_quarterly_review: str | None = None,
    is_week_end_trading_day: bool = False,
    is_month_end_trading_day: bool = False,
    is_quarter_end_trading_day: bool = False,
) -> dict[str, Any]:
    """Return due flags using exchange-calendar period-end indicators.

    The caller must derive the three period-end flags from the persisted
    exchange trading calendar; weekdays/calendar month-end are not substitutes.
    """
    current = date.fromisoformat(as_of)

    def prior(value: str | None) -> date | None:
        return date.fromisoformat(value) if value else None

    weekly_last = prior(last_weekly_review)
    monthly_last = prior(last_monthly_review)
    quarterly_last = prior(last_quarterly_review)

    weekly = bool(is_week_end_trading_day) and (
        weekly_last is None or (current - weekly_last).days >= 5
    )
    monthly = bool(is_month_end_trading_day) and (
        monthly_last is None
        or (current.year, current.month) > (monthly_last.year, monthly_last.month)
    )
    current_quarter = (current.year, (current.month - 1) // 3)
    prior_quarter = (
        (quarterly_last.year, (quarterly_last.month - 1) // 3)
        if quarterly_last else None
    )
    quarterly = bool(is_quarter_end_trading_day) and (
        prior_quarter is None or current_quarter > prior_quarter
    )
    return {
        "as_of_beijing": as_of,
        "daily_outcome_tracking": True,
        "weekly_monitoring_due": weekly,
        "monthly_formal_evaluation_due": monthly,
        "quarterly_strategic_review_due": quarterly,
        "period_end_flags_source": "persisted_exchange_trading_calendar_required",
        "promotion_policy": "normally_at_most_one_formal_promotion_per_calendar_month",
        "scheduler_started": False,
        "automatic_strategy_change": False,
    }


def candidate_observation_gate(*, trading_days_observed: int,
                               valid_events: int, effective_sample_size: float | None,
                               regime_coverage: int) -> dict[str, Any]:
    """Provisional process gate, not a statistical guarantee."""
    if trading_days_observed < 0 or valid_events < 0 or regime_coverage < 0:
        raise ValueError("observation counts cannot be negative")
    if effective_sample_size is not None and effective_sample_size < 0:
        raise ValueError("effective_sample_size cannot be negative")
    reasons = []
    if trading_days_observed < 20:
        reasons.append("less_than_20_trading_days")
    if valid_events < 100:
        reasons.append("less_than_100_valid_events")
    if effective_sample_size is None:
        reasons.append("effective_sample_size_unavailable")
    if regime_coverage < 2:
        reasons.append("insufficient_regime_coverage")
    return {
        "status": "PASS_PROCESS_GATE" if not reasons else "CONTINUE_OBSERVATION",
        "trading_days_observed": trading_days_observed,
        "valid_events": valid_events,
        "effective_sample_size": effective_sample_size,
        "regime_coverage": regime_coverage,
        "reasons": reasons,
        "statistical_guarantee": False,
        "production_mutation_performed": False,
    }
