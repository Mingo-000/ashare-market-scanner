"""Fail-closed point-in-time membership utilities."""
from __future__ import annotations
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
