#!/usr/bin/env python3
"""Second-round daily A-share replay using completed daily bars only."""
import csv, json, math
from collections import defaultdict
from pathlib import Path

from ashare.features.daily_price import candle_metrics, deviation_pct, moving_average_with_signal
from ashare.features.volume import previous_volume_vs_prior3_average, volume_ratio
from ashare.strategies.adapters import evaluate_ab_daily_rows

BOARDS=("main_sh","main_sz","star","chinext")
HORIZONS=(1,2,3,5)
SLIPPAGE_BPS=(0,5,10,20)
COMMISSION_RATE=0.0003
STAMP_DUTY_RATE=0.0005
TRANSFER_RATE=0.00001
ROOT=Path(__file__).resolve().parent
OUT=ROOT/"output"/"hybrid_55day_v2"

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
    if not rows:
        path.write_text("no_data\n",encoding="utf-8")
        return
    fields=[]
    for row in rows:
        for key in row:
            if key not in fields: fields.append(key)
    with path.open("w",newline="",encoding="utf-8-sig") as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction="ignore")
        w.writeheader(); w.writerows(rows)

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
    if entry is None or exit_price is None or entry<=0: return None
    buy=entry*(1+slip_bps/10000); sell=exit_price*(1-slip_bps/10000)
    buy_cost=buy*(1+COMMISSION_RATE+TRANSFER_RATE)
    sell_proceeds=sell*(1-COMMISSION_RATE-TRANSFER_RATE-STAMP_DUTY_RATE)
    return sell_proceeds/buy_cost-1

def load_data():
    """Load the already-collected daily CSVs directly; quality-report files are not prerequisites."""
    board_data={}; date_sets=[]; source_audit={}
    for board in BOARDS:
        folder=ROOT/"data"/"boards"/board/"daily"
        if not folder.exists():
            raise RuntimeError("Missing daily data folder: "+str(folder))
        files=sorted(folder.glob("*.csv"))
        if not files:
            raise RuntimeError("No daily CSV files found for "+board+": "+str(folder))
        date_files={p.stem:p for p in files}
        date_sets.append(set(date_files))
        stocks=defaultdict(dict)
        row_count=0
        for path in files:
            rows=read_csv(path)
            if not rows:
                raise RuntimeError("Empty daily CSV file: "+str(path))
            required={"date","code","open","high","low","close","volume"}
            missing=required-set(rows[0].keys())
            if missing:
                raise RuntimeError("Missing required columns in %s: %s"%(path,sorted(missing)))
            for row in rows:
                code=row.get("code","").strip(); day=row.get("date","").strip()
                if not code or not day:
                    raise RuntimeError("Blank code/date in daily CSV: "+str(path))
                stocks[code][day]=row
                row_count+=1
        board_data[board]={"dates":date_files,"stocks":stocks}
        source_audit[board]={"daily_csv_files":len(files),"stock_codes":len(stocks),
                             "rows_loaded":row_count,"first_file_date":min(date_files),
                             "last_file_date":max(date_files)}
    common=sorted(set.intersection(*date_sets))
    if len(common)<60:
        raise RuntimeError("Only %d common trading-date files across four boards; need 60"%len(common))
    return board_data,common[-60:],source_audit

def classify_day(row,hist,board):
    op,hi,lo,cl,vol=(num(row,k) for k in ("open","high","low","close","volume"))
    if None in (op,hi,lo,cl,vol) or hi<=lo or vol<=0: return None
    prev=hist[-1]; prev_close=num(prev,"close"); prev_vol=num(prev,"volume")
    if prev_close is None or prev_vol is None or prev_vol<=0: return None
    prior5=hist[-5:]
    if len(prior5)<5: return None
    vols=[num(x,"volume") for x in prior5]; closes=[num(x,"close") for x in prior5]
    highs=[num(x,"high") for x in prior5]; lows=[num(x,"low") for x in prior5]
    if any(x is None for x in vols+closes+highs+lows): return None
    prev3_avg=sum(vols[-4:-1])/3
    try:
        vol_ratio=volume_ratio(vol,prev_vol)
    except ValueError:
        vol_ratio=vol/prev_vol
    if prev3_avg>0:
        try:
            prev_shrink=previous_volume_vs_prior3_average(vols[-4:])
        except ValueError:
            prev_shrink=prev_vol/prev3_avg
    else:
        prev_shrink=999
    try:
        ma5=moving_average_with_signal(closes[-4:],cl,window=5)
        dev=deviation_pct(cl,ma5) if ma5>0 else 999
        candle=candle_metrics(op,hi,lo,cl)
        close_pos=candle["close_position"]
        upper=candle["upper_shadow_ratio"]
        lower=candle["lower_shadow_ratio"]
    except ValueError:
        ma5=(sum(closes[-4:])+cl)/5; dev=(cl/ma5-1)*100 if ma5>0 else 999
        close_pos=(cl-lo)/(hi-lo); upper=(hi-max(op,cl))/(hi-lo); lower=(min(op,cl)-lo)/(hi-lo)
    # Daily full-session volume ratio is a proxy, not equivalent to the 14:45 intraday ratio.
    checks=[cl>op,cl>prev_close,1.1<=vol_ratio<=3.5,prev_shrink<=0.85,0<=dev<=6,upper<=0.45,cl>lo]
    if not all(checks): return None
    ab=evaluate_ab_daily_rows(
        prior5,
        signal_close=cl,
        close_position=close_pos,
        a_close_position_min=0.60,
        b_close_position_min=0.70,
        b_range_max_pct=12.0,
    )
    a_pass=ab["pattern_a"]
    b_pass=ab["pattern_b"]
    prior_range=ab["prior5_range_pct"]
    if not (a_pass or b_pass): return None
    vol_score=max(0,15-abs(vol_ratio-1.8)*5)
    dev_score=max(0,15-abs(dev-2.5)*3)
    contraction_score=max(0,min(15,(0.85-prev_shrink)*20))
    body_score=max(0,min(10,(cl-op)/(hi-lo)*10))
    score=close_pos*20+vol_score+dev_score+contraction_score+body_score+(5 if a_pass else 0)+(5 if b_pass else 0)
    return {"ma5":ma5,"ma5_deviation_pct":dev,"volume_ratio_today_vs_prev":vol_ratio,
            "yesterday_vs_prev3_avg_volume":prev_shrink,"close_position":close_pos,
            "upper_shadow_ratio":upper,"lower_shadow_ratio":lower,"prior5_range_pct":prior_range,
            "A":a_pass,"B":b_pass,"score":round(score,3),"prev_close":prev_close,
            "limit_up":is_limit_up(row,prev_close,board)}

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    board_data,dates,source_audit=load_data()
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

    write_csv(OUT/"hybrid_daily_v2_candidates.csv",events)
    write_csv(OUT/"hybrid_daily_v2_daily_summary.csv",daily_rows)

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
    write_csv(OUT/"hybrid_daily_v2_tuowei_20261126_case.csv",case_rows)

    gap_bins=[("0_to_2_pct",0,2),("2_to_4_pct",2,4),("4_to_6_pct",4,6),("6pct_plus",6,float("inf"))]
    gap_summary=[]
    for label,low,high in gap_bins:
        subset=[e for e in events if e["trade_path"]=="limit_up_next_day_open" and e["next_day_buy_eligible"]
                and e["next_day_open_gap_pct"] is not None and low<=e["next_day_open_gap_pct"]<high]
        for h in HORIZONS:
            vals=[e.get("net_%dd_10bps_pct"%h) for e in subset]
            m=metrics([v/100 for v in vals if v is not None])
            gap_summary.append({"gap_bin":label,"holding_sessions_after_entry":h,**m})
    write_csv(OUT/"hybrid_daily_v2_nextday_gap_bins.csv",gap_summary)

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
    (OUT/"hybrid_daily_v2_summary.json").write_text(json.dumps(
        {"input_data_audit":source_audit,"signal_dates":signal_dates,"warmup_sessions":warmup,
         "forward_sessions_reserved":0,"signal_date_count":len(signal_dates),
         "performance":summary},ensure_ascii=False,indent=2),encoding="utf-8")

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
    write_csv(OUT/"hybrid_daily_v2_topn_portfolio.csv",portfolio)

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
    write_csv(OUT/"hybrid_daily_v2_cost_sensitivity.csv",cost_rows)

    total=len(events); close_n=sum(e["trade_path"]=="same_day_close_reference" for e in events)
    obs_n=sum(e["trade_path"]=="limit_up_next_day_open" for e in events)
    buy_n=sum(e["trade_path"]=="limit_up_next_day_open" and e["next_day_buy_eligible"] for e in events)
    lines=["# A股日线第二轮回测 v2","",
           "- 数据窗口：%s 至 %s，共60个共同交易日文件"%(dates[0],dates[-1]),
           "- 选股日：%d天（前5个交易日仅作形态预热；末端不足的未来收益按缺失处理，不补造数据）"%len(signal_dates),
           "- 候选事件：%d；当日收盘参考可买：%d；涨停次日观察：%d；次日开盘假设可买：%d"%(total,close_n,obs_n,buy_n),
           "- A/B为可重叠标签，不作为两套互斥策略。",
           "- 非涨停候选以选股日收盘价为买入参考；收盘涨停候选不计入当日买入，转入次日观察池，次日高开且非一字涨停时按开盘价假设成交。",
           "- 收益按买入后第1/2/3/5个完整交易日收盘计算，遵守T+1。",
           "- 默认成本：买卖双边佣金各0.03%、卖出印花税0.05%、双边过户费各0.001%；滑点敏感性为每边0/5/10/20bps。",
           "- 日线无法证明开盘后承接、排队成交、尾盘集合竞价真实成交；一字涨停次日按不可成交处理。",
           "- 未计最低5元佣金、整手约束、账户规模冲击成本；历史退市股仅覆盖历史接口可返回部分。",
           "- 日线全天量比不等价于14:45累计量比；本轮是日线代理模型，不声称复现14:45信号。",
           "- Top3/5/10资金曲线为每日收盘买入、下一交易日收盘退出的一日非重叠组合；其他持有期为事件/选股日等权统计。",
           "","## 默认10bps/每边成本下的路径统计","","|交易路径|持有期|事件数|事件胜率|事件平均净收益|选股日胜率|选股日平均净收益|","|---|---:|---:|---:|---:|---:|---:|"]
    for item in summary:
        e=item["event_weighted"]; d=item["signal_day_equal_weighted"]
        lines.append("|%s|%d|%s|%s|%s|%s|%s|"%(item["trade_path"],item["holding_sessions_after_entry"],
          e["n"],e["win_rate_pct"],e["mean_net_pct"],d["win_rate_pct"],d["mean_net_pct"]))
    lines.extend(["","## 输出文件","",
      "- hybrid_daily_v2_candidates.csv：候选及交易路径明细",
      "- hybrid_daily_v2_daily_summary.csv：逐日候选与可买数量",
      "- hybrid_daily_v2_nextday_gap_bins.csv：涨停次日高开幅度分箱",
      "- hybrid_daily_v2_topn_portfolio.csv：Top3/5/10每日一日组合净值与回撤",
      "- hybrid_daily_v2_cost_sensitivity.csv：滑点敏感性",
      "- hybrid_daily_v2_tuowei_20261126_case.csv：拓维信息11月26日案例核验",
      "- hybrid_daily_v2_summary.json：结构化汇总及数据质量报告"])
    (OUT/"hybrid_daily_v2_report.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    print("\n".join(lines),flush=True)

if __name__=="__main__": main()
