#!/usr/bin/env python3
"""Second-round daily A-share replay using completed daily bars only."""
import csv, json, math, uuid
from collections import defaultdict

from ashare.analysis.contracts import DataVersion, HistoricalReplayInput
from ashare.analysis.daily_replay import analyze_daily_replay
from ashare.strategies.engine import execute_strategy
from ashare.strategies.outputs import to_report_payload
from ashare.analysis.data_access.daily_bars import load_board_daily_bars, list_board_daily_files
from ashare.storage.paths import research_root
from ashare.research.runtime import prepare_dataset, fingerprint_source_files
from ashare.research.experiments.registry import start_experiment, finalize_experiment, fail_experiment
from ashare.research.experiments.artifacts import write_artifact_manifest
from ashare.research.events.sampling import build_event_cohorts
from ashare.research.replay.execution import ExecutionModel, net_return_after_costs
from ashare.strategies.registry import get_strategy
from ashare.strategies.parameters import parameter_metadata
from ashare.reporting.files import write_csv_rows, write_json_report
from ashare.reporting.replay import render_replay_markdown

BOARDS=("main_sh","main_sz","star","chinext")
COMMON_SESSION_WINDOW=120
HORIZONS=(1,2,3,5)
SLIPPAGE_BPS=(0,5,10,20)
COMMISSION_RATE=0.0003
STAMP_DUTY_RATE=0.0005
TRANSFER_RATE=0.00001


def num(row,key,default=None):
    try:
        v=float(row.get(key,""))
        return v if math.isfinite(v) else default
    except (TypeError,ValueError):
        return default

def read_csv(path):
    with path.open(newline="",encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))

def write_csv(path,rows):
    write_csv_rows(path,rows)

def metrics(values):
    vals=[x for x in values if x is not None and math.isfinite(x)]
    if not vals:
        return {"n":0,"win_rate_pct":None,"mean_net_pct":None,"median_net_pct":None,"profit_factor":None}
    wins=[x for x in vals if x>0]
    gains=sum(x for x in vals if x>0); losses=-sum(x for x in vals if x<0)
    ordered=sorted(vals); median=ordered[len(ordered)//2]
    return {"n":len(vals),"win_rate_pct":round(100*len(wins)/len(vals),3),
            "mean_net_pct":round(100*sum(vals)/len(vals),4),"median_net_pct":round(100*median,4),
            "profit_factor":round(gains/losses,4) if losses else (None if not gains else "inf")}

def round_price(v): return round(v+1e-9,2)

def limit_pct(row,board):
    is_st=str(row.get("isST","")).strip()=="1" or "ST" in str(row.get("name","")).upper()
    if board in ("star","chinext"): return 0.20
    return 0.05 if is_st else 0.10

def is_limit_up(row,prev_close,board):
    cap=round_price(prev_close*(1+limit_pct(row,board)))
    close=num(row,"close")
    return close is not None and close>=cap-0.011

def calc_net(entry,exit_price,slip_bps):
    return net_return_after_costs(entry,exit_price,model=ExecutionModel(slippage_bps=float(slip_bps)))

def select_common_dates(common_dates, window=COMMON_SESSION_WINDOW):
    """Return the latest required number of four-board common trading dates."""
    if len(common_dates)<window:
        raise RuntimeError("Need %d common trading-date files across four boards; found %d"%(window,len(common_dates)))
    return list(common_dates[-window:])


def load_data():
    """Load the already-persisted daily bars through the shared read-only access layer."""
    board_data={}; date_sets=[]; source_audit={}; source_files={}
    for board in BOARDS:
        date_files=list_board_daily_files(board)
        source_files[board]=date_files
        date_sets.append(set(date_files))
        frame=load_board_daily_bars(board)
        if frame.empty:
            raise RuntimeError("No daily rows loaded for "+board)
        stocks=defaultdict(dict)
        for row in frame.to_dict("records"):
            code=str(row.get("code","")).strip()
            day=str(row.get("date",""))[:10]
            if not code or not day:
                raise RuntimeError("Blank code/date in normalized daily data for "+board)
            stocks[code][day]=row
        board_data[board]={"dates":date_files,"stocks":stocks}
        source_audit[board]={"daily_csv_files":len(date_files),"stock_codes":len(stocks),
                             "rows_loaded":len(frame),"first_file_date":min(date_files),
                             "last_file_date":max(date_files)}
    common=sorted(set.intersection(*date_sets))
    selected_dates=select_common_dates(common)
    source_versions=fingerprint_source_files(source_files)
    for board in BOARDS:
        source_audit[board]["source_files_sha256"]=source_versions[f"daily_source_files_{board}_sha256"]
    return board_data,selected_dates,source_audit,source_versions

def classify_day(row,hist,board):
    decision_date=str(row.get("date",""))[:10]
    request=HistoricalReplayInput(
        version=DataVersion(
            trade_date=decision_date, decision_time="15:00",
            snapshot_version="daily", source="persisted daily replay bars",
            completeness_status="AVAILABLE",
        ),
        board=board, decision_date=decision_date,
        daily_history_visible_at_decision=list(hist)+[row],
    )
    features,status=analyze_daily_replay(request)
    if features is None:
        return None
    result=execute_strategy("daily_replay", features, allow_disabled=True)
    return to_report_payload(result)

def main():
    board_data,dates,source_audit,source_versions=load_data()
    board_records={board:[row for by_day in board_data[board]["stocks"].values() for row in by_day.values()] for board in BOARDS}
    prepared=prepare_dataset(dataset_id="hybrid-120session-v2-"+uuid.uuid4().hex,board_records=board_records,
        source_versions={**source_versions,"analysis_daily_loader":"ashare.analysis.data_access.daily_bars"},
        start_date=dates[0],end_date=dates[-1],data_families=("daily_bars",),point_in_time_policy="signal-date-only; forward-labels-separated")
    strategy=get_strategy("daily_replay")
    parameter=parameter_metadata("daily_replay")
    experiment=start_experiment("hybrid-120session-v2",metadata={
        "dataset_manifest_sha256":prepared["manifest_sha256"],"strategy_id":"daily_replay",
        "strategy_version":strategy.version,"parameter_version":parameter["parameter_version"],
        "parameter_sha256":parameter["parameter_sha256"],"execution_model_version":"daily_close_proxy_v1",
        "date_range":[dates[0],dates[-1]],"readiness":prepared["readiness"]})
    try:
        if prepared["readiness"]["status"]=="BLOCKED":
            finalize_experiment(experiment,status="BLOCKED",warnings=["Dataset readiness failed; replay was not started."])
            raise RuntimeError("Research dataset readiness BLOCKED: "+json.dumps(prepared["readiness"],ensure_ascii=False))
        out=experiment["output_dir"]
        (out/"dataset_manifest.json").write_text(json.dumps({**prepared["manifest"].payload(),"sha256":prepared["manifest_sha256"],"readiness":prepared["readiness"],"diagnostics":prepared["diagnostics"]},ensure_ascii=False,indent=2,default=str),encoding="utf-8")
        warmup=5
        signal_dates=dates[warmup:]
        if len(signal_dates)<40: raise RuntimeError("Insufficient fully observable signal dates: %d"%len(signal_dates))
        date_index={d:i for i,d in enumerate(dates)}
        events=[]; daily_rows=[]
        for signal_day in signal_dates:
            i=date_index[signal_day]; close_events=[]; next_events=[]
            for board in BOARDS:
                for code,by_day in board_data[board]["stocks"].items():
                    row=by_day.get(signal_day)
                    if row is None: continue
                    if str(row.get("isST","")).strip()=="1" or "ST" in str(row.get("name","")).upper(): continue
                    prior_dates=dates[max(0,i-5):i]
                    prior_rows=[by_day.get(d) for d in prior_dates]
                    if len(prior_rows)<5 or any(x is None for x in prior_rows): continue
                    facts=classify_day(row,prior_rows,board)
                    if facts is None: continue
                    next_day=dates[i+1] if i+1<len(dates) else None; next_row=by_day.get(next_day) if next_day else None
                    gap=None; next_ok=False; next_price=None; reason="no_next_day_bar"
                    if next_row:
                        next_open=num(next_row,"open"); signal_close=num(row,"close")
                        if next_open is not None and facts["prev_close"]>0:
                            gap=(next_open/signal_close-1)*100
                            next_cap=round_price(signal_close*(1+limit_pct(next_row,board)))
                            one_price=(num(next_row,"high")==num(next_row,"low")==num(next_row,"close") and
                                       num(next_row,"close") is not None and num(next_row,"close")>=next_cap-0.011)
                            if gap>0 and not one_price:
                                next_ok=True; next_price=next_open; reason="assumed_open_fill_daily_bar_proxy"
                            elif one_price: reason="one_price_limit_up_unfillable_conservative"
                            else: reason="not_high_open"
                    event={"signal_date":signal_day,"board":board,"code":code,"name":row.get("name",""),
                           "score":facts["score"],"pattern_A":facts["A"],"pattern_B":facts["B"],
                           "signal_close":num(row,"close"),"signal_open":num(row,"open"),
                           "signal_high":num(row,"high"),"signal_low":num(row,"low"),
                           "signal_volume":num(row,"volume"),"limit_up_close":facts["limit_up"],
                           "ma5":round(facts["ma5"],4),"ma5_deviation_pct":round(facts["ma5_deviation_pct"],4),
                           "volume_ratio_today_vs_prev":round(facts["volume_ratio_today_vs_prev"],4),
                           "yesterday_vs_prev3_avg_volume":round(facts["yesterday_vs_prev3_avg_volume"],4),
                           "close_position":round(facts["close_position"],4),
                           "upper_shadow_ratio":round(facts["upper_shadow_ratio"],4),
                           "prior5_range_pct":round(facts["prior5_range_pct"],4),
                           "next_day_open_gap_pct":round(gap,4) if gap is not None else None,
                           "next_day_buy_eligible":next_ok,"next_day_buy_reason":reason}
                    if not facts["limit_up"]:
                        e=event.copy(); e.update({"trade_path":"same_day_close_reference","assumed_entry_price":num(row,"close"),
                                                   "entry_date":signal_day,"entry_index":i})
                        close_events.append(e)
                    else:
                        e=event.copy(); e.update({"trade_path":"limit_up_next_day_open",
                                                   "assumed_entry_price":next_price if next_ok else None,
                                                   "entry_date":next_day if next_ok else None,
                                                   "entry_index":i+1 if next_ok else None})
                        next_events.append(e)
            for event in close_events+next_events:
                entry_idx=event["entry_index"]; entry=event["assumed_entry_price"]
                by_day=board_data[event["board"]]["stocks"][event["code"]]
                for h in HORIZONS:
                    exit_idx=entry_idx+h if entry_idx is not None else None
                    exit_row=by_day.get(dates[exit_idx]) if exit_idx is not None and exit_idx<len(dates) else None
                    exit_price=num(exit_row,"close") if exit_row else None
                    for slip in SLIPPAGE_BPS:
                        net=calc_net(entry,exit_price,slip) if exit_price is not None else None
                        event["net_%dd_%dbps_pct"%(h,slip)]=round(net*100,4) if net is not None else None
            events.extend(close_events+next_events)
            daily_rows.append({"signal_date":signal_day,"candidate_total":len(close_events)+len(next_events),
                               "same_day_close_buyable":len(close_events),"limit_up_observation":len(next_events),
                               "limit_up_next_day_open_buyable":sum(1 for e in next_events if e["next_day_buy_eligible"]),
                               "A_tag_count":sum(1 for e in close_events+next_events if e["pattern_A"]),
                               "B_tag_count":sum(1 for e in close_events+next_events if e["pattern_B"])})

        cohort=build_event_cohorts(events,event_type="daily_replay_v2")
        events=cohort["events"]
        (out/"event_cohort_summary.json").write_text(json.dumps({k:v for k,v in cohort.items() if k!="events"},ensure_ascii=False,indent=2),encoding="utf-8")
        write_csv(out/"hybrid_daily_v2_candidates.csv",events)
        write_csv(out/"hybrid_daily_v2_daily_summary.csv",daily_rows)

        # Explicitly preserve the user's 2026-11-26 Tuowei Information example,
        # whether it passes the daily proxy or not.
        case_rows=[]
        for board in BOARDS:
            for code,by_day in board_data[board]["stocks"].items():
                if not code.endswith("002261"):
                    continue
                day="2026-11-26"; row=by_day.get(day)
                if row is None:
                    case_rows.append({"signal_date":day,"board":board,"code":code,"name":"拓维信息","selected":False,"reason":"no_signal_day_bar"})
                    continue
                ix=date_index.get(day)
                prior=[by_day.get(d) for d in dates[max(0,ix-5):ix]] if ix is not None else []
                facts=classify_day(row,prior,board) if len(prior)==5 and all(x is not None for x in prior) else None
                nxt=by_day.get(dates[ix+1]) if ix is not None and ix+1<len(dates) else None
                gap=(num(nxt,"open")/num(row,"close")-1)*100 if nxt and num(nxt,"open") and num(row,"close") else None
                case_rows.append({"signal_date":day,"board":board,"code":code,"name":row.get("name","拓维信息"),
                                  "selected":facts is not None,"reason":"passes_daily_proxy" if facts else "does_not_pass_daily_proxy",
                                  "signal_close":num(row,"close"),"signal_limit_up":facts["limit_up"] if facts else None,
                                  "next_day_open":num(nxt,"open") if nxt else None,
                                  "next_day_open_gap_pct":round(gap,4) if gap is not None else None,
                                  "daily_proxy_score":facts["score"] if facts else None})
        write_csv(out/"hybrid_daily_v2_tuowei_20261126_case.csv",case_rows)

        gap_bins=[("0_to_2_pct",0,2),("2_to_4_pct",2,4),("4_to_6_pct",4,6),("6pct_plus",6,float("inf"))]
        gap_summary=[]
        for label,low,high in gap_bins:
            subset=[e for e in events if e["trade_path"]=="limit_up_next_day_open" and e["next_day_buy_eligible"]
                    and e["next_day_open_gap_pct"] is not None and low<=e["next_day_open_gap_pct"]<high]
            for h in HORIZONS:
                vals=[e.get("net_%dd_10bps_pct"%h) for e in subset]
                m=metrics([v/100 for v in vals if v is not None])
                gap_summary.append({"gap_bin":label,"holding_sessions_after_entry":h,**m})
        write_csv(out/"hybrid_daily_v2_nextday_gap_bins.csv",gap_summary)

        summary=[]
        for path in ("same_day_close_reference","limit_up_next_day_open","combined_all_entries"):
            subset=[e for e in events if
                    (path=="combined_all_entries" and (e["trade_path"]=="same_day_close_reference" or
                     (e["trade_path"]=="limit_up_next_day_open" and e["next_day_buy_eligible"]))) or
                    (path=="same_day_close_reference" and e["trade_path"]==path) or
                    (path=="limit_up_next_day_open" and e["trade_path"]==path and e["next_day_buy_eligible"])]
            for h in HORIZONS:
                key="net_%dd_10bps_pct"%h
                em=metrics([e[key]/100 for e in subset if e.get(key) is not None])
                day_means=[]
                for day in signal_dates:
                    vals=[e[key]/100 for e in subset if e["signal_date"]==day and e.get(key) is not None]
                    if vals: day_means.append(sum(vals)/len(vals))
                summary.append({"trade_path":path,"holding_sessions_after_entry":h,
                                "event_weighted":em,"signal_day_equal_weighted":metrics(day_means)})
        write_json_report(out/"hybrid_daily_v2_summary.json",
            {"input_data_audit":source_audit,"signal_dates":signal_dates,"warmup_sessions":warmup,
             "forward_sessions_reserved":0,"signal_date_count":len(signal_dates),
             "performance":summary})

        portfolio=[]
        for n in (3,5,10):
            nav=1.0; peak=1.0
            for day in signal_dates:
                picks=sorted([e for e in events if e["signal_date"]==day and
                              e["trade_path"]=="same_day_close_reference" and e.get("net_1d_10bps_pct") is not None],
                             key=lambda e:(-e["score"],e["code"]))[:n]
                ret=sum(e["net_1d_10bps_pct"]/100 for e in picks)/len(picks) if picks else 0.0
                nav*=1+ret; peak=max(peak,nav)
                portfolio.append({"top_n":n,"signal_date":day,"selected_count":len(picks),
                                  "daily_net_return_pct":round(ret*100,4),"nav":round(nav,6),
                                  "drawdown_pct":round((nav/peak-1)*100,4),
                                  "selected_codes":";".join(e["code"] for e in picks)})
        write_csv(out/"hybrid_daily_v2_topn_portfolio.csv",portfolio)

        cost_rows=[]
        for path in ("same_day_close_reference","limit_up_next_day_open","combined_all_entries"):
            subset=[e for e in events if
                    (path=="combined_all_entries" and (e["trade_path"]=="same_day_close_reference" or
                     (e["trade_path"]=="limit_up_next_day_open" and e["next_day_buy_eligible"]))) or
                    (path=="same_day_close_reference" and e["trade_path"]==path) or
                    (path=="limit_up_next_day_open" and e["trade_path"]==path and e["next_day_buy_eligible"])]
            for slip in SLIPPAGE_BPS:
                for h in HORIZONS:
                    key="net_%dd_%dbps_pct"%(h,slip)
                    m=metrics([e[key]/100 for e in subset if e.get(key) is not None])
                    cost_rows.append({"trade_path":path,"slippage_bps_each_side":slip,
                                      "holding_sessions_after_entry":h,**m})
        write_csv(out/"hybrid_daily_v2_cost_sensitivity.csv",cost_rows)

        total=len(events); close_n=sum(e["trade_path"]=="same_day_close_reference" for e in events)
        obs_n=sum(e["trade_path"]=="limit_up_next_day_open" for e in events)
        buy_n=sum(e["trade_path"]=="limit_up_next_day_open" and e["next_day_buy_eligible"] for e in events)
        markdown=render_replay_markdown(dates,signal_dates,total,close_n,obs_n,buy_n,summary)
        (out/"hybrid_daily_v2_report.md").write_text(markdown,encoding="utf-8")
        print(markdown,flush=True)
        artifact_paths=[p.name for p in out.iterdir() if p.is_file()]
        write_artifact_manifest(experiment["experiment_id"],out,artifact_paths)
        finalize_experiment(experiment,status="SUCCEEDED",metrics={"event_count":total,"signal_date_count":len(signal_dates)},warnings=["Daily-bar execution assumptions are proxies; normalized Analysis loader output cannot audit anomalies already filtered upstream."])

    except BaseException as exc:
        fail_experiment(experiment, exc)
        raise

if __name__=="__main__": main()
