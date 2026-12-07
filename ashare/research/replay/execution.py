"""Research-only execution/fill model; never sends orders."""
from __future__ import annotations
from dataclasses import asdict, dataclass
from typing import Any, Mapping

@dataclass(frozen=True)
class ExecutionModel:
    version: str = "daily_execution_v1"
    slippage_bps: float = 10.0
    commission_rate: float = 0.0003
    stamp_duty_rate: float = 0.0005
    transfer_rate: float = 0.00001
    max_participation_rate: float = 0.05

    def __post_init__(self):
        if self.slippage_bps < 0 or min(self.commission_rate, self.stamp_duty_rate, self.transfer_rate) < 0: raise ValueError("costs cannot be negative")
        if not 0 < self.max_participation_rate <= 1: raise ValueError("participation rate must be in (0, 1]")

def assess_daily_fill(signal_date: str, entry_date: str, row: Mapping[str, Any] | None, *, board: str, side: str = "BUY", t_plus_one: bool = True, model: ExecutionModel | None = None, quantity: float = 1.0) -> dict[str, Any]:
    model = model or ExecutionModel()
    if side not in {"BUY", "SELL"}: raise ValueError("side must be BUY or SELL")
    if quantity <= 0: raise ValueError("quantity must be positive")
    if row is None: return {"status":"NO_FILL","reason":"missing_execution_bar","fill_price":None,"quantity":0.0,"model":asdict(model)}
    status = str(row.get("status") or "").strip().upper()
    def flag(value):
        return value is True or str(value).strip().lower() in {"1", "true", "yes", "y"}
    if flag(row.get("is_suspended")) or status in {"SUSPENDED", "HALTED"}:
        return {"status":"NO_FILL","reason":"suspended_or_halted","fill_price":None,"quantity":0.0,"model":asdict(model)}
    if flag(row.get("is_delisted")) or status == "DELISTED":
        return {"status":"NO_FILL","reason":"delisted","fill_price":None,"quantity":0.0,"model":asdict(model)}
    if flag(row.get("corporate_action")):
        return {"status":"NO_FILL","reason":"corporate_action_review_required","fill_price":None,"quantity":0.0,"model":asdict(model)}
    def number(k):
        try:
            v=float(row.get(k)); return v if v == v and abs(v) != float("inf") else None
        except (TypeError,ValueError): return None
    op,hi,lo,cl,vol=(number(k) for k in ("open","high","low","close","volume"))
    if (any(v is None for v in (op,hi,lo,cl,vol)) or min(op,hi,lo,cl) <= 0
            or vol < 0 or hi < lo or hi < max(op, cl) or lo > min(op, cl)):
        return {"status":"NO_FILL","reason":"invalid_or_suspended_bar","fill_price":None,"quantity":0.0,"model":asdict(model)}
    if t_plus_one and side == "SELL" and entry_date == signal_date:
        return {"status":"NO_FILL","reason":"T_PLUS_ONE_RESTRICTION","fill_price":None,"quantity":0.0,"model":asdict(model)}
    is_st = "ST" in str(row.get("name","")).upper() or str(row.get("isST","")) == "1"
    limit_pct = 0.20 if board in {"star","chinext"} else (0.05 if is_st else 0.10)
    prev = number("previous_close")
    if prev and prev > 0:
        cap = round(prev * (1 + limit_pct) + 1e-9, 2) if side == "BUY" else round(prev * (1-limit_pct)+1e-9,2)
        locked = hi == lo == cl and ((side == "BUY" and cl >= cap-.011) or (side == "SELL" and cl <= cap+.011))
        if locked: return {"status":"NO_FILL","reason":"one_price_limit_lock","fill_price":None,"quantity":0.0,"model":asdict(model)}
    if vol <= 0: return {"status":"NO_FILL","reason":"zero_volume","fill_price":None,"quantity":0.0,"model":asdict(model)}
    fill_qty=min(quantity, vol*model.max_participation_rate)
    if fill_qty <= 0: return {"status":"NO_FILL","reason":"insufficient_liquidity","fill_price":None,"quantity":0.0,"model":asdict(model)}
    raw=op
    slip=model.slippage_bps/10000
    price=raw*(1+slip if side=="BUY" else 1-slip)
    return {"status":"FILLED" if fill_qty >= quantity else "PARTIAL_FILL","reason":"daily_open_proxy","fill_price":round(price,6),"quantity":fill_qty,"unfilled_quantity":max(0.0,quantity-fill_qty),"gross_price":raw,"model":asdict(model),"execution_is_proxy":True}


def net_return_after_costs(entry_price: float | None, exit_price: float | None, *, model: ExecutionModel | None = None) -> float | None:
    """Round-trip return after symmetric slippage and configured fees."""
    model=model or ExecutionModel()
    if entry_price is None or exit_price is None or entry_price <= 0 or exit_price <= 0: return None
    slip=model.slippage_bps/10000
    buy=float(entry_price)*(1+slip); sell=float(exit_price)*(1-slip)
    buy_cost=buy*(1+model.commission_rate+model.transfer_rate)
    proceeds=sell*(1-model.commission_rate-model.transfer_rate-model.stamp_duty_rate)
    return proceeds/buy_cost-1
