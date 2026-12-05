"""Daily-close market-data analysis and strategy signal evaluation.

This module evaluates one stock against the unchanged 15:30 close-scan rules.
It performs no network requests, filesystem reads, report generation or email.
"""
import pandas as pd

from ashare.features.daily_price import candle_metrics, deviation_pct, moving_average_with_signal
from ashare.features.volume import previous_volume_vs_prior3_average as calc_prior3_shrink, volume_ratio as calc_volume_ratio
from ashare.strategies.adapters import evaluate_ab_daily_rows


def evaluate_daily_close(board, stock, hist, trade_date, params, board_names):
    code=str(stock["code"]); name=str(stock["name"])
    if "ST" in name.upper() or "退" in name: return None,"excluded_st_delisting"
    if hist is None: return None,"missing_daily_history"
    hist=hist[hist.date<=pd.Timestamp(trade_date)].sort_values("date").reset_index(drop=True)
    if len(hist)<7 or hist.iloc[-1].date.strftime("%Y-%m-%d")!=trade_date: return None,"missing_target_daily_bar"
    today=hist.iloc[-1]; prior=hist.iloc[:-1]
    if len(prior)<5: return None,"insufficient_history"
    prev=prior.iloc[-1]
    if min(float(today.low),float(today.high),float(today.open),float(today.close))<=0 or today.high<=today.low or prev.volume<=0:
        return None,"invalid_daily_bar"
    try:
        vol_ratio=calc_volume_ratio(float(today.volume),float(prev.volume))
    except ValueError:
        vol_ratio=float(today.volume)/float(prev.volume)
    prev3=float(prior.volume.iloc[-4:-1].mean())
    if prev3>0:
        try:
            shrink=calc_prior3_shrink(prior.volume.tail(4).tolist())
        except ValueError:
            shrink=float(prev.volume)/prev3
    else:
        shrink=None
    try:
        ma5=moving_average_with_signal(prior.close.tail(4).tolist(),float(today.close),window=5)
        dev=deviation_pct(float(today.close),ma5) if ma5>0 else 999
        candle=candle_metrics(float(today.open),float(today.high),float(today.low),float(today.close))
        close_pos=candle["close_position"]
        upper=candle["upper_shadow_ratio"]
    except ValueError:
        ma5=(float(prior.close.tail(4).sum())+float(today.close))/5
        dev=(float(today.close)/ma5-1)*100 if ma5>0 else 999
        close_pos=(float(today.close)-float(today.low))/(float(today.high)-float(today.low))
        upper=(float(today.high)-max(float(today.open),float(today.close)))/(float(today.high)-float(today.low))
    # Build the next-day auction pool from every main-board closing limit-up,
    # while separately tagging whether the stock also passed A or B.
    limit_price=round(float(prev.close)*1.10+1e-9,2)
    limit_up=abs(float(today.close)-limit_price)<=0.011
    if not limit_up: return None,"not_close_limit_up"
    base=(today.close>today.open and today.close>prev.close and
          params["today_vs_prevday_min"]<=vol_ratio<=params["today_vs_prevday_max"] and
          shrink is not None and shrink<=params["yesterday_volume_ratio_max"] and
          params["ma5_deviation_min"]<=dev<=params["ma5_deviation_max"] and
          upper<=params["upper_shadow_ratio_max"] and today.close>today.low)
    ab=evaluate_ab_daily_rows(
        prior.tail(5).to_dict(orient="records"),
        signal_close=float(today.close),
        close_position=close_pos,
        a_close_position_min=params["close_position_a_min"],
        b_close_position_min=params["close_position_b_min"],
        b_range_max_pct=params["b_range_max_pct"],
    )
    a_pass=bool(base and ab["pattern_a"])
    b_pass=bool(base and ab["pattern_b"])
    types=(["A"] if a_pass else [])+(["B"] if b_pass else [])+["涨停"]
    return ({"signal_date":trade_date,"board":board,"board_name":board_names[board],"code":code.split(".")[-1],
      "name":name,"types":types,"pattern_A":a_pass,"pattern_B":b_pass,"limit_up_close":True,
      "open":float(today.open),"high":float(today.high),"low":float(today.low),"close":float(today.close),
      "volume":float(today.volume),"previous_close":float(prev.close),"limit_price":limit_price,
      "volume_ratio":vol_ratio,"yesterday_volume_ratio":shrink,"ma5":ma5,"ma5_deviation_pct":dev,
      "close_position":close_pos,"upper_shadow_ratio":upper,
      "pattern":"；".join((["A：近期走弱缩量后探底回升"] if a_pass else [])+
                         (["B：区间缩量整理后转强"] if b_pass else [])+["收盘涨停"])},
      ("candidate" if (a_pass or b_pass) else "limit_up_only"))

