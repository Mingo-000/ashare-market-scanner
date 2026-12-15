"""Cached, vectorized, one-model-at-a-time R001 optimizer."""
from __future__ import annotations
import csv, gzip, json, os, time
from pathlib import Path
import numpy as np
from ashare.research.optimization.ab_dynamic_v1 import _candidate_pool, _baseline_config

BOARDS=("main_sh","main_sz","star","chinext")
SPLITS=("train","validation","oos")

def _load_partition(root, split):
    cols={k:[] for k in ("date","bull","close_gt_prev","volume_ratio","close_pos","body_pct",
        "a_days","a_anchor_age","a_drawdown","a_volume_decay","a_stop_volume","a_stop_range","a_stop_close",
        "forward1","forward3","forward5","forward10")}
    bcols={}
    for board in BOARDS:
        fp=root/f"{board}.{split}.features.jsonl.gz"
        lp=root/f"{board}.{split}.labels.jsonl.gz"
        if not fp.is_file() or not lp.is_file():
            raise FileNotFoundError(fp if not fp.is_file() else lp)
        with gzip.open(fp,"rt",encoding="utf-8") as f, gzip.open(lp,"rt",encoding="utf-8") as l:
            for fl,ll in zip(f,l):
                e=json.loads(fl); lab=json.loads(ll)["forward"]
                c=e["candle"]; a=e.get("a") or {}
                cols["date"].append(e["date"])
                cols["bull"].append(bool(c.get("bull")))
                cols["close_gt_prev"].append(float(e["close"])>float(e["previous_close"]))
                cols["volume_ratio"].append(float(e["volume_ratio"]))
                cols["close_pos"].append(float(c.get("close_pos",0)))
                cols["body_pct"].append(float(c.get("body_pct",0)))
                cols["a_days"].append(a.get("days",0)); cols["a_anchor_age"].append(a.get("anchor_age",0))
                cols["a_drawdown"].append(a.get("drawdown_pct",0)); cols["a_volume_decay"].append(a.get("volume_decay",999))
                cols["a_stop_volume"].append(a.get("stop_volume_ratio",999))
                sc=a.get("stop_candle",{})
                cols["a_stop_range"].append(sc.get("range_pct",999)); cols["a_stop_close"].append(sc.get("close_pos",0))
                for h in (1,3,5,10): cols[f"forward{h}"].append(lab.get(str(h)))
                states=e.get("b_states",{})
                for key in set(bcols)|set(states):
                    if key not in bcols:
                        bcols[key]={k:[None]*(len(cols["date"])-1) for k in ("decline","break","retest_vol","stop_close")}
                for key in bcols:
                    st=states.get(key)
                    bcols[key]["decline"].append(st.get("decline_pct") if st else None)
                    bcols[key]["break"].append(st.get("retest_low_break_pct") if st else None)
                    bcols[key]["retest_vol"].append(st.get("retest_volume_ratio") if st else None)
                    bcols[key]["stop_close"].append(st.get("stop_close_pos") if st else None)
    arr={k:np.asarray(v,dtype=object if k=="date" else (bool if k in ("bull","close_gt_prev") else float)) for k,v in cols.items()}
    arr["b"]= {key:{k:np.asarray(v,dtype=float) for k,v in data.items()} for key,data in bcols.items()}
    return arr

def _mask(d,cfg):
    m=d["bull"] & d["close_gt_prev"]
    a=cfg["A"]; b=cfg["B"]
    confirm=max(a.get("confirm_volume_min",0),b.get("confirm_volume_min",0))
    close=max(a.get("confirm_close_pos_min",0),b.get("confirm_close_pos_min",0))
    body=max(a.get("confirm_body_min_pct",0),b.get("confirm_body_min_pct",0))
    m &= (d["volume_ratio"]>=confirm)&(d["close_pos"]>=close)&(d["body_pct"]>=body)
    if cfg["model"] in ("A","AB"):
        m &= (d["a_days"]>=a["pullback_min_days"])&(d["a_days"]<=a["pullback_max_days"])
        m &= (d["a_anchor_age"]<=a["anchor_age_max"])
        m &= (d["a_drawdown"]>=a["drawdown_min_pct"])&(d["a_drawdown"]<=a["drawdown_max_pct"])
        m &= (d["a_volume_decay"]<=a["volume_decay_max"])&(d["a_stop_volume"]<=a["stop_volume_max"])
        m &= (d["a_stop_range"]<=a["stop_range_max_pct"])&(d["a_stop_close"]>=a["stop_close_pos_min"])
    if cfg["model"] in ("B","AB"):
        key=f'{b["decline_days"]}:{b["retest_days"]}'
        st=d["b"].get(key)
        if st is None: return np.zeros(len(m),dtype=bool)
        m &= np.isfinite(st["decline"])&(st["decline"]>=b["decline_min_pct"])
        m &= (st["break"]<=b["retest_break_max_pct"])&(st["retest_vol"]<=b["retest_volume_max"])
        m &= st["stop_close"]>=b["stop_close_pos_min"]
    return m

def _metrics(c,mask):
    idx=np.flatnonzero(mask)
    ret=c["forward5"][idx]
    valid=np.isfinite(ret)
    idx=idx[valid]; ret=ret[valid]
    if not len(ret):
        return {"signals":int(mask.sum()),"trade_days":0,"mean_5d_net_pct":None,"median_5d_net_pct":None,
            "win_rate_pct":None,"profit_factor":None,"max_drawdown_pct":0.0,
            "return_1d_mean_pct":None,"return_3d_mean_pct":None,"return_10d_mean_pct":None}
    dates=c["date"][idx]
    unique,inv=np.unique(dates,return_inverse=True)
    sums=np.bincount(inv,weights=ret); counts=np.bincount(inv)
    daily=sums/counts
    nav=np.cumprod(1+daily/100); peaks=np.maximum.accumulate(np.maximum(nav,1.0))
    dd=float(np.min((nav/peaks-1)*100))
    gains=float(ret[ret>0].sum()); losses=float(-ret[ret<0].sum())
    result={"signals":int(mask.sum()),"trade_days":int(len(unique)),
        "mean_5d_net_pct":round(float(ret.mean()),4),"median_5d_net_pct":round(float(np.median(ret)),4),
        "win_rate_pct":round(float((ret>0).mean()*100),2),
        "profit_factor":round(gains/losses,4) if losses else (99 if gains else None),
        "max_drawdown_pct":round(dd,3)}
    for h in (1,3,10):
        x=c[f"forward{h}"][np.flatnonzero(mask)]
        x=x[np.isfinite(x)]
        result[f"return_{h}d_mean_pct"]=round(float(x.mean()),4) if len(x) else None
    return result

def _objective(m):
    if m["signals"]<25 or m["trade_days"]<10 or m["mean_5d_net_pct"] is None: return -999.0
    return m["mean_5d_net_pct"]+.25*(min(m["profit_factor"] or 0,5)-1)+.01*((m["win_rate_pct"] or 0)-50)-.04*abs(m["max_drawdown_pct"] or 0)

def run(model):
    if model not in ("A","B","AB"): raise ValueError(model)
    started=time.time(); root=Path(os.environ["ASHARE_PREPARED_DATASET_ROOT"])
    out=Path(os.environ["ASHARE_R001_OUTPUT_ROOT"]); out.mkdir(parents=True,exist_ok=True)
    count=int(os.getenv("ASHARE_PARAMETER_SETS","3000")); seed=int(os.getenv("ASHARE_SEARCH_SEED","20261215"))
    print(f"加载 {model} 型训练/验证缓存",flush=True)
    train=_load_partition(root,"train"); val=_load_partition(root,"validation")
    pool=_candidate_pool(model,count,seed)
    if len(pool)!=count: raise RuntimeError(f"Expected {count} unique candidates, got {len(pool)}")
    rows=[]
    for i,cfg in enumerate(pool,1):
        mt=_metrics(train,_mask(train,cfg)); mv=_metrics(val,_mask(val,cfg))
        rows.append({"candidate":i,"config":cfg,"train":mt,"validation":mv,
            "train_objective":_objective(mt),"validation_objective":_objective(mv)})
        if i%10==0: print(f"{model} progress {i}/{count}",flush=True)
    rows.sort(key=lambda x:(x["train_objective"],x["validation_objective"]),reverse=True)
    train_viable=[x for x in rows if x["train_objective"]>-900]
    # A candidate is selectable only if it also clears the minimum validation
    # sample requirement; otherwise a tiny validation sample can win by rank.
    viable=[x for x in train_viable if x["validation_objective"]>-900]
    shortlist=sorted(train_viable[:50],key=lambda x:x["validation_objective"],reverse=True)
    shortlist=[x for x in shortlist if x["validation_objective"]>-900]
    chosen=shortlist[0] if shortlist else None
    path=out/f"{model}_candidates.csv"
    with path.open("w",newline="",encoding="utf-8-sig") as f:
        w=csv.DictWriter(f,fieldnames=("candidate","config","train","validation","train_objective","validation_objective"));w.writeheader()
        for row in rows: w.writerow({k:json.dumps(v,ensure_ascii=False) if isinstance(v,(dict,list)) else v for k,v in row.items()})
    result={"model":model,"candidate_count":len(rows),"train_viable_count":len(train_viable),"validation_viable_count":len(viable),
        "shortlist_size":len(shortlist),"selected":chosen,"elapsed_seconds":round(time.time()-started,2)}
    (out/f"{model}_selected.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps({"model":model,"viable":len(viable),"selected_validation":chosen["validation"] if chosen else None,
        "elapsed_seconds":result["elapsed_seconds"]},ensure_ascii=False),flush=True)
    return result

if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser();p.add_argument("--model",required=True,choices=("A","B","AB"));args=p.parse_args()
    run(args.model)
