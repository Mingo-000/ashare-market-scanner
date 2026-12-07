
"""Fail-closed point-in-time membership and relative-strength utilities."""
from __future__ import annotations
import math
from statistics import mean, median
from typing import Any, Iterable, Mapping

def validate_membership_history(rows: Iterable[Mapping[str,Any]], *, as_of: str) -> dict[str,Any]:
    members=[]; rejected=[]
    for row in rows:
        start=str(row.get("effective_from","")); end=str(row.get("effective_to","9999-12-31"))
        if not start:
            rejected.append({"row":dict(row),"reason":"missing_effective_from"}); continue
        if start <= as_of <= end: members.append(dict(row))
    return {"as_of":as_of,"members":members,"rejected_count":len(rejected),"rejected":rejected,"point_in_time_valid":len(rejected)==0}

def require_point_in_time_membership(rows: Iterable[Mapping[str,Any]], *, as_of: str) -> list[dict[str,Any]]:
    result=validate_membership_history(rows,as_of=as_of)
    if not result["point_in_time_valid"]: raise RuntimeError("BLOCKED_POINT_IN_TIME_MEMBERSHIP_UNVERIFIED")
    return result["members"]

def sector_relative_strength(membership_history: Iterable[Mapping[str,Any]], stock_returns: Mapping[str,float], *, as_of: str) -> dict[str,Any]:
    members=require_point_in_time_membership(membership_history,as_of=as_of)
    groups={}
    for row in members:
        code=str(row.get("code","")); sector=str(row.get("sector",row.get("concept","")))
        try: value=float(stock_returns[code])
        except (KeyError,TypeError,ValueError): continue
        if not math.isfinite(value) or not sector or not code: continue
        groups.setdefault(sector,[]).append((code,value))
    result={}
    for sector,items in sorted(groups.items()):
        values=[v for _,v in items]; avg=mean(values)
        result[sector]={"member_count":len(items),"mean_return":avg,"median_return":median(values),"members":[{"code":code,"return":value,"relative_to_sector_mean":value-avg} for code,value in sorted(items)]}
    return {"as_of":as_of,"sectors":result,"point_in_time_only":True}
