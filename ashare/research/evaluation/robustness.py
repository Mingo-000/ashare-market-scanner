"""Chronological robustness utilities; OOS windows are never selected here."""
from __future__ import annotations
from typing import Any, Iterable, Sequence

def walk_forward_windows(dates: Sequence[str], *, train_size: int, validation_size: int, test_size: int, step: int | None = None, embargo: int = 0) -> list[dict[str, list[str]]]:
    if min(train_size,validation_size,test_size) <= 0 or embargo < 0: raise ValueError("window sizes must be positive and embargo non-negative")
    if list(dates) != sorted(dates) or len(set(dates)) != len(dates):
        raise ValueError("dates must be strictly increasing and unique")
    step = step or test_size
    if step <= 0: raise ValueError("step must be positive")
    out=[]; i=0
    while i+train_size+embargo+validation_size+embargo+test_size <= len(dates):
        a=i+train_size; b=a+embargo; c=b+validation_size; d=c+embargo
        out.append({"train":list(dates[i:a]),"validation":list(dates[b:c]),"test":list(dates[d:d+test_size])})
        i += step
    return out

def cost_stress_scenarios(base_bps: float, increments: Iterable[float] = (0,5,10,20,40)) -> list[dict[str,float]]:
    if base_bps < 0: raise ValueError("base_bps cannot be negative")
    return [{"slippage_bps_each_side":float(base_bps+x),"round_trip_slippage_bps":2*float(base_bps+x)} for x in increments]

def summarize_robustness(results: Sequence[dict[str,Any]], *, metric: str) -> dict[str,Any]:
    values=[float(r[metric]) for r in results if r.get(metric) is not None]
    if not values: return {"count":0,"mean":None,"min":None,"max":None,"positive_fraction":None}
    return {"count":len(values),"mean":sum(values)/len(values),"min":min(values),"max":max(values),"positive_fraction":sum(v>0 for v in values)/len(values)}
