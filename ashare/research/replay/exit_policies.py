"""Versioned daily-bar exit policies with conservative ambiguity handling."""
from __future__ import annotations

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
        if not self.policy_id or self.max_holding_days <= 0:
            raise ValueError("policy_id and positive max_holding_days are required")
        for value in (self.take_profit_pct, self.stop_loss_pct, self.trailing_stop_pct):
            if value is not None and value <= 0:
                raise ValueError("exit percentages must be positive")
        if self.ambiguity_policy not in {"STOP_FIRST", "MARK_AS_AMBIGUOUS"}:
            raise ValueError("unsupported ambiguity policy")


def simulate_daily_exit(entry_price: float, entry_index: int,
                        bars: Sequence[Mapping[str, Any]], *,
                        policy: ExitPolicy, t_plus_one: bool = True) -> dict[str, Any]:
    """Simulate an exit over ordered daily bars; fills are explicitly proxy prices."""
    if entry_price <= 0 or entry_index < 0:
        raise ValueError("entry price and index are invalid")
    high_water = entry_price
    last_index = min(len(bars), entry_index + policy.max_holding_days + 1)
    for index in range(entry_index, last_index):
        bar = bars[index]
        if index == entry_index and t_plus_one:
            continue
        try:
            high, low, close = (float(bar[k]) for k in ("high", "low", "close"))
        except (KeyError, TypeError, ValueError):
            return {"status": "DATA_BLOCKED", "reason": "invalid_exit_bar",
                    "policy": asdict(policy), "execution_is_proxy": True}
        if min(high, low, close) <= 0 or high < low:
            return {"status": "DATA_BLOCKED", "reason": "invalid_exit_bar",
                    "policy": asdict(policy), "execution_is_proxy": True}
        high_water = max(high_water, high)
        stop = entry_price * (1 - (policy.stop_loss_pct or 0) / 100) if policy.stop_loss_pct else None
        if policy.trailing_stop_pct:
            trail = high_water * (1 - policy.trailing_stop_pct / 100)
            stop = max(stop, trail) if stop is not None else trail
        target = entry_price * (1 + policy.take_profit_pct / 100) if policy.take_profit_pct else None
        stop_hit = stop is not None and low <= stop
        target_hit = target is not None and high >= target
        if stop_hit and target_hit:
            if policy.ambiguity_policy == "MARK_AS_AMBIGUOUS":
                return {"status": "AMBIGUOUS", "exit_date": bar.get("date"),
                        "reason": "same_bar_stop_and_target", "policy": asdict(policy),
                        "execution_is_proxy": True}
            return {"status": "EXITED", "exit_date": bar.get("date"),
                    "exit_price_proxy": stop, "reason": "same_bar_stop_first_conservative",
                    "policy": asdict(policy), "execution_is_proxy": True}
        if stop_hit:
            return {"status": "EXITED", "exit_date": bar.get("date"),
                    "exit_price_proxy": stop, "reason": "stop_loss_or_trailing_stop",
                    "policy": asdict(policy), "execution_is_proxy": True}
        if target_hit:
            return {"status": "EXITED", "exit_date": bar.get("date"),
                    "exit_price_proxy": target, "reason": "take_profit",
                    "policy": asdict(policy), "execution_is_proxy": True}
        if policy.moving_average_key:
            ma = bar.get(policy.moving_average_key)
            if ma is not None and close < float(ma):
                return {"status": "EXITED", "exit_date": bar.get("date"),
                        "exit_price_proxy": close, "reason": "moving_average_exit",
                        "policy": asdict(policy), "execution_is_proxy": True}
    if last_index > entry_index:
        bar = bars[last_index - 1]
        return {"status": "TIME_EXIT", "exit_date": bar.get("date"),
                "exit_price_proxy": float(bar["close"]), "reason": "max_holding_period",
                "policy": asdict(policy), "execution_is_proxy": True}
    return {"status": "IN_PROGRESS", "policy": asdict(policy), "execution_is_proxy": True}
