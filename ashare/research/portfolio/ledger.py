"""Deterministic research portfolio ledger; no broker or order integration."""
from __future__ import annotations
from typing import Any, Iterable, Mapping

def equal_weight_daily_ledger(daily_picks: Iterable[Mapping[str,Any]], *, top_n: int, initial_nav: float = 1.0) -> dict[str,Any]:
    if top_n <= 0 or initial_nav <= 0: raise ValueError("top_n and initial_nav must be positive")
    by_day={}
    for row in daily_picks: by_day.setdefault(str(row["date"]),[]).append(dict(row))
    nav=float(initial_nav); peak=nav; rows=[]
    for day,items in sorted(by_day.items()):
        valid=[x for x in items if x.get("net_return_pct") is not None]
        valid.sort(key=lambda x:(-float(x.get("score") or 0),str(x.get("code",""))))
        selected=valid[:top_n]; ret=sum(float(x["net_return_pct"]) for x in selected)/len(selected)/100 if selected else 0.0
        nav*=1+ret; peak=max(peak,nav)
        rows.append({"date":day,"selected_count":len(selected),"selected_codes":[str(x.get("code","")) for x in selected],"daily_return_pct":ret*100,"nav":nav,"drawdown_pct":(nav/peak-1)*100})
    return {"initial_nav":initial_nav,"final_nav":nav,"total_return_pct":(nav/initial_nav-1)*100,"max_drawdown_pct":min((r["drawdown_pct"] for r in rows),default=0.0),"days":rows,"scope":"equal_weight_research_portfolio"}
