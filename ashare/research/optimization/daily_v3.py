#!/usr/bin/env python3
"""V3 parameter search: separate same-day and limit-up-next-open paths."""
import csv, json, math, os, random
from pathlib import Path

from ashare.analysis.daily_v3 import build_market_context, build_daily_features
from ashare.research.strategies.formal_adapter import build_daily_replay_features, qualify_daily_replay_candidate, candidate_strategy_params
from ashare.research.events.sampling import build_event_cohorts
from ashare.research.backtest.daily_v3 import attach_forward_labels
from ashare.research.optimization.scoring import score_optimizer_event
from ashare.research.runtime import prepare_dataset, fingerprint_source_files
from ashare.research.experiments.registry import start_experiment, finalize_experiment, fail_experiment
from ashare.research.experiments.artifacts import write_artifact_manifest
from ashare.storage.paths import simulations_root
from ashare.strategies.registry import get_strategy
from ashare.reporting.files import write_csv_rows, write_json_report
from ashare.reporting.optimizer import render_optimizer_markdown
from ashare.analysis.data_access.daily_bars import load_board_daily_bars, list_board_daily_files
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor

BOARDS=("main_sh","main_sz","star","chinext")
COMMON_SESSION_WINDOW=120
FEATURE_WARMUP_SESSIONS=5
OOS_SIGNAL_SESSIONS=20
MIN_TRAIN_SIGNAL_SESSIONS=35
OUT=None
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
    safe_rows=[{k:v for k,v in row.items() if not str(k).startswith('_')} for row in rows]
    write_csv_rows(path,safe_rows)

def n(row,key,default=None):
    try:
        x=float(row.get(key,""))
        return x if math.isfinite(x) else default
    except (TypeError,ValueError,AttributeError):
        return default


def select_common_sessions(common_dates,window=COMMON_SESSION_WINDOW):
    """Keep the most recent common trading sessions required by the research window."""
    if len(common_dates)<window:
        raise RuntimeError("Need %d common trading dates, found %d"%(window,len(common_dates)))
    return list(common_dates[-window:])


def split_signal_dates(signal_dates,oos_sessions=OOS_SIGNAL_SESSIONS):
    """Reserve the latest signal sessions as untouched out-of-sample data."""
    split=len(signal_dates)-oos_sessions
    if split<MIN_TRAIN_SIGNAL_SESSIONS:
        raise RuntimeError("Need at least %d training signal dates plus %d out-of-sample dates; found %d"%
                           (MIN_TRAIN_SIGNAL_SESSIONS,oos_sessions,len(signal_dates)))
    return split


def load():
    board_data={}; date_sets=[]; source_files={}
    for board in BOARDS:
        date_map=list_board_daily_files(board)
        source_files[board]=date_map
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
    if len(common)<120:
        raise RuntimeError("Need at least 120 common trading dates, found %d"%len(common))
    # R001 uses the complete available common daily-bar history, not a 120-session cap.
    return board_data,common,fingerprint_source_files(source_files)

def build_context(board_data,dates):
    return build_market_context(board_data,dates)


def build_events(board_data,dates,contexts):
    """Optimizer adapter: analysis features -> backtest labels, no mixed logic."""
    features=build_daily_features(board_data,dates,contexts)
    for feature in features:
        feature['_strategy_features']=build_daily_replay_features(feature,board_data,dates)
    labeled=attach_forward_labels(features,board_data,dates)
    return build_event_cohorts(labeled,event_type='daily_v3')['events']

def config_pool(path,count=3000):
    seed=int(os.getenv("ASHARE_SEARCH_SEED","20261202"))
    rng=random.Random(seed+(0 if path=="same_day_close" else 100))
    out=[]; seen=set()
    vals={
      "vol_min":[1.0,1.15,1.3,1.5],"vol_max":[2.5,3.5,4.5,5.5],
      "shrink_max":[.70,.80,.90,1.00],"dev_max":[3,4.5,6,8],
      "upper_max":[.20,.35,.50,.65],"close_min":[.55,.65,.75,.85],
      "ret_min":[-1.0,-.25,.25,1.0],"market_min":[0,25,40,55,70],
      "board_min":[0,25,40,55,70],"board_median_min":[-2,-1,0,.5],"board_trend_min":[-2,-.5,0,.5],"board_amount_min":[-25,-10,0,10,25],"pattern":["either","A","B"],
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
    """Apply candidate parameters through the formal Strategy API, then research overlays."""
    groups=defaultdict(list)
    strategy_params=candidate_strategy_params(config)
    for e in events:
        if e["path"]!=path or e["date"] not in days or e.get("net_1d_pct") is None: continue
        if e["day_return_pct"]<config["ret_min"]: continue
        if e["market_breadth"]<config["market_min"] or e["board_breadth"]<config["board_min"]: continue
        if e["board_median_return"]<config["board_median_min"] or e["board_trend5_pct"]<config["board_trend_min"]: continue
        if e["board_amount_change_pct"]<config["board_amount_min"]: continue
        if e["close_position"]<config["close_min"]: continue
        if path=="limit_up_next_open":
            gap=e["next_gap_pct"]
            if gap is None or gap<config["gap_min"] or gap>=config["gap_max"]: continue
        qualified=qualify_daily_replay_candidate(e.get("_strategy_features"),config,params=strategy_params)
        if qualified is None: continue
        if config["pattern"]=="A" and not qualified.get("A"): continue
        if config["pattern"]=="B" and not qualified.get("B"): continue
        if config["pattern"]=="either" and not (qualified.get("A") or qualified.get("B")): continue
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
    board_data,dates,source_versions=load()
    signal_dates=dates[FEATURE_WARMUP_SESSIONS:]
    split=split_signal_dates(signal_dates)
    board_records={board:[row for by_day in board_data[board].values() for row in by_day.values()] for board in BOARDS}
    prepared=prepare_dataset(dataset_id="hybrid-120session-v3",board_records=board_records,
        source_versions={**source_versions,"analysis_daily_loader":"ashare.analysis.data_access.daily_bars","window":"120-common-sessions"},
        start_date=dates[0],end_date=dates[-1],data_families=("daily_bars","amount_turnover"),point_in_time_policy="signal-date-only; forward-labels-separated")
    strategy=get_strategy("daily_replay")
    import hashlib
    search_seed=int(os.getenv("ASHARE_SEARCH_SEED","20261202"))
    parameter_sets=int(os.getenv("ASHARE_PARAMETER_SETS","3000"))
    candidate_space_sha=hashlib.sha256(json.dumps({"profiles":PROFILES,"search_seed":search_seed,"parameter_sets_per_path":parameter_sets},sort_keys=True).encode()).hexdigest()
    experiment=start_experiment("hybrid-120session-v3",metadata={
        "dataset_manifest_sha256":prepared["manifest_sha256"],"strategy_id":"daily_replay",
        "strategy_version":strategy.version,"parameter_version":"research_candidate_space_v1",
        "parameter_sha256":candidate_space_sha,"execution_model_version":"daily_v3_daily_bar_proxy_v1",
        "date_range":[dates[0],dates[-1]],"readiness":prepared["readiness"],"random_seed":search_seed,
        "train_window":"first %d signal sessions"%split,
        "out_of_sample_window":"last %d signal sessions"%(len(signal_dates)-split)})
    try:
        out=experiment["output_dir"]
        (out/"dataset_manifest.json").write_text(json.dumps({**prepared["manifest"].payload(),"sha256":prepared["manifest_sha256"],"readiness":prepared["readiness"],"diagnostics":prepared["diagnostics"]},ensure_ascii=False,indent=2,default=str),encoding="utf-8")
        if prepared["readiness"]["status"]=="BLOCKED":
            finalize_experiment(experiment,status="BLOCKED",warnings=["Dataset readiness failed; optimization was not started."])
            raise RuntimeError("Research dataset readiness BLOCKED: "+json.dumps(prepared["readiness"],ensure_ascii=False))
        simulation_out=simulations_root(experiment["experiment_id"])
        contexts,context_rows=build_context(board_data,dates)
        events=build_events(board_data,dates,contexts)
        all_results=[]
        worker_count=max(1,min(4,os.cpu_count() or 2))
        for path in ("same_day_close","limit_up_next_open"):
            configs=config_pool(path,parameter_sets)
            for c in configs: c["path"]=path
            print("Evaluating %s: %d parameter sets with %d workers"%(path,len(configs),worker_count),flush=True)
            with ProcessPoolExecutor(max_workers=worker_count,initializer=init_worker,
                                     initargs=(events,signal_dates,split)) as pool:
                results=list(pool.map(eval_config,configs,chunksize=8))
            results.sort(key=lambda x:x["train_objective"],reverse=True)
            all_results.extend(results)
            write_csv(out/("v3_"+path+"_all_results.csv"),results)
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
        write_csv(simulation_out/"v3_oos_daily_picks.csv",daily_rows)
        write_csv(simulation_out/"v3_board_market_context.csv",context_rows)
        summary={"data_window":[dates[0],dates[-1]],"signal_dates":len(signal_dates),
                 "train_dates":signal_dates[:split],"test_dates":signal_dates[split:],
                 "event_count_by_path":{p:sum(e["path"]==p for e in events) for p in ("same_day_close","limit_up_next_open")},
                 "parameter_sets_per_path":parameter_sets, "search_seed":search_seed,"parallel_workers":worker_count,
                 "cost_assumption":"10bps slippage each side; commission 0.03% each side; stamp duty 0.05% sell; transfer 0.001% each side",
                 "selection_rule":"rank by training-window composite only; final %d signal dates are untouched out-of-sample"%(len(signal_dates)-split),
                 "best_by_path":best,
                 "data_limits":["Four-board breadth/median return/volume and amount-turnover changes are cross-sectional proxies, not official index or net fund-flow data.",
                                "Historical industry/concept constituent mappings and sector/concept daily bars are not present in the current 120-session stock CSV dataset; no concept-level result is claimed.",
                                "Daily bars cannot verify intraday opening acceptance or actual executable fills."]}
        write_json_report(out/"v3_summary.json",summary)
        write_json_report(simulation_out/"v3_summary.json",summary)
        write_json_report(simulation_out/"simulation_manifest.json",{
            "schema_version":1,"simulation_id":experiment["experiment_id"],
            "experiment_id":experiment["experiment_id"],
            "dataset_manifest_sha256":prepared["manifest_sha256"],
            "repository_commit_sha":os.getenv("ASHARE_CODE_SHA") or os.getenv("GITHUB_SHA"),
            "data_window":[dates[0],dates[-1]],"common_trading_sessions":len(dates),
            "warmup_sessions":FEATURE_WARMUP_SESSIONS,
            "signal_sessions":len(signal_dates),"training_signal_sessions":split,
            "out_of_sample_signal_sessions":len(signal_dates)-split,
            "execution_model_version":"daily_v3_daily_bar_proxy_v1",
            "execution_is_proxy":True,"source_data_mutated":False
        })
        report=render_optimizer_markdown(dates,signal_dates,split,worker_count,best)
        (out/"v3_report.md").write_text(report,encoding="utf-8")
        print("\n".join(report),flush=True)
        artifact_paths=[p.name for p in out.iterdir() if p.is_file()]
        write_artifact_manifest(experiment["experiment_id"],out,artifact_paths)
        simulation_artifacts=[p.name for p in simulation_out.iterdir() if p.is_file()]
        write_artifact_manifest(experiment["experiment_id"],simulation_out,simulation_artifacts)
        finalize_experiment(experiment,status="SUCCEEDED",metrics={"signal_date_count":len(signal_dates),"event_count":len(events),"candidate_parameter_sets":len(all_results)},warnings=["Daily-bar fills are proxies; board/market breadth and amount changes are cross-sectional proxies, not official index or net fund-flow data.","Historical sector/concept membership is not present; no sector/concept result is claimed."])

    except BaseException as exc:
        fail_experiment(experiment, exc)
        raise

if __name__=="__main__": main()
