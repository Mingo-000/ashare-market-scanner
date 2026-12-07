"""Explicit, lazy adapters to research-owned backtest and optimization routines.

This module contains no backtest math and never runs research automatically.
"""
from __future__ import annotations

from collections.abc import Sequence, Mapping
from typing import Any


def attach_forward_evaluation(
    features: Sequence[Mapping[str, Any]],
    board_data: Mapping[str, Any],
    dates: Sequence[str],
) -> list[dict[str, Any]]:
    """Delegate forward-path labeling to the research layer."""
    from ashare.research.backtest.daily_v3 import attach_forward_labels
    return attach_forward_labels(features, board_data, dates)


def run_parameter_optimization():
    """Explicitly invoke the research optimizer; callers must schedule this deliberately."""
    from ashare.research.optimization.daily_v3 import main
    return main()
