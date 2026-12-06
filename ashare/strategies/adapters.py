"""Compatibility adapters for legacy strategy record contracts.

These adapters only translate caller-owned records into pure strategy inputs.
They do not load data, apply qualification filters, or trigger workflows.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ashare.analysis.patterns import evaluate_ab_patterns, evaluate_ab_daily_rows
from ashare.strategies.scoring import score_afternoon_1440


def score_afternoon_record(record: Mapping[str, Any]) -> dict[str, float | None]:
    """Preserve the legacy 14:40 score_record(record) input/output contract."""
    return score_afternoon_1440(
        pattern_a=bool(record.get("pattern_A_pass")),
        pattern_b=bool(record.get("pattern_B_pass")),
        volume_multiple=record.get("today_vs_previous_day_volume_multiple"),
        ma5_deviation_pct=record.get("ma5_deviation_pct"),
        upper_shadow_ratio=record.get("upper_shadow_ratio"),
        close_position=record.get("close_position"),
        session_close=record.get("session_close", 0),
        session_open=record.get("session_open", 0),
        session_low=record.get("session_low", 0),
        lower_shadow_ratio=record.get("lower_shadow_ratio", 0),
    )
