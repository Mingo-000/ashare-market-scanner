"""R001 daily-only dynamic A/B/AB research pipeline.

Entry convention: signal-day close. Uses existing daily bars only.
A: prior limit-up anchor -> contracting-volume pullback -> low-volume
stabilization candle -> bullish volume-confirmation close.
B: consecutive decline -> initial stabilization -> 1-3 session retest
that holds the stabilization low -> second bullish volume-confirmation close.
AB: both independent state machines qualify on the same signal date.
"""
from __future__ import annotations

import csv
import itertools
import json
import math
import os
import random
import time
import traceback
from collections import defaultdict
from pathlib import Path

from ashare.research.optimization.daily_v3 import BOARDS, load
from ashare.research.backtest.daily_v3 import net_return, limit_pct
from ashare.research.experiments.registry import start_experiment, finalize_experiment, fail_experiment
from ashare.storage.paths import simulations_root

HORIZONS = (1, 2, 3, 5, 8, 10)
MODEL_NAMES = ("A", "B", "AB")


def _num(row, key, default=None):
    try:
        value = float(row.get(key))
        return value if math.isfinite(value) else default
    except (TypeError, ValueError, AttributeError):
        return default


def _limit_up(row, previous, board):
    close = _num(row, "close")
    return close is not None and previous and close >= round(previous * (1 + limit_pct(row, board)) + 1e-9, 2) - .011


def _candle(row):
    op, hi, lo, cl = (_num(row, k) for k in ("open", "high", "low", "close"))
    if None in (op, hi, lo, cl) or hi <= lo:
        return None
    return {
        "bull": cl > op,
        "body_pct": abs(cl-op) / max(op, .01) * 100,
        "range_pct": (hi-lo) / max(cl, .01) * 100,
        "close_pos": (cl-lo)/(hi-lo),
        "upper": (hi-max(op, cl))/(hi-lo),
    }


def _mean(values):
    values = list(values)
    if not values:
        raise ValueError('mean requires at least one value')
    return sum(values) / len(values)


def _iter_events(board_data, dates, boards=None):
    """Yield precomputed state facts; callers may process one board at a time."""
    for board in (boards or BOARDS):
        for code, byday in board_data[board].items():
            rows = [byday.get(d) for d in dates]
            for i in range(22, len(dates)-10):
                row = rows[i]
                if row is None:
                    continue
                name = str(row.get("name", ""))
                if "ST" in name.upper() or "退" in name:
                    continue
                op, hi, lo, close, volume = (_num(row, k) for k in ("open","high","low","close","volume"))
                prev = rows[i-1]
                pc, pv = (_num(prev, k) for k in ("close","volume")) if prev else (None,None)
                if None in (op,hi,lo,close,volume,pc,pv) or min(op,hi,lo,close,pc) <= 0 or volume <= 0 or pv <= 0:
                    continue
                candle = _candle(row)
                if candle is None:
                    continue
                prior_vols = [_num(rows[j], "volume") if rows[j] else None for j in range(i-10, i)]
                prior_closes = [_num(rows[j], "close") if rows[j] else None for j in range(i-12, i)]
                if any(x is None or x <= 0 for x in prior_vols+prior_closes):
                    continue
                anchors = []
                for j in range(max(5, i-25), i-3):
                    ar = rows[j]
                    before = rows[j-1] if j else None
                    pclose = _num(before, "close") if before else None
                    if ar and _limit_up(ar, pclose, board):
                        anchors.append(j)
                anchor_idx = anchors[-1] if anchors else None
                a_pullback = None
                if anchor_idx is not None:
                    post = [rows[j] for j in range(anchor_idx+1, i)]
                    post_vols = [_num(x,"volume") for x in post if x]
                    anchor_close = _num(rows[anchor_idx], "close")
                    lows = [_num(x,"low") for x in post if x]
                    if len(post) >= 2 and len(post_vols) == len(post) and all(v and v>0 for v in post_vols) and anchor_close and lows:
                        split = max(1, len(post_vols)//2)
                        early = sum(post_vols[:split])/split
                        late = sum(post_vols[split:])/max(1,len(post_vols[split:]))
                        a_pullback = {
                            "days": len(post),
                            "drawdown_pct": (anchor_close-min(lows))/anchor_close*100,
                            "volume_decay": late/early if early else 999,
                            "stop_volume_ratio": (_num(rows[i-1],"volume") or 0) / (sum(post_vols)/len(post_vols)),
                            "stop_candle": _candle(rows[i-1]) or {},
                            "anchor_age": i-anchor_idx,
                        }
                # B state facts for each possible stop/retest duration.
                b_states = {}
                for retest_days in (1,2,3):
                    stop_idx = i-retest_days-1
                    decline_start = max(0, stop_idx-8)
                    for decline_days in range(3,9):
                        start = stop_idx-decline_days
                        if start < decline_start or start < 0:
                            continue
                        segment = rows[start:stop_idx+1]
                        if any(x is None for x in segment):
                            continue
                        c0 = _num(segment[0],"close")
                        c1 = _num(segment[-1],"close")
                        if not c0 or not c1:
                            continue
                        stop = rows[stop_idx]
                        retests = rows[stop_idx+1:i]
                        stop_low = _num(stop,"low")
                        stop_vol = _num(stop,"volume")
                        retest_lows = [_num(x,"low") for x in retests]
                        retest_vols = [_num(x,"volume") for x in retests]
                        if stop_low and stop_vol and all(x is not None for x in retest_lows+retest_vols):
                            b_states[(decline_days,retest_days)] = {
                                "decline_pct": (c0-c1)/c0*100,
                                "stop_low": stop_low,
                                "stop_volume": stop_vol,
                                "retest_low_break_pct": (stop_low-min(retest_lows))/stop_low*100 if retest_lows else 0,
                                "retest_volume_ratio": (sum(retest_vols)/len(retest_vols))/stop_vol if retest_vols else 999,
                                "stop_close_pos": (_candle(stop) or {}).get("close_pos",0),
                            }
                # General-purpose, strictly point-in-time daily features. Every
                # window ends on the signal day; no future bar enters a feature.
                hist = rows[i-20:i+1]
                hist_closes = [_num(x, "close") if x else None for x in hist]
                hist_highs = [_num(x, "high") if x else None for x in hist]
                hist_lows = [_num(x, "low") if x else None for x in hist]
                hist_volumes = [_num(x, "volume") if x else None for x in hist]
                if any(x is None or x <= 0 for x in hist_closes + hist_highs + hist_lows + hist_volumes):
                    continue
                ma5, ma10, ma20 = (_mean(hist_closes[-n:]) for n in (5, 10, 20))
                vol5, vol10 = _mean(hist_volumes[-6:-1]), _mean(hist_volumes[-11:-1])
                prior_high10 = max(hist_highs[-11:-1])
                prior_high20 = max(hist_highs[:-1])
                prior_low10 = min(hist_lows[-11:-1])
                prior_low20 = min(hist_lows[:-1])
                daily_returns = [
                    (hist_closes[j] / hist_closes[j-1] - 1.0) * 100
                    for j in range(1, len(hist_closes))
                ]
                recent_returns = daily_returns[-10:]
                mean_r = _mean(recent_returns)
                volatility10 = math.sqrt(_mean((x - mean_r) ** 2 for x in recent_returns))
                features = {
                    "return_1d_pct": (close / pc - 1) * 100,
                    "return_3d_pct": (close / hist_closes[-4] - 1) * 100,
                    "return_5d_pct": (close / hist_closes[-6] - 1) * 100,
                    "return_10d_pct": (close / hist_closes[-11] - 1) * 100,
                    "return_20d_pct": (close / hist_closes[0] - 1) * 100,
                    "ma5_dev_pct": (close / ma5 - 1) * 100,
                    "ma10_dev_pct": (close / ma10 - 1) * 100,
                    "ma20_dev_pct": (close / ma20 - 1) * 100,
                    "ma5_gt_ma10": ma5 > ma10,
                    "ma10_gt_ma20": ma10 > ma20,
                    "volume_to_ma5": volume / vol5,
                    "volume_to_ma10": volume / vol10,
                    "volume_to_prev": volume / pv,
                    "prior_volume_to_prev5": pv / _mean(hist_volumes[-6:-1]),
                    "recent3_volume_to_prev3": _mean(hist_volumes[-4:-1]) / _mean(hist_volumes[-7:-4]),
                    "open_to_close_pct": (close / op - 1) * 100,
                    "intraday_rebound_pct": (close / lo - 1) * 100,
                    "low_vs_prev_low_pct": (lo / hist_lows[-2] - 1) * 100,
                    "low_vs_prior3_low_pct": (lo / min(hist_lows[-4:-1]) - 1) * 100,
                    "close_vs_prior5_low_pct": (close / min(hist_lows[-6:-1]) - 1) * 100,
                    "breakout10_pct": (close / prior_high10 - 1) * 100,
                    "breakout20_pct": (close / prior_high20 - 1) * 100,
                    "rebound_from_low10_pct": (close / prior_low10 - 1) * 100,
                    "rebound_from_low20_pct": (close / prior_low20 - 1) * 100,
                    "volatility10_pct": volatility10,
                    "gap_pct": (op / pc - 1) * 100,
                }
                yield {
                    "date": dates[i], "index": i, "board": board, "code": code, "name": name,
                    "close": close, "previous_close": pc, "volume_ratio": volume/pv,
                    "candle": candle, "features": features, "a": a_pullback, "b_states": b_states,
                    "forward": {
                        str(h): (100*net_return(close, _num(rows[i+h],"close"))) if rows[i+h] and _num(rows[i+h],"close") else None
                        for h in HORIZONS
                    }
                }


def _make_events(board_data, dates):
    """Compatibility wrapper for legacy callers; staged preparation uses the iterator."""
    return list(_iter_events(board_data, dates))


def _candidate_pool(model, count, seed):
    rng = random.Random(seed + {"A":11,"B":23,"AB":37}[model])
    out, seen = [], set()
    for _ in range(count*4):
        # Expanded ranges deliberately cover looser and stricter structures;
        # B state dimensions remain within the precomputed cache's supported grid.
        a = {
            "anchor_age_max": rng.choice([10,15,20,25,30,35]),
            "pullback_min_days": rng.choice([1,2,3,4,5,6]),
            "pullback_max_days": rng.choice([5,7,9,12,15,18]),
            "drawdown_min_pct": rng.choice([0,2,4,6,8]),
            "drawdown_max_pct": rng.choice([8,12,16,20,25,35,45]),
            "volume_decay_max": rng.choice([.50,.65,.80,1.00,1.20]),
            "stop_volume_max": rng.choice([.30,.45,.60,.80,1.00]),
            "stop_range_max_pct": rng.choice([2.0,3.5,5.0,7.0,10.0]),
            "stop_close_pos_min": rng.choice([.20,.35,.50,.65]),
            "confirm_volume_min": rng.choice([1.0,1.1,1.3,1.5,1.8,2.2]),
            "confirm_close_pos_min": rng.choice([.45,.55,.65,.75,.85]),
            "confirm_body_min_pct": rng.choice([.2,.5,1.0,1.5,2.5,3.0]),
        }
        b = {
            "decline_days": rng.choice([3,4,5,6,7,8]),
            "decline_min_pct": rng.choice([1,2,3,5,7,10,15]),
            "retest_days": rng.choice([1,2,3]),
            "retest_break_max_pct": rng.choice([0,1,2,4,6]),
            "retest_volume_max": rng.choice([.50,.70,.90,1.10,1.30]),
            "stop_close_pos_min": rng.choice([.20,.35,.50,.65]),
            "confirm_volume_min": rng.choice([1.0,1.1,1.3,1.5,1.8,2.2]),
            "confirm_close_pos_min": rng.choice([.45,.55,.65,.75,.85]),
            "confirm_body_min_pct": rng.choice([.2,.5,1.0,1.5,2.5,3.0]),
        }
        a["pullback_max_days"] = max(a["pullback_max_days"], a["pullback_min_days"])
        a["drawdown_max_pct"] = max(a["drawdown_max_pct"], a["drawdown_min_pct"]+2)
        cfg = {"model":model, "A":a, "B":b}
        if model == "A": cfg["B"] = {}
        elif model == "B": cfg["A"] = {}
        key = json.dumps(cfg,sort_keys=True)
        if key not in seen:
            seen.add(key); out.append(cfg)
        if len(out) >= count:
            break
    return out


def _matches(event, cfg):
    c = event["candle"]
    if not c["bull"] or event["close"] <= event["previous_close"]:
        return False
    if event["volume_ratio"] < (cfg["A"] or cfg["B"])["confirm_volume_min"]:
        return False
    p = cfg["A"] or cfg["B"]
    confirm_volume = max(cfg["A"].get("confirm_volume_min",0), cfg["B"].get("confirm_volume_min",0))
    confirm_close = max(cfg["A"].get("confirm_close_pos_min",0), cfg["B"].get("confirm_close_pos_min",0))
    confirm_body = max(cfg["A"].get("confirm_body_min_pct",0), cfg["B"].get("confirm_body_min_pct",0))
    if event["volume_ratio"] < confirm_volume or c["close_pos"] < confirm_close or c["body_pct"] < confirm_body:
        return False
    if cfg["model"] in ("A","AB"):
        a, x = event["a"], cfg["A"]
        if not a:
            return False
        if not (x["pullback_min_days"] <= a["days"] <= x["pullback_max_days"] and
                a["anchor_age"] <= x["anchor_age_max"] and
                x["drawdown_min_pct"] <= a["drawdown_pct"] <= x["drawdown_max_pct"] and
                a["volume_decay"] <= x["volume_decay_max"] and
                a["stop_volume_ratio"] <= x["stop_volume_max"] and
                a["stop_candle"].get("range_pct",999) <= x["stop_range_max_pct"] and
                a["stop_candle"].get("close_pos",0) >= x["stop_close_pos_min"]):
            return False
    if cfg["model"] in ("B","AB"):
        x = cfg["B"]
        b = event["b_states"].get((x["decline_days"],x["retest_days"]))
        if not b:
            return False
        if not (b["decline_pct"] >= x["decline_min_pct"] and
                b["retest_low_break_pct"] <= x["retest_break_max_pct"] and
                b["retest_volume_ratio"] <= x["retest_volume_max"] and
                b["stop_close_pos"] >= x["stop_close_pos_min"]):
            return False
    return True


def _baseline_config(model):
    a={"anchor_age_max":25,"pullback_min_days":2,"pullback_max_days":10,"drawdown_min_pct":2,"drawdown_max_pct":30,"volume_decay_max":.85,"stop_volume_max":.65,"stop_range_max_pct":5.0,"stop_close_pos_min":.30,"confirm_volume_min":1.2,"confirm_close_pos_min":.60,"confirm_body_min_pct":.5}
    b={"decline_days":5,"decline_min_pct":3,"retest_days":2,"retest_break_max_pct":3,"retest_volume_max":1.0,"stop_close_pos_min":.35,"confirm_volume_min":1.2,"confirm_close_pos_min":.60,"confirm_body_min_pct":.5}
    return {"model":model,"A":a if model in ("A","AB") else {},"B":b if model in ("B","AB") else {}}


def _metrics(events, dates):
    byday = defaultdict(list)
    returns = []
    for e in events:
        r=e["forward"]["5"]
        if r is not None:
            byday[e["date"]].append(r); returns.append(r)
    daily=[sum(v)/len(v) for _,v in sorted(byday.items())]
    nav=peak=1.0; maxdd=0.0
    for r in daily:
        nav *= 1+r/100
        peak=max(peak,nav)
        maxdd=min(maxdd,(nav/peak-1)*100)
    gains=sum(x for x in returns if x>0)
    losses=-sum(x for x in returns if x<0)
    return {
        "signals":len(events), "trade_days":len(byday),
        "mean_5d_net_pct":round(sum(returns)/len(returns),4) if returns else None,
        "median_5d_net_pct":round(sorted(returns)[len(returns)//2],4) if returns else None,
        "win_rate_pct":round(100*sum(x>0 for x in returns)/len(returns),2) if returns else None,
        "profit_factor":round(gains/losses,4) if losses else (99 if gains else None),
        "max_drawdown_pct":round(maxdd,3),
        "return_1d_mean_pct":round(sum(e["forward"]["1"] for e in events if e["forward"]["1"] is not None)/max(1,sum(e["forward"]["1"] is not None for e in events)),4),
        "return_3d_mean_pct":round(sum(e["forward"]["3"] for e in events if e["forward"]["3"] is not None)/max(1,sum(e["forward"]["3"] is not None for e in events)),4),
        "return_10d_mean_pct":round(sum(e["forward"]["10"] for e in events if e["forward"]["10"] is not None)/max(1,sum(e["forward"]["10"] is not None for e in events)),4),
    }


def _objective(m):
    if m["signals"] < 25 or m["trade_days"] < 10 or m["mean_5d_net_pct"] is None:
        return -999.0
    pf=min(m["profit_factor"] or 0,5)
    return m["mean_5d_net_pct"] + .25*(pf-1) + .01*((m["win_rate_pct"] or 0)-50) - .04*abs(m["max_drawdown_pct"] or 0)


def _write_csv(path, rows):
    rows=list(rows)
    if not rows:
        path.write_text("",encoding="utf-8"); return
    with path.open("w",newline="",encoding="utf-8-sig") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0].keys()))
        w.writeheader()
        for row in rows:
            w.writerow({k:json.dumps(v,ensure_ascii=False) if isinstance(v,(dict,list)) else v for k,v in row.items()})


def main():
    started=time.time()
    seed=int(os.getenv("ASHARE_SEARCH_SEED","20261215"))
    count=int(os.getenv("ASHARE_PARAMETER_SETS","3000"))
    board_data, dates, source_versions = load()
    # The optimizer uses the full common daily-bar history; 120 sessions is not a cap.
    if len(dates) < 100:
        raise RuntimeError("R001 requires at least 100 common daily sessions; found %d"%len(dates))
    signal_dates=dates[22:-10]
    if len(signal_dates) < 60:
        raise RuntimeError("Insufficient matured signal sessions for train/validation/OOS")
    n=len(signal_dates); train_end=int(n*.60); val_end=int(n*.80)
    train_dates=set(signal_dates[:train_end]); val_dates=set(signal_dates[train_end:val_end]); oos_dates=set(signal_dates[val_end:])
    experiment=start_experiment("R001-dynamic-AB-daily-v1",metadata={
        "strategy_id":"dynamic_ab_daily","strategy_version":"1.0.0",
        "parameter_version":"research_candidate_space_v1","execution_model_version":"same_day_close_daily_bar_v1",
        "date_range":[dates[0],dates[-1]],"train_window":[signal_dates[0],signal_dates[train_end-1]],
        "validation_window":[signal_dates[train_end],signal_dates[val_end-1]],
        "out_of_sample_window":[signal_dates[val_end],signal_dates[-1]],
        "random_seed":seed,"objective":"5-session net return with profit-factor and drawdown penalties",
        "data_source_fingerprint":source_versions})
    try:
        out=Path(experiment["output_dir"])
        sim=simulations_root(experiment["experiment_id"])
        out.mkdir(parents=True,exist_ok=True); sim.mkdir(parents=True,exist_ok=True)
        print("阶段1/5：预计算全历史日线形态状态...",flush=True)
        events=_make_events(board_data,dates)
        print("事件特征数：%d；历史区间：%s 至 %s"%(len(events),dates[0],dates[-1]),flush=True)
        summary={"history":[dates[0],dates[-1]],"common_sessions":len(dates),
                 "signal_sessions":len(signal_dates),"split":{"train":len(train_dates),"validation":len(val_dates),"oos":len(oos_dates)},
                 "candidate_count_per_model":count,"entry":"signal_day_close","exit_horizons":list(HORIZONS),
                 "models":{},"limitations":["Daily-bar close-price proxy; no minute/second data requested.",
                 "Repeated stock signals are counted as signal events; independent position episodes are not merged.",
                 "Portfolio capital allocation and overlapping positions are not represented by fixed-horizon event returns."]}
        for model in MODEL_NAMES:
            print("阶段2/5：%s型基准与%d组参数搜索..."%(model,count),flush=True)
            base=_baseline_config(model)
            model_events=[e for e in events if (e["a"] is not None if model=="A" else bool(e["b_states"]) if model=="B" else e["a"] is not None and bool(e["b_states"]))]
            baseline_train=[e for e in model_events if e["date"] in train_dates and _matches(e,base)]
            baseline_validation=[e for e in model_events if e["date"] in val_dates and _matches(e,base)]
            baseline_oos=[e for e in model_events if e["date"] in oos_dates and _matches(e,base)]
            pool=_candidate_pool(model,count,seed)
            results=[]
            for ix,cfg in enumerate(pool,1):
                matched=[e for e in model_events if e["date"] in train_dates and _matches(e,cfg)]
                mt=_metrics(matched,train_dates)
                val=[e for e in model_events if e["date"] in val_dates and _matches(e,cfg)]
                mv=_metrics(val,val_dates)
                results.append({**cfg,"train":mt,"validation":mv,"train_objective":_objective(mt),"validation_objective":_objective(mv)})
                if ix%100==0:
                    _write_csv(out/(model+"_checkpoint.csv"),results)
                    print("%s型参数进度：%d/%d"%(model,ix,len(pool)),flush=True)
            results.sort(key=lambda x:(x["train_objective"],x["validation_objective"]),reverse=True)
            _write_csv(out/(model+"_all_candidates.csv"),results)
            viable=[x for x in results if x["train_objective"]>-900]
            shortlist=sorted(viable[:max(1,min(50,len(viable)))],key=lambda x:x["validation_objective"],reverse=True)
            chosen=shortlist[0] if shortlist else None
            if chosen:
                cfg={"model":model,"A":chosen["A"],"B":chosen["B"]}
                oos=[e for e in model_events if e["date"] in oos_dates and _matches(e,cfg)]
                mo=_metrics(oos,oos_dates)
                summary["models"][model]={"baseline_train":_metrics(baseline_train,train_dates),
                    "baseline_validation":_metrics(baseline_validation,val_dates),
                    "baseline_oos":_metrics(baseline_oos,oos_dates),
                    "selected_parameters":cfg,"train":chosen["train"],"validation":chosen["validation"],"oos":mo,
                    "oos_objective":_objective(mo),"shortlist_size":len(shortlist)}
                chosen_events=[e for e in model_events if _matches(e,cfg)]
                _write_csv(sim/(model+"_selected_signal_events.csv"),[
                    {"date":e["date"],"board":e["board"],"code":e["code"],"name":e["name"],"entry_close":e["close"],**e["forward"]}
                    for e in chosen_events])
            else:
                summary["models"][model]={"status":"NO_CANDIDATE_MET_MINIMUM_TRAIN_SAMPLE"}
        (out/"summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2,default=str),encoding="utf-8")
        (sim/"summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2,default=str),encoding="utf-8")
        (out/"runtime.json").write_text(json.dumps({"elapsed_seconds":round(time.time()-started,2),"event_count":len(events),"source_versions":source_versions},ensure_ascii=False,indent=2),encoding="utf-8")
        finalize_experiment(experiment,status="SUCCEEDED",metrics={"event_count":len(events),"candidate_count_per_model":count,"models_with_candidates":sum("selected_parameters" in x for x in summary["models"].values())},warnings=summary["limitations"])
        print("阶段5/5：完成。结果目录："+str(out),flush=True)
    except BaseException as exc:
        try:
            (Path(experiment["output_dir"])/"failure_traceback.txt").write_text(traceback.format_exc(),encoding="utf-8")
        except Exception:
            pass
        fail_experiment(experiment,exc)
        raise


if __name__=="__main__":
    main()
