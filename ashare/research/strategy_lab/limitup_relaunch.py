"""Research-only six-model matrix for the main-board limit-up relaunch study."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Mapping, Sequence


@dataclass(frozen=True)
class EntryModelSpec:
    model_id: str
    target_id: str
    target_definition: str
    entry_method: str
    entry_time_points: tuple[str, ...]
    signal_window: str
    outcome_horizons: tuple[int, ...]
    candidate_exit_policies: tuple[str, ...]
    required_data_families: tuple[str, ...]
    research_only: bool = True


MODEL_MATRIX = (
    EntryModelSpec(
        "A1", "again_limit_up",
        "After entry, at least one valid close-at-limit-up occurs within 1/3/5 stock trading sessions.",
        "same_day_tail", ("14:30", "14:40", "14:50"), "T3-T5",
        (1, 3, 5), ("first_limit_up", "MA5", "MA10", "fixed_1_3_5"),
        ("historical_5m_ohlcv", "point_in_time_price_limit", "security_status", "corporate_actions"),
    ),
    EntryModelSpec(
        "A2", "again_limit_up",
        "After entry, at least one valid close-at-limit-up occurs within 1/3/5 stock trading sessions.",
        "next_day_confirmation", ("09:45", "09:50", "10:00"), "T3-T5",
        (1, 3, 5), ("first_limit_up", "MA5", "MA10", "fixed_1_3_5"),
        ("historical_5m_ohlcv", "point_in_time_price_limit", "security_status", "corporate_actions"),
    ),
    EntryModelSpec(
        "B1", "short_continuation",
        "After entry, evaluate 2/3/5-session close returns, positive-return rate, MFE and MAE.",
        "same_day_tail", ("14:30", "14:40", "14:50"), "T3-T5",
        (2, 3, 5), ("fixed_2_3_5", "MA5", "MA10", "trailing_stop"),
        ("historical_5m_ohlcv", "point_in_time_price_limit", "security_status", "corporate_actions"),
    ),
    EntryModelSpec(
        "B2", "short_continuation",
        "After entry, evaluate 2/3/5-session close returns, positive-return rate, MFE and MAE.",
        "next_day_confirmation", ("09:45", "09:50", "10:00"), "T3-T5",
        (2, 3, 5), ("fixed_2_3_5", "MA5", "MA10", "trailing_stop"),
        ("historical_5m_ohlcv", "point_in_time_price_limit", "security_status", "corporate_actions"),
    ),
    EntryModelSpec(
        "C1", "second_wave_continuation",
        "Provisional trend label: at 10/20 sessions, close exceeds entry close, at least 60% of closes are above their contemporaneous MA10, and no close falls below T2 low.",
        "same_day_tail", ("14:30", "14:40", "14:50"), "T3-T5",
        (10, 20), ("MA5", "MA10", "T2_low", "trailing_stop", "fixed_10_20"),
        ("historical_5m_ohlcv", "daily_ohlcv_20d", "point_in_time_price_limit", "security_status", "corporate_actions"),
    ),
    EntryModelSpec(
        "C2", "second_wave_continuation",
        "Provisional trend label: at 10/20 sessions, close exceeds entry close, at least 60% of closes are above their contemporaneous MA10, and no close falls below T2 low.",
        "next_day_confirmation", ("09:45", "09:50", "10:00"), "T3-T5",
        (10, 20), ("MA5", "MA10", "T2_low", "trailing_stop", "fixed_10_20"),
        ("historical_5m_ohlcv", "daily_ohlcv_20d", "point_in_time_price_limit", "security_status", "corporate_actions"),
    ),
)

MINIMUM_PILOT_INTRADAY_SESSIONS = 60
MINIMUM_ROBUST_INTRADAY_SESSIONS = 120


def assess_model_readiness(
    spec: EntryModelSpec,
    coverage: Mapping[str, Any],
) -> dict[str, Any]:
    available_times = set(str(value) for value in coverage.get("available_target_times", ()))
    available_sessions = int(coverage.get("intraday_session_count", 0))
    missing_times = [value for value in spec.entry_time_points if value not in available_times]
    reasons = []
    if missing_times:
        reasons.append("missing_entry_time_coverage:" + ",".join(missing_times))
    if available_sessions < MINIMUM_PILOT_INTRADAY_SESSIONS:
        reasons.append(
            f"insufficient_intraday_sessions:{available_sessions}<{MINIMUM_PILOT_INTRADAY_SESSIONS}"
        )
    if not bool(coverage.get("historical_5m_continuity_verified", False)):
        reasons.append("historical_5m_continuity_unverified")
    if not bool(coverage.get("point_in_time_security_status_verified", False)):
        reasons.append("point_in_time_security_status_unverified")
    if not bool(coverage.get("corporate_actions_verified", False)):
        reasons.append("corporate_actions_unverified")
    return {
        **asdict(spec),
        "entry_time_points": list(spec.entry_time_points),
        "outcome_horizons": list(spec.outcome_horizons),
        "candidate_exit_policies": list(spec.candidate_exit_policies),
        "required_data_families": list(spec.required_data_families),
        "status": "READY_FOR_PILOT" if not reasons else "BLOCKED_DATA",
        "available_intraday_sessions": available_sessions,
        "missing_entry_times": missing_times,
        "reasons": reasons,
        "robust_sample_gate_met": available_sessions >= MINIMUM_ROBUST_INTRADAY_SESSIONS,
        "production_eligible": False,
    }


def build_model_readiness_matrix(coverage: Mapping[str, Any]) -> list[dict[str, Any]]:
    return [assess_model_readiness(spec, coverage) for spec in MODEL_MATRIX]
