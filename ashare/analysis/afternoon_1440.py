import requests
from ashare.providers.tencent import DAILY_KLINE_TIMEOUT, DAILY_KLINE_URL, HEADERS
"""14:40 signal evaluation and daily-chart history retrieval."""
import pandas as pd
from ashare.features.daily_price import candle_metrics, deviation_pct, moving_average_with_signal
from ashare.features.volume import previous_volume_vs_prior3_average, volume_ratio
from ashare.strategies.adapters import evaluate_ab_daily_rows, score_afternoon_record

BOARDS={"main_sh":"沪市主板","main_sz":"深市主板","chinext":"创业板","star":"科创板"}

def evaluate(stock,bars,hist,trade_date,params,target_time="14:40"):
    day=[b for b in bars if b["dt"].strftime("%Y-%m-%d")==trade_date and b["dt"].strftime("%H:%M")<=target_time]
    target=[b for b in day if b["dt"].strftime("%H:%M")==target_time]
    if not target:return None,"missing_target_bar"
    if hist is None:return None,"insufficient_daily_history"
    # Historical replay must never use daily bars from the target date or later.
    hist=hist[pd.to_datetime(hist["date"],errors="coerce") < pd.Timestamp(trade_date)].copy()
    if len(hist)<5:return None,"insufficient_daily_history"
    hist=hist.sort_values("date").reset_index(drop=True)
    prev=hist.iloc[-1]; prev_date=prev["date"].strftime("%Y-%m-%d")
    t=target[-1]; op=day[0]["open"]; hi=max(x["high"] for x in day); lo=min(x["low"] for x in day); cl=t["close"]
    today_vol_raw=sum(x["volume"] for x in day)
    # BaoStock daily volume is shares. Tencent 5m volume is lots for non-STAR A shares,
    # while STAR 688/689 minute volume is already shares; normalize to shares before ratios.
    volume_factor=1 if stock["board"]=="star" else 100
    today_vol=today_vol_raw*volume_factor
    if hi<=lo:return None,"invalid_intraday_range"
    previous_day_volume=float(prev["volume"])
    yesterday_prev3=float(hist["volume"].iloc[:-1].tail(3).mean())
    is_st=("ST" in stock["name"].upper())
    limit_pct=0.20 if stock["board"] in ("star","chinext") else (0.05 if is_st else 0.10)
    limit_price=round(float(prev["close"])*(1+limit_pct)+1e-9,2)
    limit_up_at_target=cl >= limit_price-0.011
    if previous_day_volume<=0 or yesterday_prev3<=0 or today_vol<=0:
        vol_multiple=None; prev_shrink=None
    else:
        try:
            vol_multiple=volume_ratio(today_vol,previous_day_volume)
        except ValueError:
            # Preserve the legacy arithmetic for unusual finite/non-finite source values.
            vol_multiple=today_vol/previous_day_volume
        try:
            prev_shrink=previous_volume_vs_prior3_average(hist["volume"].tail(4).tolist())
        except ValueError:
            # Legacy behavior allows a zero within the prior three if their mean is positive.
            prev_shrink=previous_day_volume/yesterday_prev3
    try:
        ma5=moving_average_with_signal(hist["close"].tail(4).tolist(), cl, window=5)
        dev=deviation_pct(cl,ma5) if ma5>0 else 999
        candle=candle_metrics(op,hi,lo,cl)
        pos=candle["close_position"]
        lower=candle["lower_shadow_ratio"]
        upper=candle["upper_shadow_ratio"]
    except ValueError:
        # Keep the legacy arithmetic for malformed/non-finite vendor or daily inputs.
        ma5=(float(hist["close"].tail(4).sum())+cl)/5
        dev=(cl/ma5-1)*100 if ma5>0 else 999
        rng=hi-lo
        pos=(cl-lo)/rng
        lower=(min(op,cl)-lo)/rng
        upper=(hi-max(op,cl))/rng
    tests=[
      ("阳线（14:40价格>当日开盘）",cl>op),
      ("收盘高于昨收",cl>float(prev["close"])),
      ("当日截至采集时间累计成交量/前一交易日全天成交量1.1–3.5倍",vol_multiple is not None and params["today_vs_prevday_min"]<=vol_multiple<=params["today_vs_prevday_max"]),
      ("昨日成交量/此前3个交易日全天均量≤0.85",prev_shrink is not None and prev_shrink<=params["yesterday_volume_ratio_max"]),
      ("MA5乖离率0%–6%",params["ma5_deviation_min"]<=dev<=params["ma5_deviation_max"]),
      ("上影线比例≤45%",upper<=params["upper_shadow_ratio_max"]),
      ("收盘价高于当日最低价",cl>lo),
    ]
    first_failed=next((name for name,ok in tests if not ok),"")
    base=not first_failed
    ab_facts=evaluate_ab_daily_rows(
        hist.tail(5).to_dict("records"),
        signal_close=cl,
        close_position=pos,
        a_close_position_min=params["close_position_a_min"],
        b_close_position_min=params["close_position_b_min"],
        b_range_max_pct=params["b_range_max_pct"],
    )
    a_pass=bool(base and ab_facts["pattern_a"])
    b_pass=bool(base and ab_facts["pattern_b"])
    types=(["A"] if a_pass else [])+(["B"] if b_pass else [])
    if limit_up_at_target: types.append("涨停")
    if base and not (a_pass or b_pass):first_failed="A/B形态条件未通过"
    rec={"board":stock["board"],"board_name":BOARDS[stock["board"]],"code":stock["code"],"name":stock["name"],
      "bar_time":trade_date+" "+target_time,"bar_open":t["open"],"bar_high":t["high"],"bar_low":t["low"],
      "bar_close":t["close"],"bar_volume":t["volume"]*volume_factor,"bar_volume_raw":t["volume"],"intraday_volume_factor":volume_factor,"session_open":op,"session_high":hi,"session_low":lo,
      "session_close":cl,"today_cum_volume_to_1440":today_vol,"today_cum_volume_raw":today_vol_raw,"intraday_volume_factor":volume_factor,"today_vs_previous_day_volume_multiple":vol_multiple,"previous_day_full_volume":previous_day_volume,"yesterday_close":float(prev["close"]),
      "previous_3day_avg_volume":yesterday_prev3,"yesterday_vs_previous_3day_avg_multiple":prev_shrink,
      "ma5":ma5,"ma5_deviation_pct":dev,"lower_shadow_ratio":lower,"upper_shadow_ratio":upper,
      "close_position":pos,"base_pass":base,"pattern_A_pass":a_pass,"pattern_B_pass":b_pass,
      "limit_up_at_target":limit_up_at_target,"limit_up_price":limit_price,"limit_pct":limit_pct,
      "final_candidate":bool(a_pass or b_pass),"first_failed_filter":first_failed,
      "data_status":"OK","strategy_status":"PASS" if (a_pass or b_pass) else "FAIL",
      "types":types,"pattern":"；".join((["A类：近期走弱缩量后探底回升"] if a_pass else [])+(["B类：区间缩量整理后转强"] if b_pass else [])+(["14:40时点处于涨停价"] if limit_up_at_target else []))}
    try:
        rec.update(score_afternoon_record(rec))
    except ValueError:
        rec.update(score_record(rec))
    return rec,("candidate" if (a_pass or b_pass) else (first_failed or "base_filter_not_met"))


def score_record(rec):
    """Transparent provisional 100-point ranking; never changes A/B hard filters."""
    vol=rec.get("today_vs_previous_day_volume_multiple")
    dev=rec.get("ma5_deviation_pct")
    upper=rec.get("upper_shadow_ratio")
    close_pos=rec.get("close_position")
    if any(v is None for v in (vol,dev,upper,close_pos)):
        return {"score_shape":None,"score_volume":None,"score_ma5":None,
                "score_candle":None,"score_price":None,"score_total":None}
    a=bool(rec.get("pattern_A_pass")); b=bool(rec.get("pattern_B_pass"))
    shape=30.0 if a and b else (26.0 if a else (24.0 if b else 0.0))
    volume=25.0*max(0.0,1.0-abs(float(vol)-2.0)/1.5)
    ma5=20.0*max(0.0,1.0-abs(float(dev)-2.0)/4.0)
    bullish=5.0 if rec.get("session_close",0)>rec.get("session_open",0) else 0.0
    upper_score=5.0*max(0.0,1.0-float(upper)/0.45)
    rebound=2.5 if rec.get("session_close",0)>rec.get("session_low",0) else 0.0
    lower_score=2.5*max(0.0,1.0-float(rec.get("lower_shadow_ratio",0))/0.5)
    candle=bullish+upper_score+rebound+lower_score
    price=10.0*min(1.0,max(0.0,float(close_pos)))
    parts=[round(x,2) for x in (shape,volume,ma5,candle,price)]
    return {"score_shape":parts[0],"score_volume":parts[1],"score_ma5":parts[2],
            "score_candle":parts[3],"score_price":parts[4],
            "score_total":round(sum(parts),2)}



__all__ = ["evaluate", "score_record"]


def fetch_daily_chart_history(stock, trade_date):
    """Fetch ~3 calendar months of daily OHLCV, ending no later than scan date."""
    symbol = ("sh" if stock["sec_code"].startswith("sh.") else "sz") + stock["code"]
    response = requests.get(
        DAILY_KLINE_URL,
        params={"param": f"{symbol},day,,,120,qfq"},
        headers=HEADERS,
        timeout=DAILY_KLINE_TIMEOUT,
    )
    response.raise_for_status()
    node = (response.json().get("data", {}).get(symbol, {}) or {})
    raw_rows = node.get("qfqday") or node.get("day") or []
    rows = []
    cutoff = pd.Timestamp(trade_date)
    for row in raw_rows:
        try:
            date = pd.to_datetime(row[0], errors="raise")
            if date > cutoff:
                continue
            rows.append(
                {
                    "date": date,
                    "open": float(row[1]),
                    "close": float(row[2]),
                    "high": float(row[3]),
                    "low": float(row[4]),
                    "volume": float(row[5]),
                }
            )
        except Exception:
            continue
    frame = pd.DataFrame(rows).drop_duplicates("date").sort_values("date")
    if frame.empty:
        raise RuntimeError(f"No daily chart bars for {symbol} through {trade_date}")
    frame = frame[
        frame["date"] >= cutoff - pd.DateOffset(months=3)
    ].copy()
    if len(frame) < 30:
        raise RuntimeError(
            f"Only {len(frame)} daily bars in three-month chart window for {symbol}"
        )
    for window in (5, 10, 20, 60):
        frame[f"ma{window}"] = frame["close"].rolling(
            window, min_periods=window
        ).mean()
    return frame
