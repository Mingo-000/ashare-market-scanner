
"""Deterministic research portfolio ledger and exposure analysis; no broker integration."""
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

def exposure_summary(positions: Iterable[Mapping[str,Any]]) -> dict[str,Any]:
    rows=[]; total=0.0; by_board={}; by_strategy={}; by_stock={}; stock_strategies={}
    for source in positions:
        row=dict(source); value=float(row.get("market_value",0))
        if value < 0: raise ValueError("market_value cannot be negative")
        if not value: continue
        code=str(row.get("code","")); board=str(row.get("board","UNKNOWN")); strategy=str(row.get("strategy_id","UNKNOWN"))
        if not code: raise ValueError("position code is required")
        rows.append(row); total+=value
        by_board[board]=by_board.get(board,0.0)+value
        by_strategy[strategy]=by_strategy.get(strategy,0.0)+value
        by_stock[code]=by_stock.get(code,0.0)+value
        stock_strategies.setdefault(code,set()).add(strategy)
    return {"position_count":len(rows),"gross_exposure":total,"board_weights":{k:v/total for k,v in sorted(by_board.items())} if total else {},"strategy_weights":{k:v/total for k,v in sorted(by_strategy.items())} if total else {},"stock_weights":{k:v/total for k,v in sorted(by_stock.items())} if total else {},"max_stock_concentration":max((v/total for v in by_stock.values()),default=0.0),"overlapping_stock_count":sum(len(v)>1 for v in stock_strategies.values()),"scope":"research_exposure_only"}
