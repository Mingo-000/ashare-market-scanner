#!/usr/bin/env python3
"""Hybrid 55-session A-share replay: Tencent 5m for latest 13 sessions, daily close before that."""
import concurrent.futures as cf
import csv, json, os, time
from collections import defaultdict
from pathlib import Path
import pandas as pd

ROOT=Path(__file__).resolve().parent
OUT=ROOT/"output"/"hybrid_55day"
OUT.mkdir(parents=True,exist_ok=True)
TARGET=os.getenv("TARGET_TIME","14:40")
RECENT_M5=int(os.getenv("M5_RECENT_SESSIONS","13"))
MIN_COVERAGE=float(os.getenv("MIN_COVERAGE","0.98"))
os.environ["TARGET_TIME"]=TARGET
from ashare.analysis.afternoon_1440 import BOARDS, evaluate
from ashare.collectors.afternoon_1440 import fetch, load_universe
from ashare.config import load_strategy_params
from ashare.storage.paths import data_root

P=load_strategy_params()



def daily_evaluate(stock, hist_all, trade_date):
    hist=hist_all[pd.to_datetime(hist_all["date"],errors="coerce")<pd.Timestamp(trade_date)].copy()
    day=hist_all[pd.to_datetime(hist_all["date"],errors="coerce")==pd.Timestamp(trade_date)]
    if len(day)==0:return None,"missing_daily_bar"
    if len(hist)<5:return None,"insufficient_daily_history"
    hist=hist.sort_values("date").reset_index(drop=True)
    today=day.sort_values("date").iloc[-1]
    prev=hist.iloc[-1]
    op=float(today["open"]); hi=float(today["high"]); lo=float(today["low"]); cl=float(today["close"])
    vol=float(today["volume"]); prevvol=float(prev["volume"])
    prev3=float(hist["volume"].iloc[:-1].tail(3).mean())
    if hi<=lo or min(vol,prevvol,prev3)<=0:return None,"invalid_daily_ohlcv"
    vol_multiple=vol/prevvol
    prev_shrink=prevvol/prev3
    ma5=(float(hist["close"].tail(4).sum())+cl)/5
    dev=(cl/ma5-1)*100 if ma5>0 else 999
    rng=hi-lo; pos=(cl-lo)/rng
    lower=(min(op,cl)-lo)/rng
    upper=(hi-max(op,cl))/rng
    tests=[
      ("阳线（收盘>开盘）",cl>op),
      ("收盘高于昨收",cl>float(prev["close"])),
      ("当日全天成交量/前一交易日全天成交量1.1–3.5倍",P["today_vs_prevday_min"]<=vol_multiple<=scanner.P["today_vs_prevday_max"]),
      ("昨日成交量/此前3个交易日全天均量≤0.85",prev_shrink<=scanner.P["yesterday_volume_ratio_max"]),
      ("MA5乖离率0%–6%",scanner.P["ma5_deviation_min"]<=dev<=scanner.P["ma5_deviation_max"]),
      ("上影线比例≤45%",upper<=scanner.P["upper_shadow_ratio_max"]),
      ("收盘价高于当日最低价",cl>lo),
    ]
    first_failed=next((name for name,ok in tests if not ok),"")
    base=not first_failed
    recent=hist.tail(5)
    weak=(len(recent)==5 and float(recent["close"].iloc[-1])<float(recent["close"].iloc[0])
          and float(recent["volume"].tail(2).mean())<float(recent["volume"].head(3).mean()))
    a_pass=bool(base and weak and pos>=scanner.P["close_position_a_min"])
    brange=(float(recent["high"].max())-float(recent["low"].min()))/max(float(recent["close"].mean()),0.01)*100 if len(recent)==5 else 999
    contract=(len(recent)==5 and float(recent["volume"].tail(2).mean())<float(recent["volume"].head(3).mean()))
    b_pass=bool(base and brange<=scanner.P["b_range_max_pct"] and contract and cl>=float(recent["close"].mean()) and pos>=scanner.P["close_position_b_min"])
    types=(["A"] if a_pass else [])+(["B"] if b_pass else [])
    if base and not types:first_failed="A/B形态条件未通过"
    rec={"board":stock["board"],"board_name":BOARDS[stock["board"]],"code":stock["code"],"name":stock["name"],
      "bar_time":trade_date+" 15:00","session_open":op,"session_high":hi,"session_low":lo,"session_close":cl,
      "today_cum_volume_to_1445":None,"today_vs_previous_day_volume_multiple":vol_multiple,
      "previous_day_full_volume":prevvol,"yesterday_close":float(prev["close"]),
      "previous_3day_avg_volume":prev3,"yesterday_vs_previous_3day_avg_multiple":prev_shrink,
      "ma5":ma5,"ma5_deviation_pct":dev,"lower_shadow_ratio":lower,"upper_shadow_ratio":upper,
      "close_position":pos,"base_pass":base,"pattern_A_pass":a_pass,"pattern_B_pass":b_pass,
      "final_candidate":bool(types),"first_failed_filter":first_failed,"types":types,
      "pattern":"；".join((["A类：近期走弱缩量后探底回升"] if a_pass else [])+(["B类：区间缩量整理后转强"] if b_pass else [])),
      "selection_data_method":"daily_close","entry_price":cl}
    return rec,("candidate" if types else (first_failed or "base_filter_not_met"))

def perf_for(rec, hist):
    future=hist[pd.to_datetime(hist["date"],errors="coerce")>pd.Timestamp(rec["trade_date"])].sort_values("date").head(5)
    entry=float(rec["entry_price"])
    out={"next_1d_pct":None,"next_3d_pct":None,"next_5d_pct":None,
         "next5_max_gain_pct":None,"next5_max_drawdown_pct":None,"forward_sessions_available":len(future)}
    for n in (1,3,5):
        if len(future)>=n:out[f"next_{n}d_pct"]=round((float(future.iloc[n-1]["close"])/entry-1)*100,3)
    if len(future):
        out["next5_max_gain_pct"]=round((float(future["high"].max())/entry-1)*100,3)
        out["next5_max_drawdown_pct"]=round((float(future["low"].min())/entry-1)*100,3)
    return out

def stats(items,key):
    vals=[float(x[key]) for x in items if x.get(key) is not None]
    if not vals:return {"n":0,"win_rate_pct":None,"mean_pct":None,"median_pct":None,"profit_factor":None}
    wins=[x for x in vals if x>0]; losses=[x for x in vals if x<0]
    pf=(sum(wins)/abs(sum(losses))) if losses and sum(losses)!=0 else (None if not wins else "no_losses")
    return {"n":len(vals),"win_rate_pct":round(len(wins)/len(vals)*100,2),
            "mean_pct":round(sum(vals)/len(vals),3),"median_pct":round(float(pd.Series(vals).median()),3),
            "profit_factor":round(pf,3) if isinstance(pf,(int,float)) else pf}

def main():
    t0=time.monotonic()
    def load_history(board):
    files=sorted((data_root()/"boards"/board/"daily").glob("*.csv"))
    if not files: raise RuntimeError(f"{board}: no daily history CSV files")
    d=pd.concat([pd.read_csv(f,dtype={"code":str},encoding="utf-8-sig") for f in files],ignore_index=True)
    d["date"]=pd.to_datetime(d["date"],errors="coerce")
    for c in ("open","high","low","close","volume"): d[c]=pd.to_numeric(d[c],errors="coerce")
    d=d.dropna(subset=["date","open","high","low","close","volume"])
    d=d.sort_values(["code","date"]).drop_duplicates(["code","date"],keep="last")
    return {str(k):g.reset_index(drop=True) for k,g in d.groupby("code")}

def main():
    t0=time.monotonic()
    histories={b:load_history(b) for b in BOARDS}
    all_dates=sorted({pd.Timestamp(d).strftime("%Y-%m-%d") for b in BOARDS for g in histories[b].values() for d in g["date"].dropna().unique()})
    if len(all_dates)<55:raise RuntimeError(f"Need at least 55 daily sessions, got {len(all_dates)}")
    selection_dates=all_dates[-55:]
    recent_dates=set(all_dates[-RECENT_M5:])
    print(f"Daily sessions={len(all_dates)}; replay={selection_dates[0]}..{selection_dates[-1]} ({len(selection_dates)} sessions); 5m dates={sorted(recent_dates)}",flush=True)
    # Fetch Tencent m5 history once per stock, not once per stock per date.
    bars_by_board={}; fetch_errors={}
    for board in BOARDS:
        stocks=load_universe(board)
        results={}; errors=[]
        with cf.ThreadPoolExecutor(max_workers=20) as pool:
            futures={pool.submit(fetch,s,all_dates[-1]):s for s in stocks}
            for f in cf.as_completed(futures):
                s=futures[f]
                try:
                    _,bars,diag=f.result(); results[s["sec_code"]]=bars
                except Exception as e:
                    errors.append({"code":s["code"],"error":repr(e)[:180]})
        bars_by_board[board]=results
        fetch_errors[board]=errors
        print(f"Fetched {board}: {len(results)}/{len(stocks)} stocks; errors={len(errors)}",flush=True)
    all_events=[]; daily_summaries=[]; board_summaries=[]
    for trade_date in selection_dates:
        source="5m_1445" if trade_date in recent_dates else "daily_close"
        date_events=[]
        for board in BOARDS:
            stocks=scanner.load_universe(board)
            daily=histories[board]
            bars_map=bars_by_board[board]
            valid=0; candidates=[]; missing=0
            for stock in stocks:
                hist=daily.get(stock["sec_code"])
                if hist is None:
                    missing+=1; continue
                if source=="5m_1445":
                    bars=bars_map.get(stock["sec_code"],[])
                    if any(x["dt"].strftime("%Y-%m-%d %H:%M")==f"{trade_date} {TARGET}" for x in bars):valid+=1
                    rec,reason=evaluate(stock,bars,hist,trade_date,P,TARGET)
                    method="5m_1445"
                else:
                    day=hist[pd.to_datetime(hist["date"],errors="coerce")==pd.Timestamp(trade_date)]
                    if len(day):valid+=1
                    rec,reason=daily_evaluate(stock,hist,trade_date)
                    method="daily_close"
                if rec and rec.get("final_candidate"):
                    rec["trade_date"]=trade_date
                    rec["selection_data_method"]=method
                    rec["entry_price"]=float(rec["session_close"])
                    rec.update(perf_for(rec,hist))
                    candidates.append(rec)
            coverage=valid/max(len(stocks),1)
            status="PASS" if coverage>=MIN_COVERAGE else "DATA_INCOMPLETE"
            if status!="PASS":candidates=[]
            date_events.extend(candidates)
            board_summaries.append({"trade_date":trade_date,"board":board,"board_name":BOARDS[board],
              "data_method":source,"universe_count":len(stocks),"valid_data_count":valid,
              "coverage_pct":round(coverage*100,2),"missing_history_stocks":missing,
              "request_errors":len(fetch_errors[board]) if source=="5m_1445" else 0,
              "candidate_count":len(candidates),"status":status})
        all_events.extend(date_events)
        daily_summaries.append({"trade_date":trade_date,"data_method":source,"candidate_count":len(date_events),
          "A_count":sum("A" in x.get("types",[]) for x in date_events),
          "B_count":sum("B" in x.get("types",[]) for x in date_events),
          "forward_1d_n":sum(x.get("next_1d_pct") is not None for x in date_events),
          "forward_3d_n":sum(x.get("next_3d_pct") is not None for x in date_events),
          "forward_5d_n":sum(x.get("next_5d_pct") is not None for x in date_events)})
        print(f"{trade_date} {source}: candidates={len(date_events)}",flush=True)
    # Board/overall performance; candidate event is one stock on one selection date.
    performance={}
    for key in ("next_1d_pct","next_3d_pct","next_5d_pct","next5_max_gain_pct","next5_max_drawdown_pct"):
        performance[key]=stats(all_events,key)
    performance["by_pattern"]={}
    for pattern in ("A","B"):
        items=[x for x in all_events if pattern in x.get("types",[])]
        performance["by_pattern"][pattern]={k:stats(items,k) for k in ("next_1d_pct","next_3d_pct","next_5d_pct")}
    performance["by_board"]={}
    for board in BOARDS:
        items=[x for x in all_events if x["board"]==board]
        performance["by_board"][board]={k:stats(items,k) for k in ("next_1d_pct","next_3d_pct","next_5d_pct")}
    # Market breadth/volume context is measured, not assigned arbitrary phase thresholds in this first pass.
    market_context=[]
    for trade_date in selection_dates:
        adv=total=0; returns=[]; vol_ratios=[]
        for board in BOARDS:
            for code,g in histories[board].items():
                g=g.sort_values("date")
                row=g[pd.to_datetime(g["date"],errors="coerce")==pd.Timestamp(trade_date)]
                prior=g[pd.to_datetime(g["date"],errors="coerce")<pd.Timestamp(trade_date)].tail(1)
                if len(row) and len(prior):
                    r=row.iloc[-1]; p=prior.iloc[-1]
                    total+=1; adv+=int(float(r["close"])>float(p["close"]))
                    if float(p["close"])>0:returns.append((float(r["close"])/float(p["close"])-1)*100)
                    if float(p["volume"])>0:vol_ratios.append(float(r["volume"])/float(p["volume"]))
        market_context.append({"trade_date":trade_date,"stocks_with_data":total,
          "advancer_ratio_pct":round(adv/total*100,2) if total else None,
          "mean_daily_return_pct":round(sum(returns)/len(returns),3) if returns else None,
          "median_daily_return_pct":round(float(pd.Series(returns).median()),3) if returns else None,
          "mean_volume_vs_previous_day":round(sum(vol_ratios)/len(vol_ratios),3) if vol_ratios else None,
          "phase_label":"待结合行业/概念板块数据标定"})
    # CSVs
    candidate_path=OUT/"hybrid_55day_candidates.csv"
    if all_events:
        fields=[]
        for x in all_events:
            for k,v in x.items():
                if not isinstance(v,(dict,list)) and k not in fields:fields.append(k)
        with candidate_path.open("w",encoding="utf-8-sig",newline="") as f:
            w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
            for x in all_events:w.writerow({k:"/".join(v) if isinstance(v,list) else v for k,v in x.items() if k in fields})
    else:
        candidate_path.write_text("no_candidates\n",encoding="utf-8")
    summary_path=OUT/"hybrid_55day_daily_summary.csv"
    with summary_path.open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(daily_summaries[0].keys()));w.writeheader();w.writerows(daily_summaries)
    board_path=OUT/"hybrid_55day_board_coverage.csv"
    with board_path.open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(board_summaries[0].keys()));w.writeheader();w.writerows(board_summaries)
    context_path=OUT/"hybrid_55day_market_context.csv"
    with context_path.open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(market_context[0].keys()));w.writeheader();w.writerows(market_context)
    report={"test_type":"first_round_baseline_hybrid_replay","selection_period":{"start":selection_dates[0],"end":selection_dates[-1],"sessions":len(selection_dates)},
      "daily_data_sessions_available":len(all_dates),"daily_data_range":{"start":all_dates[0],"end":all_dates[-1]},
      "source_rule":{"latest_trading_sessions":RECENT_M5,"recent_method":f"Tencent native 5m target {TARGET}","older_method":"BaoStock daily OHLCV; entry at daily close"},
      "target_time":TARGET,"min_coverage":MIN_COVERAGE,"universe_scope":"current active board universe; historical delisted/ST membership audit not available",
      "strategy_parameters":scanner.P,"candidate_event_count":len(all_events),"performance":performance,
      "board_coverage_summary":{"rows":len(board_summaries),"failed_rows":sum(x["status"]!="PASS" for x in board_summaries),
        "min_coverage_pct":min(x["coverage_pct"] for x in board_summaries) if board_summaries else None},
      "market_phase_note":"First pass records breadth, returns and volume context only. Industry/concept historical membership is not yet present; phase labels are intentionally not fabricated.",
      "fetch_errors":fetch_errors,"daily_summary":daily_summaries,"board_summary":board_summaries,
      "market_context":market_context,"elapsed_seconds":round(time.monotonic()-t0,1)}
    (OUT/"hybrid_55day_report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2,default=str),encoding="utf-8")
    lines=["# A股四板块55交易日混合数据回测（第一轮）","",
      f"- 选股日期：{selection_dates[0]} 至 {selection_dates[-1]}（{len(selection_dates)}个交易日）",
      f"- 数据源：最近{RECENT_M5}个交易日使用腾讯5分钟K线；其余使用BaoStock日线收盘价",
      f"- 候选事件：{len(all_events)}",
      f"- 覆盖率最低值：{report['board_coverage_summary']['min_coverage_pct']}%",
      f"- 回测耗时：{report['elapsed_seconds']}秒","",
      "## 收益统计（未扣除佣金、印花税、滑点）","",
      "|指标|样本数|上涨率|平均收益|中位数|Profit Factor|",
      "|---|---:|---:|---:|---:|---:|"]
    for k,label in [("next_1d_pct","次日收盘"),("next_3d_pct","第3日收盘"),("next_5d_pct","第5日收盘")]:
        s=performance[k];lines.append(f"|{label}|{s['n']}|{s['win_rate_pct']}%|{s['mean_pct']}%|{s['median_pct']}%|{s['profit_factor']}|")
    lines += ["","## A/B形态表现",""]
    for p in ("A","B"):
        lines.append(f"### {p}类")
        for k in ("next_1d_pct","next_3d_pct","next_5d_pct"):
            lines.append(f"- {k}: {performance['by_pattern'][p][k]}")
    lines += ["","## 数据边界","",
      "- 5分钟与日线两类样本分别标记；较早日期只用当日收盘价，不构造盘中价格。",
      "- 当前股票池未完成历史退市/ST股票审计，存在幸存者偏差。",
      "- 行业/概念历史成分数据尚未接入，因此本轮只记录市场宽度、收益和量能，不伪造题材周期标签。",
      "- 收益按选股参考价至未来日线收盘价计算，未计交易成本、滑点、涨跌停不可成交等因素。",
      "- 这是基准首轮测试，不据此宣称策略已具备实盘有效性。"]
    (OUT/"hybrid_55day_report.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    print(json.dumps({"selection_period":report["selection_period"],"events":len(all_events),
      "performance":performance,"coverage":report["board_coverage_summary"],
      "elapsed_seconds":report["elapsed_seconds"]},ensure_ascii=False),flush=True)

if __name__=="__main__":main()
