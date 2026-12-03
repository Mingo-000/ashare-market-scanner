#!/usr/bin/env python3
"""V3 parameter search: separate same-day and limit-up-next-open paths."""
import csv, json, math, os, random
from pathlib import Path
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor

BOARDS=("main_sh","main_sz","star","chinext")
SLIP_BPS=10
COMMISSION=0.0003
STAMP=0.0005
TRANSFER=0.00001
ROOT=Path(__file__).resolve().parent
OUT=ROOT/"output"/"hybrid_55day_v3"
OUT.mkdir(parents=True,exist_ok=True)
WORKER_EVENTS=None
WORKER_DATES=None
WORKER_SPLIT=None

PROFILES={
 "balanced":{"close":.18,"volume":.15,"shrink":.15,"dev":.15,"shadow":.10,"ret":.10,"board":.07,"market":.04,"sector":.06,"gap":0},
 "momentum":{"close":.15,"volume":.10,"shrink":.05,"dev":.10,"shadow":.05,"ret":.18,"board":.18,"market":.09,"sector":.06,"gap":.04},
 "quality":{"close":.18,"volume":.10,"shrink":.20,"dev":.10,"shadow":.18,"ret":.05,"board":.09,"market":.04,"sector":.06,"gap":0},
 "board_follow":{"close":.14,"volume":.10,"shrink":.10,"dev":.10,"shadow":.05,"ret":.10,"board":.23,"market":.11,"sector":.07,"gap":0},
 "gap_select":{"close":.15,"volume":.09,"shrink":.10,"dev":.10,"shadow":.05,"ret":.10,"board":.13,"market":.09,"sector":.04,"gap":.15}
}

def read_csv(path):
    with path.open(newline="",encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))

def write_csv(path,rows):
    if not rows:
        path.write_text("no_data\n",encoding="utf-8"); return
    fields=[]
    for r in rows:
        for k in r:
            if k not in fields: fields.append(k)
    with path.open("w",newline="",encoding="utf-8-sig") as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction="ignore")
        w.writeheader(); w.writerows(rows)

def n(row,key,default=None):
    try:
        x=float(row.get(key,""))
        return x if math.isfinite(x) else default
    except (TypeError,ValueError,AttributeError):
        return default

def pct(x):
    return max(0.0,min(1.0,x))

def limit_pct(row,board):
    name=str(row.get("name","")).upper()
    if board in ("star","chinext"): return .20
    return .05 if "ST" in name else .10

def is_limit_up(row,prev_close,board):
    close=n(row,"close")
    return close is not None and close>=round(prev_close*(1+limit_pct(row,board))+1e-9,2)-.011

def net_return(entry,exit_price):
    if entry is None or exit_price is None or entry<=0: return None
    buy=entry*(1+SLIP_BPS/10000)
    sell=exit_price*(1-SLIP_BPS/10000)
    return (sell*(1-COMMISSION-TRANSFER-STAMP))/(buy*(1+COMMISSION+TRANSFER))-1

def load():
    board_data={}; date_sets=[]
    for board in BOARDS:
        folder=ROOT/"data"/"boards"/board/"daily"
        files=sorted(folder.glob("*.csv"))
        if not files: raise RuntimeError("No daily files for "+board)
        date_map={p.stem:p for p in files}; date_sets.append(set(date_map))
        stocks=defaultdict(dict)
        for p in files:
            rows=read_csv(p)
            if not rows: raise RuntimeError("Empty daily file: "+str(p))
            required={"date","code","open","high","low","close","volume","amount"}
            missing=required-set(rows[0])
            if missing: raise RuntimeError("Missing columns in %s: %s"%(p,sorted(missing)))
            for r in rows:
                code=r.get("code","").strip(); day=r.get("date","").strip()
                if not code or not day: raise RuntimeError("Blank code/date in "+str(p))
                stocks[code][day]=r
        board_data[board]=stocks
    common=sorted(set.intersection(*date_sets))
    if len(common)<126: raise RuntimeError("Need 126 common dates, found %d"%len(common))
    return board_data,common[-126:]

def load_sector_context(dates):
    """Load date-aligned industry/concept aggregates; never infer historical constituents."""
    root=ROOT/"data"/"market_context"/"eastmoney_sectors"
    result={}
    for day in dates:
        kp=root/"daily"/(day+".csv")
        fp=root/"capital_flow"/(day+".csv")
        if not kp.exists() or not fp.exists():
            raise RuntimeError("Missing sector/concept context file for "+day)
        krows=read_csv(kp); frows=read_csv(fp)
        day_stats={}
        for sector_type,prefix in (("industry","industry"),("concept","concept")):
            rows=[r for r in krows if r.get("sector_type")==sector_type]
            changes=[n(r,"change_pct") for r in rows]
            changes=[x for x in changes if x is not None]
            if not changes:
                raise RuntimeError("No "+sector_type+" index rows for "+day)
            ordered=sorted(changes)
            top_n=max(1,int(math.ceil(len(ordered)*0.10)))
            breadth=100.0*sum(x>0 for x in changes)/len(changes)
            flow_rows=[r for r in frows if r.get("sector_type")==sector_type]
            flow=sum(n(r,"main_net_inflow",0.0) or 0.0 for r in flow_rows)
            amount=sum(n(r,"amount",0.0) or 0.0 for r in rows)
            flow_pct=100.0*flow/amount if amount>0 else 0.0
            day_stats[prefix+"_breadth_pct"]=breadth
            day_stats[prefix+"_median_return_pct"]=ordered[len(ordered)//2]
            day_stats[prefix+"_top10_return_pct"]=sum(ordered[-top_n:])/top_n
            day_stats[prefix+"_main_flow_ratio_pct"]=flow_pct
            day_stats[prefix+"_sector_count"]=len(changes)
            day_stats[prefix+"_flow_sector_count"]=len(flow_rows)
        result[day]=day_stats
    return result

def build_context(board_data,dates):
    sector_by_date=load_sector_context(dates)
    contexts={}; context_rows=[]
    for i,day in enumerate(dates):
        prevday=dates[i-1] if i else None
        all_returns=[]; all_vol=[]; all_amount=[]; prev_amount=[]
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
            adv=100*sum(x>0 for x in returns)/len(returns) if returns else 0
            med=sorted(returns)[len(returns)//2] if returns else 0
            mean=sum(returns)/len(returns) if returns else 0
            meanvol=sum(volratios)/len(volratios) if volratios else 1
            amount_change=(amount/old_amount-1)*100 if old_amount>0 else 0
            # 5-session board trend uses only bars available through this signal date.
            med_hist=[]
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
                    if dayrets:
                        dayrets.sort(); med_hist.append(dayrets[len(dayrets)//2])
            trend5=sum(med_hist)/len(med_hist) if med_hist else 0
            board_values[board]={"breadth":adv,"median_return":med,"mean_return":mean,
                                 "volume_ratio":meanvol,"amount_change":amount_change,"trend5":trend5,
                                 "stocks":len(returns)}
            context_rows.append({"date":day,"scope":board,**board_values[board]})
        if all_returns:
            ar=sorted(all_returns); adv=100*sum(x>0 for x in all_returns)/len(all_returns)
            allmed=ar[len(ar)//2]; allmean=sum(all_returns)/len(all_returns)
            allvr=sum(all_vol)/len(all_vol) if all_vol else 1
        else: adv=allmed=allmean=0; allvr=1
        contexts[day]={"boards":board_values,"market_breadth":adv,"market_median_return":allmed,
                       "market_mean_return":allmean,"market_volume_ratio":allvr,**sector_by_date[day]}
        context_rows.append({"date":day,"scope":"all_four_boards","breadth":adv,
                             "median_return":allmed,"mean_return":allmean,
                             "volume_ratio":allvr,"amount_change":None,"trend5":None,
                             "stocks":len(all_returns)})
        context_rows.append({"date":day,"scope":"industry_concept_aggregate",**sector_by_date[day]})
    return contexts,context_rows

def build_events(board_data,dates,contexts):
    events=[]; date_index={d:i for i,d in enumerate(dates)}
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
                ma5=(sum(closes[-4:])+cl)/5
                dev=(cl/ma5-1)*100 if ma5>0 else 999
                vr=vol/pv
                prev3=sum(vols[-4:-1])/3
                shrink=vols[-1]/prev3 if prev3>0 else 999
                closepos=(cl-lo)/(hi-lo)
                upper=(hi-max(op,cl))/(hi-lo)
                dayret=(cl/pc-1)*100
                weak=closes[-1]<closes[0] and sum(vols[-2:])/2<sum(vols[:3])/3
                a=weak and closepos>=.60
                prior_range=(max(highs)-min(lows))/max(sum(closes)/5,.01)*100
                contract=sum(vols[-2:])/2<sum(vols[:3])/3
                b=prior_range<=12 and contract and cl>=sum(closes)/5 and closepos>=.70
                lim=is_limit_up(row,pc,board)
                nextday=dates[i+1] if i+1<len(dates) else None
                nr=byday.get(nextday) if nextday else None
                gap=None; nextbuy=False; nextentry=None; reason="no_next_day_bar"
                if nr:
                    no=n(nr,"open"); nh=n(nr,"high"); nl=n(nr,"low"); nc=n(nr,"close")
                    if no is not None:
                        gap=(no/cl-1)*100
                        cap=round(cl*(1+limit_pct(nr,board))+1e-9,2)
                        one=nh is not None and nl is not None and nc is not None and nh==nl==nc and nc>=cap-.011
                        if gap>0 and not one:
                            nextbuy=True; nextentry=no; reason="daily_bar_open_fill_proxy"
                        elif one: reason="one_price_limit_up_unfillable"
                        else: reason="not_positive_gap"
                base={"date":day,"board":board,"code":code,"name":name,"day_return_pct":dayret,
                      "volume_ratio":vr,"prev_volume_shrink":shrink,"ma5_deviation_pct":dev,
                      "upper_shadow":upper,"close_position":closepos,"prior5_range_pct":prior_range,
                      "bullish_candle":cl>op,"close_gt_prev_close":cl>pc,
                      "pattern_A":a,"pattern_B":b,"limit_up_close":lim,
                      "board_breadth":bctx["breadth"],"board_median_return":bctx["median_return"],
                      "board_mean_return":bctx["mean_return"],"board_volume_ratio":bctx["volume_ratio"],
                      "board_amount_change_pct":bctx["amount_change"],"board_trend5_pct":bctx["trend5"],
                      "market_breadth":ctx["market_breadth"],"market_median_return":ctx["market_median_return"],
                      "market_mean_return":ctx["market_mean_return"],"market_volume_ratio":ctx["market_volume_ratio"],
                      **{k:ctx[k] for k in ("industry_breadth_pct","industry_median_return_pct","industry_top10_return_pct",
                           "industry_main_flow_ratio_pct","concept_breadth_pct","concept_median_return_pct",
                           "concept_top10_return_pct","concept_main_flow_ratio_pct")},
                      "next_gap_pct":gap,"next_buy_eligible":nextbuy,"next_buy_reason":reason}
                if not lim:
                    e=base.copy(); e.update({"path":"same_day_close","entry_price":cl,"entry_index":i})
                    for h in (1,2,3,5):
                        ex=byday.get(dates[i+h]) if i+h<len(dates) else None
                        e["net_%dd_pct"%h]=100*net_return(cl,n(ex,"close")) if ex and n(ex,"close") else None
                    events.append(e)
                elif nextbuy:
                    e=base.copy(); e.update({"path":"limit_up_next_open","entry_price":nextentry,"entry_index":i+1})
                    for h in (1,2,3,5):
                        ex=byday.get(dates[i+1+h]) if i+1+h<len(dates) else None
                        e["net_%dd_pct"%h]=100*net_return(nextentry,n(ex,"close")) if ex and n(ex,"close") else None
                    events.append(e)
    return events

def config_pool(path,count=3000):
    rng=random.Random(20261202+(0 if path=="same_day_close" else 100))
    out=[]; seen=set()
    vals={
      "vol_min":[1.1,1.2,1.3,1.5],"vol_max":[2.5,3.0,3.5],
      "shrink_max":[.70,.80,.85],"dev_max":[3,4.5,6],
      "upper_max":[.20,.35,.45],"close_min":[.60,.65,.70,.75],
      "ret_min":[0.0,.25,.5,1.0],"market_min":[0,25,40,55,70],
      "board_min":[0,25,40,55,70],"board_median_min":[-2,-1,0,.5],"board_trend_min":[-2,-.5,0,.5],"board_amount_min":[-25,-10,0,10,25],
      "industry_breadth_min":[0,25,40,55,70],"concept_breadth_min":[0,25,40,55,70],
      "industry_median_min":[-2,-1,0,.5],"concept_median_min":[-2,-1,0,.5],
      "industry_flow_min":[-20,-10,0,10],"concept_flow_min":[-20,-10,0,10],"pattern":["either","A","B"],
      "profile":list(PROFILES),"top_n":[3,5,10]
    }
    for _ in range(count*3):
        c={k:rng.choice(v) for k,v in vals.items()}
        if path=="limit_up_next_open":
            c["gap_min"]=rng.choice([0,.5,1,2,3,4])
            c["gap_max"]=rng.choice([4,5,6,8,10,12])
            if c["gap_max"]<=c["gap_min"]: continue
        else: c["gap_min"]=None; c["gap_max"]=None
        key=tuple(sorted(c.items()))
        if key in seen: continue
        seen.add(key); out.append(c)
        if len(out)>=count: break
    return out

def score_event(e,profile):
    w=PROFILES[profile]
    f={
      "close":pct(e["close_position"]),
      "volume":pct(1-abs(e["volume_ratio"]-1.8)/3.0),
      "shrink":pct((1.15-e["prev_volume_shrink"])/.55),
      "dev":pct(1-abs(e["ma5_deviation_pct"]-2.5)/7),
      "shadow":pct(1-e["upper_shadow"]),
      "ret":pct((e["day_return_pct"]+1)/7),
      "board":pct(.45*e["board_breadth"]/100+.20*(e["board_median_return"]+3)/6+.20*(e["board_trend5_pct"]+3)/6+.15*(e["board_amount_change_pct"]+50)/100),
      "market":pct(.65*e["market_breadth"]/100+.35*(e["market_median_return"]+3)/6),
      "sector":pct(.20*e["industry_breadth_pct"]/100+.20*e["concept_breadth_pct"]/100+
                   .15*(e["industry_median_return_pct"]+3)/6+.15*(e["concept_median_return_pct"]+3)/6+
                   .15*(e["industry_top10_return_pct"]+3)/6+.15*(e["concept_top10_return_pct"]+3)/6),
      "gap":pct(1-abs((e["next_gap_pct"] or 0)-3)/7)
    }
    return sum(w[k]*f[k] for k in w)

def selected_by_day(events,config,path,days):
    groups=defaultdict(list)
    for e in events:
        if e["path"]!=path or e["date"] not in days or e.get("net_1d_pct") is None: continue
        if not e["bullish_candle"] or not e["close_gt_prev_close"]: continue
        if e["volume_ratio"]<config["vol_min"] or e["volume_ratio"]>config["vol_max"]: continue
        if e["prev_volume_shrink"]>config["shrink_max"]: continue
        if e["ma5_deviation_pct"]<0 or e["ma5_deviation_pct"]>config["dev_max"]: continue
        if e["upper_shadow"]>config["upper_max"] or e["close_position"]<config["close_min"]: continue
        if e["day_return_pct"]<config["ret_min"]: continue
        if e["market_breadth"]<config["market_min"] or e["board_breadth"]<config["board_min"]: continue
        if e["board_median_return"]<config["board_median_min"] or e["board_trend5_pct"]<config["board_trend_min"]: continue
        if e["board_amount_change_pct"]<config["board_amount_min"]: continue
        if e["industry_breadth_pct"]<config["industry_breadth_min"] or e["concept_breadth_pct"]<config["concept_breadth_min"]: continue
        if e["industry_median_return_pct"]<config["industry_median_min"] or e["concept_median_return_pct"]<config["concept_median_min"]: continue
        if e["industry_main_flow_ratio_pct"]<config["industry_flow_min"] or e["concept_main_flow_ratio_pct"]<config["concept_flow_min"]: continue
        mode=config["pattern"]
        if mode=="either" and not (e["pattern_A"] or e["pattern_B"]): continue
        if mode=="A" and not e["pattern_A"]: continue
        if mode=="B" and not e["pattern_B"]: continue
        if mode=="none" and (e["pattern_A"] or e["pattern_B"]): continue
        if path=="limit_up_next_open":
            gap=e["next_gap_pct"]
            if gap is None or gap<config["gap_min"] or gap>=config["gap_max"]: continue
        groups[e["date"]].append((score_event(e,config["profile"]),e))
    chosen={}
    for d,items in groups.items():
        items.sort(key=lambda z:(-z[0],z[1]["code"]))
        chosen[d]=[e for _,e in items[:config["top_n"]]]
    return chosen

def portfolio_metrics(chosen,days):
    nav=1.0; peak=1.0; maxdd=0.0; daily=[]; trades=0
    for d in days:
        picks=chosen.get(d,[])
        if not picks: continue
        vals=[e["net_1d_pct"] for e in picks if e.get("net_1d_pct") is not None]
        if not vals: continue
        r=sum(vals)/len(vals); nav*=1+r/100; peak=max(peak,nav)
        dd=(nav/peak-1)*100; maxdd=min(maxdd,dd)
        daily.append(r); trades+=len(vals)
    wins=sum(x>0 for x in daily); gains=sum(x for x in daily if x>0); losses=-sum(x for x in daily if x<0)
    return {"trade_days":len(daily),"trades":trades,"avg_picks_per_trade_day":round(trades/len(daily),3) if daily else 0,
            "daily_win_rate_pct":round(100*wins/len(daily),2) if daily else None,
            "mean_daily_net_pct":round(sum(daily)/len(daily),4) if daily else None,
            "profit_factor":round(gains/losses,4) if losses else (None if not gains else 99),
            "total_compound_return_pct":round((nav-1)*100,3),
            "max_drawdown_pct":round(maxdd,3)}

def init_worker(events,dates,split):
    global WORKER_EVENTS,WORKER_DATES,WORKER_SPLIT
    WORKER_EVENTS=events; WORKER_DATES=dates; WORKER_SPLIT=split

def eval_config(config):
    path=config["path"]
    train=WORKER_DATES[:WORKER_SPLIT]; test=WORKER_DATES[WORKER_SPLIT:]
    chosen_train=selected_by_day(WORKER_EVENTS,config,path,set(train))
    chosen_test=selected_by_day(WORKER_EVENTS,config,path,set(test))
    mt=portfolio_metrics(chosen_train,train); mo=portfolio_metrics(chosen_test,test)
    if mt["trades"]<25 or mt["trade_days"]<10: objective=-999
    else:
        pf=min(mt["profit_factor"] if mt["profit_factor"] is not None else 0,5)
        objective=(mt["mean_daily_net_pct"] or -10)+.25*(pf-1)+.01*((mt["daily_win_rate_pct"] or 0)-50)-.03*abs(mt["max_drawdown_pct"] or 0)
    return {**config,"train_objective":round(objective,5),
            **{"train_"+k:v for k,v in mt.items()},**{"test_"+k:v for k,v in mo.items()}}

def main():
    board_data,dates=load()
    contexts,context_rows=build_context(board_data,dates)
    events=build_events(board_data,dates,contexts)
    signal_dates=dates[5:]
    split=max(60,int(len(signal_dates)*0.70))
    if len(signal_dates)<=split+5: raise RuntimeError("Not enough signal dates for train/test split")
    all_results=[]
    worker_count=max(1,min(4,os.cpu_count() or 2))
    for path in ("same_day_close","limit_up_next_open"):
        configs=config_pool(path,3000)
        for c in configs: c["path"]=path
        print("Evaluating %s: %d parameter sets with %d workers"%(path,len(configs),worker_count),flush=True)
        with ProcessPoolExecutor(max_workers=worker_count,initializer=init_worker,
                                 initargs=(events,signal_dates,split)) as pool:
            results=list(pool.map(eval_config,configs,chunksize=8))
        results.sort(key=lambda x:x["train_objective"],reverse=True)
        all_results.extend(results)
        write_csv(OUT/("v3_"+path+"_top_results.csv"),results[:500])
    best={}
    for path in ("same_day_close","limit_up_next_open"):
        candidates=[x for x in all_results if x["path"]==path and x["train_objective"]>-900]
        if not candidates: continue
        best[path]=candidates[0]
    daily_rows=[]
    for path,cfg in best.items():
        chosen=selected_by_day(events,cfg,path,set(signal_dates[split:]))
        for d in signal_dates[split:]:
            picks=chosen.get(d,[])
            daily_rows.append({"path":path,"date":d,"selected_count":len(picks),
                               "mean_net_1d_pct":round(sum(x["net_1d_pct"] for x in picks)/len(picks),4) if picks else None,
                               "codes":";".join(x["code"] for x in picks)})
    write_csv(OUT/"v3_oos_daily_picks.csv",daily_rows)
    write_csv(OUT/"v3_board_market_context.csv",context_rows)
    summary={"data_window":[dates[0],dates[-1]],"signal_dates":len(signal_dates),
             "train_dates":signal_dates[:split],"test_dates":signal_dates[split:],
             "event_count_by_path":{p:sum(e["path"]==p for e in events) for p in ("same_day_close","limit_up_next_open")},
             "parameter_sets_per_path":3000,"parallel_workers":worker_count,"lookback_sessions":126,
             "cost_assumption":"10bps slippage each side; commission 0.03% each side; stamp duty 0.05% sell; transfer 0.001% each side",
             "selection_rule":"rank by training-window composite only; final 30 percent of signal dates are untouched out-of-sample",
             "best_by_path":best,
             "data_limits":["Four-board breadth/median return/volume and amount-turnover changes are cross-sectional proxies, not official index or net fund-flow data.",
                            "Industry/concept features are daily market-wide aggregates; no historical constituent mapping exists, so these are not stock-specific sector labels.",
                            "Full-session daily volume ratio is not equivalent to the 14:45 cumulative volume ratio; this is a daily-proxy backtest.",
                            "Daily bars cannot verify intraday opening acceptance or actual executable fills."]}
    (OUT/"v3_summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf-8")
    report=["# A股动态参数优化 V3","",
      "- 数据窗口：%s 至 %s；信号日 %d 天"%(dates[0],dates[-1],len(signal_dates)),
      "- 参数搜索：每条路径 3,000 组，合计 6,000 组；并行 worker：%d"%worker_count,
      "- 训练集：前 %d 个信号日；样本外测试集：最后 %d 个信号日（不参与参数选择）"%(split,len(signal_dates)-split),
      "- 目标函数同时考虑训练集日均净收益、日胜率、Profit Factor 和最大回撤；另设最少交易数门槛。",
      "- 两条交易路径分别优化，不混合排名。成本按双边佣金、卖出印花税、过户费及每边10bps滑点估算。",
      "- 本轮使用全天日线成交量代理，不能等同于14:45累计量比；结果用于半年形态研究，不冒充历史尾盘五分钟实盘回放。",
      "- 板块环境使用四板块个股横截面广度、中位涨幅、成交量比、成交额变化和5日中位涨幅趋势；成交额变化不等于资金净流入。",
      "- 已纳入行业/概念日线强弱、上涨广度、前10%强势板块表现及东方财富供应商计算的主力净流入/成交额比值。",
      "- 行业/概念数据为市场级聚合；缺少历史成分映射，不把当前成分股回填为历史成分。资金流为供应商按单笔规模估算，不等于交易所确认的机构净流入。",""]
    for path,cfg in best.items():
        report.extend(["## "+path,"",
          "- 最优训练参数："+json.dumps(cfg,ensure_ascii=False,sort_keys=True),
          "- 样本外：交易日 %s；交易笔数 %s；日胜率 %s%%；日均净收益 %s%%；PF %s；复合收益 %s%%；最大回撤 %s%%"%
          (cfg.get("test_trade_days"),cfg.get("test_trades"),cfg.get("test_daily_win_rate_pct"),
           cfg.get("test_mean_daily_net_pct"),cfg.get("test_profit_factor"),
           cfg.get("test_total_compound_return_pct"),cfg.get("test_max_drawdown_pct")),""])
    report.extend(["## 防止过拟合的说明","",
      "- 最优参数只根据训练集排序，最后20个信号日作为样本外验证。",
      "- 6,000组搜索仍可能产生参数选择偏差；不能把样本外一次结果当作稳定收益保证。",
      "- 后续应增加滚动窗口、更多历史市场阶段、行业/概念历史数据和实际成交约束。","",
      "## 文件","",
      "- v3_same_day_close_top_results.csv：收盘买入路径前500组参数及训练/样本外表现",
      "- v3_limit_up_next_open_top_results.csv：涨停次日开盘路径前500组参数及训练/样本外表现",
      "- v3_oos_daily_picks.csv：最优参数在样本外的每日选股",
      "- v3_board_market_context.csv：四板块及全市场环境代理指标",
      "- v3_summary.json：完整参数和结果汇总"])
    (OUT/"v3_report.md").write_text("\n".join(report)+"\n",encoding="utf-8")
    print("\n".join(report),flush=True)

if __name__=="__main__": main()
