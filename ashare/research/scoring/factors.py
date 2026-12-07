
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

def _average_ranks(values):
    ordered=sorted(enumerate(values),key=lambda item:item[1]); ranks=[0.0]*len(values); i=0
    while i<len(ordered):
        j=i+1
        while j<len(ordered) and ordered[j][1]==ordered[i][1]: j+=1
        rank=(i+1+j)/2
        for k in range(i,j): ranks[ordered[k][0]]=rank
        i=j
    return ranks

def factor_rank_correlation(rows: Iterable[Mapping[str,Any]], *, factor: str, outcome: str) -> dict[str,Any]:
    pairs=[(x,y) for row in rows if (x:=_finite(row.get(factor))) is not None and (y:=_finite(row.get(outcome))) is not None]
    n=len(pairs)
    if n<2: return {"factor":factor,"outcome":outcome,"sample_count":n,"spearman_rho":None}
    rx,ry=_average_ranks([p[0] for p in pairs]),_average_ranks([p[1] for p in pairs])
    mx,my=mean(rx),mean(ry)
    covariance=sum((x-mx)*(y-my) for x,y in zip(rx,ry))
    sx=math.sqrt(sum((x-mx)**2 for x in rx)); sy=math.sqrt(sum((y-my)**2 for y in ry))
    rho=covariance/(sx*sy) if sx and sy else None
    return {"factor":factor,"outcome":outcome,"sample_count":n,"spearman_rho":round(rho,8) if rho is not None else None,"scope":"research_factor_diagnostic"}
