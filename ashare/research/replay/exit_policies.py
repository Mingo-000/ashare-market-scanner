"""Versioned daily-bar exit policies with conservative ambiguity handling."""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any, Mapping, Sequence


@dataclass(frozen=True)
class ExitPolicy:
    policy_id: str
    version: str = "1"
    take_profit_pct: float | None = None
    stop_loss_pct: float | None = None
    trailing_stop_pct: float | None = None
    max_holding_days: int = 10
    moving_average_key: str | None = None
    ambiguity_policy: str = "STOP_FIRST"

    def __post_init__(self):
        if not self.policy_id or isinstance(self.max_holding_days, bool) or self.max_holding_days <= 0:
            raise ValueError("policy_id and positive max_holding_days are required")
        for value in (self.take_profit_pct, self.stop_loss_pct, self.trailing_stop_pct):
            if value is not None and (not math.isfinite(float(value)) or value <= 0):
                raise ValueError("exit percentages must be finite and positive")
        if self.ambiguity_policy not in {"STOP_FIRST", "MARK_AS_AMBIGUOUS"}:
            raise ValueError("unsupported ambiguity policy")


def _finite(value: Any) -> float | None:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def simulate_daily_exit(entry_price: float, entry_index: int,
                        bars: Sequence[Mapping[str, Any]], *,
                        policy: ExitPolicy, t_plus_one: bool = True) -> dict[str, Any]:
    """Simulate a daily-bar exit; incomplete history remains IN_PROGRESS.

    The entry-day high is not used to ratchet a trailing stop before checking
    that day's low: OHLC does not reveal intraday ordering. All prices remain
    explicit proxies, not verified executable fills.
    """
    entry = _finite(entry_price)
    if entry is None or entry <= 0 or isinstance(entry_index, bool) or entry_index < 0:
        raise ValueError("entry price and index are invalid")
    if entry_index >= len(bars):
        raise ValueError("entry_index is outside the supplied bars")

    high_water = entry
    final_index = entry_index + policy.max_holding_days
    available_end = min(len(bars) - 1, final_index)
    future_indices = range(entry_index + (1 if t_plus_one else 0), available_end + 1)

    for index in future_indices:
        bar = bars[index]
        if not isinstance(bar, Mapping):
            return {"status": "DATA_BLOCKED", "reason": "missing_exit_bar",
                    "policy": asdict(policy), "execution_is_proxy": True}
        status = str(bar.get("status") or "").strip().upper()
        def flag(value):
            return value is True or str(value).strip().lower() in {"1", "true", "yes", "y"}
        if flag(bar.get("is_suspended")) or status in {"SUSPENDED", "HALTED"}:
            return {"status": "DATA_BLOCKED", "reason": "suspended_exit_bar",
                    "policy": asdict(policy), "execution_is_proxy": True}
        if flag(bar.get("is_delisted")) or status == "DELISTED":
            return {"status": "SPECIAL_OUTCOME", "reason": "delisted_during_holding_period",
                    "policy": asdict(policy), "execution_is_proxy": True}
        if flag(bar.get("corporate_action")):
            return {"status": "DATA_BLOCKED", "reason": "corporate_action_review_required",
                    "policy": asdict(policy), "execution_is_proxy": True}
        high, low, close = (_finite(bar.get(k)) for k in ("high", "low", "close"))
        open_price = _finite(bar.get("open"))
        if any(v is None or v <= 0 for v in (high, low, close)) or high < low:
            return {"status": "DATA_BLOCKED", "reason": "invalid_exit_bar",
                    "policy": asdict(policy), "execution_is_proxy": True}

        stop = entry * (1 - policy.stop_loss_pct / 100) if policy.stop_loss_pct else None
        if policy.trailing_stop_pct:
            trailing = high_water * (1 - policy.trailing_stop_pct / 100)
            stop = max(stop, trailing) if stop is not None else trailing
        target = entry * (1 + policy.take_profit_pct / 100) if policy.take_profit_pct else None
        stop_hit = stop is not None and low <= stop
        target_hit = target is not None and high >= target

        if stop_hit and target_hit and policy.ambiguity_policy == "MARK_AS_AMBIGUOUS":
            return {"status": "AMBIGUOUS", "exit_date": bar.get("date"),
                    "reason": "same_bar_stop_and_target", "policy": asdict(policy),
                    "execution_is_proxy": True}
        if stop_hit:
            # A gap below the stop executes no better than the opening price.
            proxy = min(stop, open_price) if open_price is not None else stop
            return {"status": "EXITED", "exit_date": bar.get("date"),
                    "exit_price_proxy": proxy,
                    "reason": "same_bar_stop_first_conservative" if target_hit else "stop_loss_or_trailing_stop",
                    "policy": asdict(policy), "execution_is_proxy": True}
        if target_hit:
            return {"status": "EXITED", "exit_date": bar.get("date"),
                    "exit_price_proxy": target, "reason": "take_profit",
                    "policy": asdict(policy), "execution_is_proxy": True}
        if policy.moving_average_key:
            ma = _finite(bar.get(policy.moving_average_key))
            if ma is None:
                return {"status": "DATA_BLOCKED", "reason": "missing_or_invalid_moving_average",
                        "policy": asdict(policy), "execution_is_proxy": True}
            if close < ma:
                return {"status": "EXITED", "exit_date": bar.get("date"),
                        "exit_price_proxy": close, "reason": "moving_average_exit",
                        "policy": asdict(policy), "execution_is_proxy": True}

        # Update trailing high-water only after the current bar's exit checks.
        high_water = max(high_water, high)

    if available_end >= final_index:
        bar = bars[final_index]
        close = _finite(bar.get("close")) if isinstance(bar, Mapping) else None
        if close is None or close <= 0:
            return {"status": "DATA_BLOCKED", "reason": "invalid_time_exit_bar",
                    "policy": asdict(policy), "execution_is_proxy": True}
        return {"status": "TIME_EXIT", "exit_date": bar.get("date"),
                "exit_price_proxy": close, "reason": "max_holding_period",
                "policy": asdict(policy), "execution_is_proxy": True}
    return {"status": "IN_PROGRESS", "observed_future_sessions": max(0, available_end-entry_index),
            "required_future_sessions": policy.max_holding_days,
            "policy": asdict(policy), "execution_is_proxy": True}
