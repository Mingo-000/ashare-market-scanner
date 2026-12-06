#!/usr/bin/env python3
"""V3 parameter search: separate same-day and limit-up-next-open paths."""
import csv, json, math, os, random
from pathlib import Path

from ashare.analysis.daily_v3 import build_market_context, build_daily_features
from ashare.research.backtest.daily_v3 import attach_forward_labels
from ashare.strategies.scoring import score_optimizer_event
from ashare.reporting.files import write_csv_rows, write_json_report
from ashare.reporting.optimizer import render_optimizer_markdown
from ashare.storage.paths import research_root
from ashare.analysis.data_access.daily_bars import load_board_daily_bars, list_board_daily_files
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor

BOARDS=("main_sh","main_sz","star","chinext")
SLIP_BPS=10
COMMISSION=0.0003
STAMP=0.0005
TRANSFER=0.00001
OUT=research_root("hybrid-55day-v3")
WORKER_EVENTS=None
WORKER_DATES=None
WORKER_SPLIT=None

PROFILES={
 "balanced":{"close":.20,"volume":.15,"shrink":.15,"dev":.15,"shadow":.10,"ret":.10,"board":.10,"market":.05,"gap":0},
 "momentum":{"close":.15,"volume":.10,"shrink":.05,"dev":.10,"shadow":.05,"ret":.20,"board":.20,"market":.10,"gap":.05},
 "quality":{"close":.20,"volume":.10,"shrink":.20,"dev":.10,"shadow":.20,"ret":.05,"board":.10,"market":.05,"gap":0},
 "board_follow":{"close":.15,"volume":.10,"shrink":.10,"dev":.10,"shadow":.05,"ret":.10,"board":.25,"market":.15,"gap":0},
 "gap_select":{"close":.15,"volume":.10,"shrink":.10,"dev":.10,"shadow":.05,"ret":.10,"board":.15,"market":.10,"gap":.15}
}

def read_csv(path):
    with path.open(newline="",encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))

def write_csv(path,rows):
    write_csv_rows(path,rows)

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
        date_map=list_board_daily_files(board)
        date_sets.append(set(date_map))
        frame=load_board_daily_bars(board)
        if frame.empty: raise RuntimeError("No daily rows for "+board)
        if "amount" not in frame.columns:
            raise RuntimeError("Missing required amount column for "+board)
        stocks=defaultdict(dict)
        for r in frame.to_dict("records"):
            code=str(r.get("code","")).strip()
            day=str(r.get("date",""))[:10]
            try:
                amount=float(r["amount"])
            except (TypeError,ValueError,KeyError):
                raise RuntimeError("Invalid amount value in "+board+" daily data")
            if not math.isfinite(amount):
                raise RuntimeError("Non-finite amount value in "+board+" daily data")
            r["amount"]=amount
            if not code or not day: raise RuntimeError("Blank code/date in normalized data for "+board)
            stocks[code][day]=r
        board_data[board]=stocks
    common=sorted(set.intersection(*date_sets))
    if len(common)<60: raise RuntimeError("Need 60 common dates, found %d"%len(common))
    return board_data,common[-60:]

def build_context(board_data,dates):
    return build_market_context(board_data,dates)


def build_events(board_data,dates,contexts):
    """Optimizer adapter: analysis features -> backtest labels, no mixed logic."""
    features=build_daily_features(board_data,dates,contexts)
    return attach_forward_labels(features,board_data,dates)

def config_pool(path,count=3000):
    rng=random.Random(20261202+(0 if path=="same_day_close" else 100))
    out=[]; seen=set()
    vals={
      "vol_min":[1.0,1.15,1.3,1.5],"vol_max":[2.5,3.5,4.5,5.5],
      "shrink_max":[.70,.80,.90,1.00],"dev_max":[3,4.5,6,8],
      "upper_max":[.20,.35,.50,.65],"close_min":[.55,.65,.75,.85],
      "ret_min":[-1.0,-.25,.25,1.0],"market_min":[0,25,40,55,70],
      "board_min":[0,25,40,55,70],"board_median_min":[-2,-1,0,.5],"board_trend_min":[-2,-.5,0,.5],"board_amount_min":[-25,-10,0,10,25],"pattern":["either","A","B","none"],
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
    # Compatibility wrapper: profile choice and ranking remain optimizer-owned.
    return score_optimizer_event(e, PROFILES[profile])

def selected_by_day(events,config,path,days):
    groups=defaultdict(list)
    for e in events:
        if e["path"]!=path or e["date"] not in days or e.get("net_1d_pct") is None: continue
        if e["volume_ratio"]<config["vol_min"] or e["volume_ratio"]>config["vol_max"]: continue
        if e["prev_volume_shrink"]>config["shrink_max"]: continue
        if e["ma5_deviation_pct"]<0 or e["ma5_deviation_pct"]>config["dev_max"]: continue
        if e["upper_shadow"]>config["upper_max"] or e["close_position"]<config["close_min"]: continue
        if e["day_return_pct"]<config["ret_min"]: continue
        if e["market_breadth"]<config["market_min"] or e["board_breadth"]<config["board_min"]: continue
        if e["board_median_return"]<config["board_median_min"] or e["board_trend5_pct"]<config["board_trend_min"]: continue
        if e["board_amount_change_pct"]<config["board_amount_min"]: continue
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
    OUT.mkdir(parents=True,exist_ok=True)
    board_data,dates=load()
    contexts,context_rows=build_context(board_data,dates)
    events=build_events(board_data,dates,contexts)
    signal_dates=dates[5:]
    split=35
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
             "parameter_sets_per_path":3000,"parallel_workers":worker_count,
             "cost_assumption":"10bps slippage each side; commission 0.03% each side; stamp duty 0.05% sell; transfer 0.001% each side",
             "selection_rule":"rank by training-window composite only; final 20 signal dates are untouched out-of-sample",
             "best_by_path":best,
             "data_limits":["Four-board breadth/median return/volume and amount-turnover changes are cross-sectional proxies, not official index or net fund-flow data.",
                            "Historical industry/concept constituent mappings and sector/concept daily bars are not present in the current 60-session stock CSV dataset; no concept-level result is claimed.",
                            "Daily bars cannot verify intraday opening acceptance or actual executable fills."]}
    write_json_report(OUT/"v3_summary.json",summary)
    report=render_optimizer_markdown(dates,signal_dates,split,worker_count,best)
    (OUT/"v3_report.md").write_text(report,encoding="utf-8")
    print("\n".join(report),flush=True)

if __name__=="__main__": main()
