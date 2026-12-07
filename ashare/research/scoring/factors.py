"""Single-factor quantile and rank-association diagnostics."""
from __future__ import annotations
import math
from statistics import mean
from typing import Any, Iterable, Mapping

def _finite(v):
    try:
        x=float(v); return x if math.isfinite(x) else None
    except (TypeError,ValueError): return None

def factor_quantiles(rows: Iterable[Mapping[str,Any]], *, factor: str, outcome: str, buckets: int = 5) -> dict[str,Any]:
    if buckets < 2: raise ValueError("buckets must be at least 2")
    pairs=[(x,y) for row in rows if (x:=_finite(row.get(factor))) is not None and (y:=_finite(row.get(outcome))) is not None]
    pairs.sort(key=lambda p:p[0]); n=len(pairs)
    groups=[]
    for i in range(buckets):
        part=pairs[(i*n)//buckets:((i+1)*n)//buckets]
        groups.append({"bucket":i+1,"count":len(part),"factor_min":part[0][0] if part else None,"factor_max":part[-1][0] if part else None,"outcome_mean":mean(y for _,y in part) if part else None})
    return {"factor":factor,"outcome":outcome,"sample_count":n,"buckets":groups,"scope":"research_descriptive_not_strategy_filter"}
