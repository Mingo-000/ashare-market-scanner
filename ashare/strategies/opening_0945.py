"""Foundation-only 09:45 strategy adapter; no buy rules are enabled yet."""
from __future__ import annotations

from typing import Any, Mapping


def evaluate_opening_0945(
    features: Mapping[str, Any],
    params: Mapping[str, Any] | None = None,
):
    """Keep features available while refusing to invent unapproved entry rules."""
    if str(features.get("data_status", "AVAILABLE")) != "AVAILABLE":
        return None, "NOT_EVALUATED_INPUT_DATA_INCOMPLETE"
    return None, "NOT_EVALUATED_RULES_UNCONFIRMED"
