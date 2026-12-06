"""Analysis-only features and A/B tags for the daily_v3 research pipeline.

No forward prices, return labels, trade paths, ranking profiles or parameter
search are computed here. Inputs are already-loaded historical daily rows.
"""
from __future__ import annotations

from collections import defaultdict
from ashare.features.daily_price import candle_metrics, daily_return_pct, deviation_pct, moving_average_with_signal
from ashare.features.volume import previous_volume_vs_prior3_average, volume_ratio
from ashare.features.market_breadth import (
    legacy_amount_change_pct, legacy_five_session_trend,
    market_return_summary, mean_volume_ratio,
)
from ashare.analysis.patterns import evaluate_ab_daily_rows

BOARDS=("main_sh","main_sz","star","chinext")


def n(row,key,default=None):
    try:
        x=float(row.get(key,""))
        import math
        return x if math.isfinite(x) else default
    except (TypeError,ValueError,AttributeError):
        return default


def build_market_context(board_data,dates):
    contexts={}; context_rows=[]
    for i,day in enumerate(dates):
        prevday=dates[i-1] if i else None
        all_returns=[]; all_vol=[]
        board_values={}
        for board in BOARDS:
            returns=[]; volratios=[]; amount=0.0; old_amount=0.0
            stocks=board_data[board]
            for byday in stocks.values():
                row=byday.get(day); old=byday.get(prevday) if prevday else None
                if not row: continue
                a=n(row,"amount")
                if a is not None: amount+=a
                if old:
                    oa=n(old,"amount")
                    if oa is not None: old_amount+=oa
                    c=n(row,"close"); pc=n(old,"close")
                    v=n(row,"volume"); pv=n(old,"volume")
                    if c is not None and pc and pc>0:
                        r=(c/pc-1)*100; returns.append(r); all_returns.append(r)
                    if v is not None and pv and pv>0:
                        vr=v/pv; volratios.append(vr); all_vol.append(vr)
            summary=market_return_summary(returns)
            adv=summary["breadth_pct"]
            med=summary["median_return_pct"]
            mean=summary["mean_return_pct"]
            try:
                meanvol=mean_volume_ratio(volratios)
            except ValueError:
                # Preserve the old arithmetic mean for zero/negative vendor values.
                meanvol=sum(volratios)/len(volratios) if volratios else 1
            amount_change=legacy_amount_change_pct([amount],[old_amount])
            # 5-session board trend uses only bars available through this signal date.
            daily_return_windows=[]
            if i>=4:
                for d in dates[i-4:i+1]:
                    dayrets=[]
                    for byday in stocks.values():
                        rr=byday.get(d)
                        # Use previous common session for the return.
                        j=dates.index(d)
                        pr=byday.get(dates[j-1]) if j>0 else None
                        if rr and pr:
                            cc=n(rr,"close"); pp=n(pr,"close")
                            if cc is not None and pp and pp>0: dayrets.append((cc/pp-1)*100)
                    daily_return_windows.append(dayrets)
            try:
                trend5=legacy_five_session_trend(daily_return_windows)
            except ValueError:
                med_hist=[sorted(x)[len(x)//2] for x in daily_return_windows if x]
                trend5=sum(med_hist)/len(med_hist) if med_hist else 0
            board_values[board]={"breadth":adv,"median_return":med,"mean_return":mean,
                                 "volume_ratio":meanvol,"amount_change":amount_change,"trend5":trend5,
                                 "stocks":len(returns)}
            context_rows.append({"date":day,"scope":board,**board_values[board]})
        market_summary=market_return_summary(all_returns)
        adv=market_summary["breadth_pct"]
        allmed=market_summary["median_return_pct"]
        allmean=market_summary["mean_return_pct"]
        try:
            allvr=mean_volume_ratio(all_vol)
        except ValueError:
            allvr=sum(all_vol)/len(all_vol) if all_vol else 1
        contexts[day]={"boards":board_values,"market_breadth":adv,"market_median_return":allmed,
                       "market_mean_return":allmean,"market_volume_ratio":allvr}
        context_rows.append({"date":day,"scope":"all_four_boards","breadth":adv,
                             "median_return":allmed,"mean_return":allmean,
                             "volume_ratio":allvr,"amount_change":None,"trend5":None,
                             "stocks":market_summary["valid_stock_count"]})
    return contexts,context_rows


def build_daily_features(board_data,dates,contexts):
    """Build signal-date stock features and A/B tags; never read future rows."""
    features=[]
    for i,day in enumerate(dates[5:],start=5):
        ctx=contexts[day]
        for board in BOARDS:
            bctx=ctx["boards"][board]
            for code,byday in board_data[board].items():
                row=byday.get(day)
                if not row: continue
                name=str(row.get("name",""))
                if "ST" in name.upper() or "退" in name: continue
                prior=[byday.get(dates[j]) for j in range(i-5,i)]
                if any(x is None for x in prior): continue
                op,hi,lo,cl,vol=(n(row,k) for k in ("open","high","low","close","volume"))
                pc=n(prior[-1],"close"); pv=n(prior[-1],"volume")
                if None in (op,hi,lo,cl,vol,pc,pv) or hi<=lo or vol<=0 or pc<=0 or pv<=0: continue
                vols=[n(x,"volume") for x in prior]
                closes=[n(x,"close") for x in prior]
                highs=[n(x,"high") for x in prior]; lows=[n(x,"low") for x in prior]
                if any(x is None for x in vols+closes+highs+lows): continue
                try:
                    ma5=moving_average_with_signal(closes[-4:],cl,window=5)
                    dev=deviation_pct(cl,ma5) if ma5>0 else 999
                    candle=candle_metrics(op,hi,lo,cl)
                    closepos=candle["close_position"]
                    upper=candle["upper_shadow_ratio"]
                except ValueError:
                    ma5=(sum(closes[-4:])+cl)/5
                    dev=(cl/ma5-1)*100 if ma5>0 else 999
                    closepos=(cl-lo)/(hi-lo)
                    upper=(hi-max(op,cl))/(hi-lo)
                try:
                    vr=volume_ratio(vol,pv)
                except ValueError:
                    vr=vol/pv
                prev3=sum(vols[-4:-1])/3
                if prev3>0:
                    try:
                        shrink=previous_volume_vs_prior3_average(vols[-4:])
                    except ValueError:
                        shrink=vols[-1]/prev3
                else:
                    shrink=999
                try:
                    dayret=daily_return_pct(cl,pc)
                except ValueError:
                    dayret=(cl/pc-1)*100
                ab=evaluate_ab_daily_rows(
                    prior, signal_close=cl, close_position=closepos,
                    a_close_position_min=.60, b_close_position_min=.70,
                    b_range_max_pct=12.0,
                )
                features.append({
                    "date":day,"day_index":i,"board":board,"code":code,"name":name,
                    "open":op,"high":hi,"low":lo,"close":cl,"volume":vol,
                    "previous_close":pc,"day_return_pct":dayret,
                    "volume_ratio":vr,"prev_volume_shrink":shrink,
                    "ma5":ma5,"ma5_deviation_pct":dev,"upper_shadow":upper,
                    "close_position":closepos,"prior5_range_pct":ab["prior5_range_pct"],
                    "pattern_A":ab["pattern_a"],"pattern_B":ab["pattern_b"],
                    "board_breadth":bctx["breadth"],"board_median_return":bctx["median_return"],
                    "board_mean_return":bctx["mean_return"],"board_volume_ratio":bctx["volume_ratio"],
                    "board_amount_change_pct":bctx["amount_change"],"board_trend5_pct":bctx["trend5"],
                    "market_breadth":ctx["market_breadth"],"market_median_return":ctx["market_median_return"],
                    "market_mean_return":ctx["market_mean_return"],"market_volume_ratio":ctx["market_volume_ratio"],
                })
    return features
