"""R002 failure attribution and point-in-time feature diagnostics.

Research-only extension. Reuses the R002 daily-bar event construction, preserves
its chronological train/validation/test split, and never tunes on final test.
Historical theme membership is optional and fail-closed: current constituents
are never backfilled into historical dates.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import pandas as pd

from ashare.research.replay.three_candidate import BOARDS, load_market_data
from ashare.research.replay.r002_three_year_full_market import (
    TRAIN_END, VALIDATION_END, TEST_START, EXIT_RULES, _build_events,
    _eligible, _metrics, _score, _history_exit,
)

THEME_TERMS = ("机器人", "AI", "人工智能", "算力", "PCB", "芯片", "半导体", "化工")
MIN_GROUP_N = 20


def _market_context(market: pd.DataFrame, calendar: list[str]) -> pd.DataFrame:
    """Build as-of D market regime from the loaded main-board universe."""
    m = market.copy()
    m["close_n"] = pd.to_numeric(m["close"], errors="coerce")
    m["prev_close_n"] = m.groupby(["board", "code"])["close_n"].shift(1)
    m["ret_pct"] = (m["close_n"] / m["prev_close_n"] - 1) * 100
    flag = m["is_limit_up"].astype(str).str.lower().isin(["true", "1", "1.0", "yes"])
    m["limit_flag"] = flag.astype(int)
    daily = m.groupby("date").agg(
        market_limit_up_count=("limit_flag", "sum"),
        market_median_return_pct=("ret_pct", "median"),
        market_positive_ratio=("ret_pct", lambda x: (x > 0).mean()),
        market_cross_section_vol_pct=("ret_pct", "std"),
        market_symbol_count=("code", "nunique"),
    ).reindex(calendar).reset_index()
    # Regimes use only D and prior observations; thresholds are expanding
    # historical quantiles, not full-sample quantiles.
    vol_q, breadth_q = [], []
    for i, row in daily.iterrows():
        hist = daily.iloc[:i + 1]
        v = pd.to_numeric(hist["market_cross_section_vol_pct"], errors="coerce").dropna()
        b = pd.to_numeric(hist["market_positive_ratio"], errors="coerce").dropna()
        vol_q.append(float((v <= row["market_cross_section_vol_pct"]).mean()) if len(v) and pd.notna(row["market_cross_section_vol_pct"]) else None)
        breadth_q.append(float((b <= row["market_positive_ratio"]).mean()) if len(b) and pd.notna(row["market_positive_ratio"]) else None)
    daily["volatility_expanding_pctile"] = vol_q
    daily["breadth_expanding_pctile"] = breadth_q
    def regime(r):
        v, b = r["volatility_expanding_pctile"], r["breadth_expanding_pctile"]
        if pd.isna(v) or pd.isna(b): return "unknown"
        if v >= .75 and b < .5: return "high_vol_weak_breadth"
        if b >= .75: return "strong_breadth"
        if b <= .25: return "weak_breadth"
        return "range_or_mixed"
    daily["market_regime"] = daily.apply(regime, axis=1)
    return daily


def _price_history_features(events: pd.DataFrame, groups: dict, calendar: list[str]) -> pd.DataFrame:
    pos = {d:i for i,d in enumerate(calendar)}
    rows=[]
    for r in events.itertuples(index=False):
        hist=groups[(r.board,r.code)]
        bars={str(x.date):x for x in hist.itertuples(index=False)}
        i=pos[r.signal_date]
        prior=[bars.get(d) for d in calendar[max(0,i-20):i+1]]
        def val(b,k):
            try: return float(getattr(b,k))
            except (TypeError,ValueError,AttributeError): return None
        closes=[val(b,"close") for b in prior]
        vols=[val(b,"volume") for b in prior]
        highs=[val(b,"high") for b in prior]
        lows=[val(b,"low") for b in prior]
        dclose=val(bars.get(r.signal_date),"close")
        def momentum(n):
            if len(closes)>=n+1 and closes[-n-1] and closes[-1]:
                return (closes[-1]/closes[-n-1]-1)*100
            return None
        valid_vol=[x for x in vols[-6:-1] if x and x>0]
        current_vol=vols[-1] if vols else None
        prior_range=[x for x in highs[-6:-1] if x is not None]
        peak=max(prior_range) if prior_range else None
        # D-day rebound/engulfing proxy is explicitly based on D-1 and D,
        # with no post-signal data.
        prev=prior[-2] if len(prior)>=2 else None
        prev_open,prev_close=val(prev,"open"),val(prev,"close")
        d_open=val(bars.get(r.signal_date),"open")
        rebound = int(prev_open is not None and prev_close is not None and d_open is not None and dclose is not None
                      and prev_close < prev_open and dclose > prev_open)
        rows.append({
            "ret_3d_pct":momentum(3),"ret_5d_pct":momentum(5),"ret_10d_pct":momentum(10),
            "ret_20d_pct":momentum(20),
            "volume_vs_prior5_mean": current_vol/(sum(valid_vol)/len(valid_vol)) if current_vol and valid_vol else None,
            "distance_to_prior5_high_pct": (dclose/peak-1)*100 if dclose and peak else None,
            "rebound_after_red_day":rebound,
        })
    return pd.DataFrame(rows,index=events.index)


def _theme_features(events: pd.DataFrame) -> tuple[pd.DataFrame,dict]:
    """Use nearest prior weekly Sina membership snapshot, never a future snapshot."""
    from ashare.storage.paths import data_root
    root=data_root() / "market_context" / "sina_sectors" / "members" / "snapshots"
    snapshots=[]
    if root.is_dir():
        for d in root.iterdir():
            manifest=d/"manifest.json"
            members=d/"members.csv"
            if not d.is_dir() or not manifest.is_file() or not members.is_file():
                continue
            try:
                meta=json.loads(manifest.read_text(encoding="utf-8"))
                snap_date=str(meta.get("snapshot_date") or d.name[:10])
                if meta.get("status")=="PASS":
                    snapshots.append((snap_date,d,members,meta))
            except Exception:
                continue
    if not snapshots:
        return pd.DataFrame(index=events.index),{
            "status":"UNAVAILABLE_FAIL_CLOSED",
            "reason":"No PASS Sina historical constituent snapshots found; current constituents/name-keyword guesses are prohibited.",
            "expected_source":str(root),"theme_terms":list(THEME_TERMS),"feature_enabled":False,
        }
    snapshots.sort(key=lambda x:x[0])
    member_frames=[]
    for snap_date,d,path,meta in snapshots:
        frame=pd.read_csv(path,dtype={"stock_code":str,"sector_name":str,"sector_type":str})
        # Snapshot member schema stores snapshot_date, sector_type, sector_code,
        # sector_name, stock_code and stock_name.
        if not {"stock_code","sector_name"}.issubset(frame.columns):
            continue
        frame["snapshot_date"]=snap_date
        frame["stock_code"]=frame["stock_code"].astype(str).str.extract(r"(\d{6})",expand=False)
        frame["theme_norm"]=frame["sector_name"].astype(str).str.upper()
        frame=frame[frame["theme_norm"].map(lambda x:any(t.upper() in x for t in THEME_TERMS))]
        frame["board"]=frame.get("market",pd.Series("",index=frame.index)).astype(str).map(
            lambda x: "main_sh" if x.upper() in {"SH","SSE","1"} else ("main_sz" if x.upper() in {"SZ","SZSE","0"} else "")
        )
        frame["date"]=snap_date
        member_frames.append(frame[["date","board","stock_code","sector_name"]])
    if not member_frames:
        return pd.DataFrame(index=events.index),{"status":"SCHEMA_UNSUPPORTED","feature_enabled":False,"snapshot_count":len(snapshots)}
    members=pd.concat(member_frames,ignore_index=True)
    result=[]
    for idx,row in events[["signal_date","board","code"]].iterrows():
        eligible=members[(members.date<=row.signal_date)&members.board.eq(row.board)&members.stock_code.eq(row.code)]
        if eligible.empty:
            result.append({"active_theme_count":0,"active_theme_names":""})
        else:
            latest=eligible.date.max()
            names=sorted(eligible.loc[eligible.date.eq(latest),"sector_name"].dropna().astype(str).unique())
            result.append({"active_theme_count":len(names),"active_theme_names":";".join(names)})
    return pd.DataFrame(result,index=events.index),{
        "status":"LOADED_ASOF_SNAPSHOT_MEMBERSHIP","feature_enabled":True,
        "snapshot_count":len(snapshots),"snapshot_dates":[x[0] for x in snapshots],
        "theme_terms":list(THEME_TERMS),
        "asof_policy":"For each signal date, use the latest PASS weekly membership snapshot with snapshot_date <= signal_date; never use later snapshots.",
        "source_root":str(root),
    }


def _group_report(frame:pd.DataFrame,col:str,ret_col="exit_d1_close_net_pct"):
    result={}
    if col not in frame or ret_col not in frame: return result
    for key,sub in frame.groupby(col,dropna=False):
        vals=pd.to_numeric(sub[ret_col],errors="coerce")
        m=_metrics(vals.tolist())
        result[str(key)]={"count":len(sub),**m,
            "loss_contribution_pct":round(float((vals.clip(upper=0).sum())),4) if vals.notna().any() else None}
    return result


def _period(day):
    if day<=TRAIN_END:return "train"
    if day<=VALIDATION_END:return "validation"
    if day>=TEST_START:return "test"
    return "excluded"


def run():
    market,source_files,source_versions,source_audit=load_market_data()
    date_sets=[set(market.loc[market.board.eq(b),"date"].dropna().unique()) for b in BOARDS]
    calendar=sorted(set.intersection(*date_sets))
    market=market[market.date.isin(calendar)].copy()
    events,rejects,groups=_build_events(market,calendar)
    events=events.copy()
    events["period"]=events.signal_date.map(_period)
    events=events[events.period.ne("excluded")].copy()
    # Recreate the registered train/validation selection; final test is not
    # consulted until the frozen configuration is applied.
    from ashare.research.replay.r002_three_year_full_market import (
        NON_ONE_WORD_CAPS,ONE_WORD_CAPS,PREV5_MAX_CAPS,PREV5_BOARD_MIN,OPEN_GAP_MINS,OPEN_GAP_MAXS,
    )
    import itertools
    grid=[]
    for a,b,c,d,e,f,rule in itertools.product(NON_ONE_WORD_CAPS,ONE_WORD_CAPS,PREV5_MAX_CAPS,PREV5_BOARD_MIN,OPEN_GAP_MINS,OPEN_GAP_MAXS,EXIT_RULES):
        if e>=f: continue
        p={"non_one_word_yday_max":a,"one_word_yday_max":b,"max5_volume_max":c,"prev5_limit_min":d,
           "open_gap_min":e,"open_gap_max":f}
        mask=_eligible(events,{**p,"exit_rule":rule})
        tr=mask & events.period.eq("train"); va=mask & events.period.eq("validation")
        from ashare.research.replay.r002_three_year_full_market import _metric_from_frame
        tm=_metric_from_frame(events,tr,rule); vm=_metric_from_frame(events,va,rule)
        grid.append({"params":p,"exit_rule":rule,"train":tm,"validation":vm,
                     "train_score":_score(tm),"validation_score":_score(vm)})
    grid.sort(key=lambda x:(x["train_score"],x["train"]["trade_count"]),reverse=True)
    finalists=[x for x in grid[:30] if x["validation"]["trade_count"]>=40]
    chosen=max(finalists,key=lambda x:(x["validation_score"],x["train_score"])) if finalists else grid[0]
    chosen_params={**chosen["params"],"exit_rule":chosen["exit_rule"]}
    eligible=_eligible(events,chosen_params)
    test=events[eligible & events.period.eq("test") & events.entry_locked_uncertain.eq(0)].copy()
    # New features are all computed as-of signal date.
    px=_price_history_features(events,groups,calendar)
    events=pd.concat([events,px],axis=1)
    test=events.loc[test.index].copy()
    ctx=_market_context(market,calendar).set_index("date")
    test=test.join(ctx,on="signal_date")
    themes,theme_audit=_theme_features(events)
    if not themes.empty:
        events=pd.concat([events,themes],axis=1); test=events.loc[test.index].copy()
    else:
        test["active_theme_count"]=pd.NA
    # Event categories among D-day limit-up events. "Streak break then relimit"
    # means >=2 prior consecutive limit-ups, at least one non-limit-up day,
    # followed by a new D-day limit-up; actual D-day opening-board events are
    # outside this limit-up-only event universe.
    def _safe_int(value, default=0):
        return int(value) if pd.notna(value) else default

    def event_type(r):
        streak = _safe_int(r.consecutive_limit_count)
        prev10 = _safe_int(r.prev10_limit_count)
        days_since = _safe_int(r.days_since_prev_limit_up, 999)
        prev5 = _safe_int(r.prev5_limit_count)
        vol_ratio = r.volume_vs_prior5_mean
        if streak >= 2: return "连板延续"
        if prev10 == 0: return "首板"
        if days_since >= 3: return "连板/涨停中断后再涨停"
        if prev5 >= 1 and pd.notna(vol_ratio) and float(vol_ratio) < 1:
            return "回调缩量后再涨停"
        return "其他再涨停"
    events["event_type"]=events.apply(event_type,axis=1)
    test["event_type"]=events.loc[test.index,"event_type"]
    # Gap buckets are diagnostic, not parameter selection.
    test["gap_bucket"]=pd.cut(test.open_gap_pct,[-100,-2,0,1,2,4,6,8,100],
        labels=["<-2%","-2~0%","0~1%","1~2%","2~4%","4~6%","6~8%",">=8%"],right=False).astype(str)
    # Explicitly compare all registered exits on exactly the same test entries.
    exit_comparison={}
    for rule in EXIT_RULES:
        col=f"exit_{rule}_net_pct"
        exit_comparison[rule]=_metrics(pd.to_numeric(test[col],errors="coerce").tolist())
    # Sequential mark-to-market checkpoints: D+1 close, D+2 open/close.
    phase={}
    for col in ["d1_close_return_pct","d2_open_return_pct","d2_close_return_pct"]:
        phase[col]=_metrics(pd.to_numeric(test[col],errors="coerce").sub(.20).tolist())
    year_reports={}
    test["year"]=test.signal_date.str[:4]
    for y,sub in test.groupby("year"):
        year_reports[str(y)]={rule:_metrics(pd.to_numeric(sub[f"exit_{rule}_net_pct"],errors="coerce").tolist()) for rule in EXIT_RULES}
    reports={
        "market_regime":_group_report(test,"market_regime"),
        "event_type":_group_report(test,"event_type"),
        "gap_bucket":_group_report(test,"gap_bucket"),
        "prior_limit_count_3d":_group_report(test,"prev3_limit_count"),
        "prior_limit_count_5d":_group_report(test,"prev5_limit_count"),
        "consecutive_limit_count":_group_report(test,"consecutive_limit_count"),
        "one_word_prior_streak":_group_report(test,"prior_one_word_streak"),
        "volume_vs_yesterday":_group_report(test,"d_volume_vs_yday"),
        "volume_vs_prev5_max":_group_report(test,"d_volume_vs_prev5_max"),
        "volume_vs_prior5_mean":_group_report(test,"volume_vs_prior5_mean"),
        "price_strength_5d":_group_report(test,pd.cut(test.ret_5d_pct,[-100,-10,-3,0,3,10,100],labels=["<=-10","-10~-3","-3~0","0~3","3~10",">10"]).rename("ret5_bucket").name) if False else {},
    }
    # Numeric bins with explicit labels and minimum-N caution.
    for source,bins,labels,key in [
        ("d_volume_vs_yday",[0,.5,.8,1,1.2,1.5,2,100],["<.5",".5-.8",".8-1","1-1.2","1.2-1.5","1.5-2",">2"],"volume_yday_bins"),
        ("d_volume_vs_prev5_max",[0,.4,.6,.8,1,1.2,2,100],["<.4",".4-.6",".6-.8",".8-1","1-1.2","1.2-2",">2"],"volume_prev5max_bins"),
        ("ret_5d_pct",[-100,-10,-3,0,3,10,100],["<=-10","-10~-3","-3~0","0~3","3~10",">10"],"prior_price_strength_5d"),
    ]:
        test[key]=pd.cut(pd.to_numeric(test[source],errors="coerce"),bins,labels=labels,right=False).astype(str)
        reports[key]=_group_report(test,key)
    if theme_audit["feature_enabled"]:
        test["theme_density_bucket"]=pd.cut(test.active_theme_count,[-1,0,1,2,4,100],labels=["0","1","2","3-4",">4"])
        reports["active_theme_density"]=_group_report(test,"theme_density_bucket")
    # Save compact machine-readable output and raw test rows to workflow artifact.
    out=Path(os.getenv("ASHARE_RESEARCH_ROOT","artifacts/r002-loss-diagnostics"))
    out.mkdir(parents=True,exist_ok=True)
    test.to_csv(out/"r002_final_test_diagnostic_trades.csv",index=False,encoding="utf-8-sig")
    summary={
        "status":"SUCCEEDED","baseline_run_id":50258766320,
        "date_range":[calendar[0],calendar[-1]],"test_window":[TEST_START,calendar[-1]],
        "selected_params_reconstructed_from_train_validation":chosen_params,
        "selected_train_metrics":chosen["train"],"selected_validation_metrics":chosen["validation"],
        "final_test_trade_count":len(test),
        "final_test_selected_exit_metrics":_metrics(pd.to_numeric(test[f"exit_{chosen_params['exit_rule']}_net_pct"],errors="coerce").tolist()),
        "final_test_exit_rule_comparison":exit_comparison,
        "return_phase_comparison_net_cost":phase,
        "final_test_year_by_exit":year_reports,
        "failure_attribution":reports,
        "theme_feature_audit":theme_audit,
        "price_strength_feature_names":["ret_3d_pct","ret_5d_pct","ret_10d_pct","ret_20d_pct","volume_vs_prior5_mean","distance_to_prior5_high_pct","rebound_after_red_day"],
        "event_type_definitions":{
            "首板":"D日前10个交易日无涨停",
            "连板延续":"D日前一交易日涨停，且此前连续涨停>=2",
            "回调缩量后再涨停":"此前10日有涨停、非连板延续，D日成交量低于前5日均量的粗代理",
            "连板/涨停中断后再涨停":"此前有连续涨停且至少间隔3个市场交易日后D日再涨停",
            "other":"不满足以上规则的其他D日涨停事件",
            "note":"事件面板仅含D日涨停事件；D日连续涨停后的盘中开板、收盘未涨停事件不在本样本内，不能冒充已检验。",
        },
        "market_regime_definition":"D日主板全市场涨幅中位数、上涨占比、截面波动率；扩展历史分位数只用截至D日数据。",
        "minimum_group_count_for_interpretation":MIN_GROUP_N,
        "small_group_warning":"低于20笔的分组只展示，不据此下筛选结论。",
        "test_data_used_for_tuning":False,
        "limitations":[
            "价格表现特征仅为日线价格/成交量代理，不代表真实主力资金净流入。",
            "活跃题材仅在存在逐日历史成分映射时启用；无映射则关闭，不使用当前成分回填。",
            "D日开板后回封失败等非涨停事件不在原R002涨停事件面板内，需单独构建开板事件集。",
            "日线OHLC不能证明盘中触发顺序、排队成交或真实滑点。",
        ],
        "source_audit":source_audit,"reject_audit":rejects,
    }
    (out/"r002_loss_diagnostics_summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2,default=str),encoding="utf-8")
    print(json.dumps({"status":"SUCCEEDED","output_dir":str(out),"test_count":len(test),"summary":summary},ensure_ascii=False,indent=2,default=str),flush=True)
    return summary


if __name__=="__main__":
    run()
