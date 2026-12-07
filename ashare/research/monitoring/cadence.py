"""Pure cadence planner for Research feedback; it does not schedule or launch jobs."""
from __future__ import annotations

from datetime import date
from typing import Any


def review_schedule(as_of: str, *, last_weekly_review: str | None = None,
                    last_monthly_review: str | None = None,
                    last_quarterly_review: str | None = None) -> dict[str, Any]:
    """Return due review types from a Beijing-local YYYY-MM-DD trading date."""
    current = date.fromisoformat(as_of)
    def elapsed(previous: str | None, days: int) -> bool:
        if not previous:
            return True
        return (current - date.fromisoformat(previous)).days >= days
    weekly = current.weekday() == 4 and elapsed(last_weekly_review, 5)
    monthly = (
        (last_monthly_review is None or current.strftime("%Y-%m") != last_monthly_review[:7])
        and current.day >= 1
    )
    quarter = (
        (last_quarterly_review is None or current.year * 4 + (current.month-1)//3
         > date.fromisoformat(last_quarterly_review).year * 4
         + (date.fromisoformat(last_quarterly_review).month-1)//3)
        and current.month in {3, 6, 9, 12}
    )
    return {
        "as_of_beijing": as_of,
        "daily_outcome_tracking": True,
        "weekly_monitoring_due": weekly,
        "monthly_formal_evaluation_due": monthly,
        "quarterly_strategic_review_due": quarter,
        "promotion_policy": "normally_at_most_one_formal_promotion_per_calendar_month",
        "scheduler_started": False,
        "automatic_strategy_change": False,
    }


def candidate_observation_gate(*, trading_days_observed: int,
                               valid_events: int, effective_sample_size: float | None,
                               regime_coverage: int) -> dict[str, Any]:
    """Provisional process gate, not a statistical guarantee."""
    reasons = []
    if trading_days_observed < 20: reasons.append("less_than_20_trading_days")
    if valid_events < 100: reasons.append("less_than_100_valid_events")
    if effective_sample_size is None: reasons.append("effective_sample_size_unavailable")
    elif effective_sample_size < 30: reasons.append("effective_sample_size_below_30")
    if regime_coverage < 2: reasons.append("insufficient_regime_coverage")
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
