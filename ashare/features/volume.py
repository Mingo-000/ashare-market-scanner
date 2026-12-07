"""Pure volume-ratio features with explicit input windows and units."""
from __future__ import annotations

import math
from collections.abc import Sequence


def _positive_finite(value: float, name: str) -> float:
    result = float(value)
    if not math.isfinite(result) or result <= 0:
        raise ValueError(f"{name} must be a finite positive number")
    return result


def volume_ratio(current_volume: float, previous_volume: float) -> float:
    """Current volume divided by previous-session volume (same normalized unit)."""
    current = _positive_finite(current_volume, "current_volume")
    previous = _positive_finite(previous_volume, "previous_volume")
    return current / previous


def previous_volume_vs_prior3_average(volumes: Sequence[float]) -> float:
    """Last volume / mean of the three volumes immediately preceding it.

    Input is chronological and contains at least four completed sessions. The
    final item is the previous trading day's full-session volume.
    """
    if len(volumes) < 4:
        raise ValueError("need previous session plus three earlier sessions")
    sample = [_positive_finite(value, "volume") for value in volumes[-4:]]
    prior3_average = sum(sample[:3]) / 3.0
    if not math.isfinite(prior3_average) or prior3_average <= 0:
        raise ValueError("prior three-session average volume must be positive")
    return sample[3] / prior3_average
