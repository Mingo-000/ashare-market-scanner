"""Forward event labeling and execution proxies for daily_v3 research only."""
from __future__ import annotations

SLIP_BPS=10
COMMISSION=0.0003
STAMP=0.0005
TRANSFER=0.00001


def limit_pct(row,board):
    name=str(row.get("name","")).upper()
    if board in ("star","chinext"): return .20
    return .05 if "ST" in name else .10


def is_limit_up(row,prev_close,board):
    try: close=float(row.get("close"))
    except (TypeError,ValueError): return False
    return close>=round(prev_close*(1+limit_pct(row,board))+1e-9,2)-.011


def net_return(entry,exit_price):
    if entry is None or exit_price is None or entry<=0: return None
    buy=entry*(1+SLIP_BPS/10000)
    sell=exit_price*(1-SLIP_BPS/10000)
    return (sell*(1-COMMISSION-TRANSFER-STAMP))/(buy*(1+COMMISSION+TRANSFER))-1


def _number(row,key):
    try:
        value=float(row.get(key,""))
        return value if value==value and abs(value)!=float("inf") else None
    except (TypeError,ValueError,AttributeError):
        return None


def attach_forward_labels(features,board_data,dates):
    """Attach future execution-path facts and 1/2/3/5-session return labels."""
    labeled=[]
    for feature in features:
        board,code,day=feature["board"],feature["code"],feature["date"]
        byday=board_data[board][code]
        i=feature["day_index"]
        close=feature["close"]
        limit_up=is_limit_up({"name":feature["name"],"close":close},feature["previous_close"],board)
        nextday=dates[i+1] if i+1<len(dates) else None
        nr=byday.get(nextday) if nextday else None
        gap=None; nextbuy=False; nextentry=None; reason="no_next_day_bar"
        if nr:
            no=_number(nr,"open"); nh=_number(nr,"high")
            nl=_number(nr,"low"); nc=_number(nr,"close")
            if no is not None:
                gap=(no/close-1)*100
                cap=round(close*(1+limit_pct(nr,board))+1e-9,2)
                one=nh is not None and nl is not None and nc is not None and nh==nl==nc and nc>=cap-.011
                if gap>0 and not one:
                    nextbuy=True; nextentry=no; reason="daily_bar_open_fill_proxy"
                elif one: reason="one_price_limit_up_unfillable"
                else: reason="not_positive_gap"
        base={**feature,"limit_up_close":limit_up,"next_gap_pct":gap,
              "next_buy_eligible":nextbuy,"next_buy_reason":reason}
        if not limit_up:
            event={**base,"path":"same_day_close","entry_price":close,"entry_index":i}
            for h in (1,2,3,5):
                ex=byday.get(dates[i+h]) if i+h<len(dates) else None
                exit_price=_number(ex,"close") if ex else None
                event["net_%dd_pct"%h]=100*net_return(close,exit_price) if exit_price else None
            labeled.append(event)
        elif nextbuy:
            event={**base,"path":"limit_up_next_open","entry_price":nextentry,"entry_index":i+1}
            for h in (1,2,3,5):
                ex=byday.get(dates[i+1+h]) if i+1+h<len(dates) else None
                exit_price=_number(ex,"close") if ex else None
                event["net_%dd_pct"%h]=100*net_return(nextentry,exit_price) if exit_price else None
            labeled.append(event)
    return labeled
