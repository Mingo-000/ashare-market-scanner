#!/usr/bin/env python3
"""A股形态初筛。候选发现工具，不构成投资建议。"""
import concurrent.futures as cf
import json, time
from datetime import datetime, timezone, timedelta
from pathlib import Path
import pandas as pd
import requests

ROOT=Path(__file__).resolve().parent
OUT=ROOT/"output"; OUT.mkdir(exist_ok=True)
CFG=json.loads((ROOT/"config.json").read_text(encoding="utf-8"))
P=CFG["params"]; BJ=timezone(timedelta(hours=8)); NOW=datetime.now(BJ)
TODAY=NOW.strftime("%Y-%m-%d")
HEAD={"User-Agent":"Mozilla/5.0","Referer":"https://quote.eastmoney.com/"}
LIST_URL="https://push2.eastmoney.com/api/qt/clist/get"
K_URL="https://push2his.eastmoney.com/api/qt/stock/kline/get"

def request_json(url,params):
    err=None
    for i in range(CFG["retries"]):
        try:
            r=requests.get(url,params=params,headers=HEAD,timeout=18)
            r.raise_for_status()
            obj=r.json()
            if not isinstance(obj,dict): raise ValueError("JSON格式异常")
            return obj
        except Exception as e:
            err=str(e); time.sleep((i+1)*0.8)
    raise RuntimeError(err or "请求失败")

def universe():
    # 明确分页；接口可能将 pz=500 截断为100，故固定每页100条。
    fs="m:1+t:2,m:1+t:23,m:0+t:6,m:0+t:80"
    fields="f12,f14,f2,f3,f5,f6,f15,f16,f17,f18"
    rows_all=[]; page=1; reported_total=None; page_size=100
    while page<=100:
        j=request_json(LIST_URL,{"pn":page,"pz":page_size,"po":1,"np":1,
          "ut":"bd1d9ddb04089700cf9c27f6f7426281","fltt":2,"invt":2,
          "fid":"f3","fs":fs,"fields":fields})
        d=j.get("data") or {}; rows=d.get("diff") or []
        if reported_total is None: reported_total=int(d.get("total") or 0)
        if not rows: break
        rows_all.extend(rows)
        if len(rows)<page_size or (reported_total and len(rows_all)>=reported_total): break
        page+=1
        time.sleep(0.12)
    stocks=[]; seen=set()
    for x in rows_all:
        code=str(x.get("f12") or ""); name=str(x.get("f14") or "")
        if not code or code in seen: continue
        upper=name.upper()
        if "ST" in upper or "退" in name: continue
        # A股代码仅保留沪市6开头、深市0/3开头，排除9开头沪市B股。
        if not code.startswith(("6","0","3")): continue
        market="1" if code.startswith("6") else "0"
        stocks.append({"code":code,"name":name,"secid":market+"."+code})
        seen.add(code)
    meta={"reported_total":reported_total or 0,"raw_rows":len(rows_all),
          "pages_fetched":page,"page_size":page_size}
    return stocks,meta

def history(s):
    j=request_json(K_URL,{"secid":s["secid"],"klt":101,"fqt":1,"lmt":CFG["history_days"],
       "end":"20500101","iscca":1,"fields1":"f1,f2,f3,f4,f5,f6",
       "fields2":"f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61"})
    kl=(j.get("data") or {}).get("klines") or []
    if len(kl)<12: raise ValueError("历史K线不足12根或接口无数据")
    arr=[]
    for line in kl:
        a=line.split(",")
        if len(a)<7: raise ValueError("K线字段数量不足")
        vals=[float(a[i]) for i in range(1,7)]
        if not all(pd.notna(v) for v in vals): raise ValueError("K线包含无效数值")
        arr.append({"date":a[0],"open":vals[0],"close":vals[1],
          "high":vals[2],"low":vals[3],"volume":vals[4],"amount":vals[5]})
    df=pd.DataFrame(arr).sort_values("date").reset_index(drop=True)
    if df["date"].duplicated().any(): raise ValueError("K线日期重复")
    if (df[["open","close","high","low"]]<=0).any().any(): raise ValueError("价格字段非正数")
    if (df["volume"]<0).any(): raise ValueError("成交量为负数")
    return df

def match(s,df):
    if df is None or len(df)<12: return []
    # 当天数据日期不匹配则不将旧数据误报为今天信号。
    t=df.iloc[-1]; prev=df.iloc[-2]; hist=df.iloc[:-1]
    if t.date!=TODAY or len(hist)<10 or prev.volume<=0 or t.high<=t.low: return []
    ma5=(hist.close.tail(4).sum()+t.close)/5
    if ma5<=0: return []
    dev=(t.close/ma5-1)*100
    vr=t.volume/prev.volume
    avg5=hist.volume.tail(5).mean()
    prev_rel=prev.volume/avg5 if avg5>0 else 99
    cp=(t.close-t.low)/(t.high-t.low)
    upper=(t.high-max(t.open,t.close))/(t.high-t.low)
    base=(t.close>t.open and t.close>ma5 and
      P["today_volume_ratio_min"]<=vr<=P["today_volume_ratio_max"] and
      prev_rel<=P["yesterday_volume_ratio_max"] and
      P["ma5_deviation_min"]<=dev<=P["ma5_deviation_max"] and
      upper<=P["upper_shadow_ratio_max"])
    if not base: return []
    found=[]
    ah=hist.tail(8)
    if len(ah)>=5:
        weak=(ah.close.iloc[-1]<ah.close.iloc[0] and
              ah.volume.tail(3).mean()<ah.volume.head(3).mean())
        if weak and cp>=P["close_position_a_min"]:
            found.append(("A","近期走弱缩量后探底回升，放量阳线站回MA5"))
    bh=hist.tail(10)
    if len(bh)>=6:
        rng=(bh.high.max()-bh.low.min())/max(bh.close.mean(),0.01)*100
        contract=bh.volume.tail(3).mean()<bh.volume.head(3).mean()
        if rng<=P["b_range_max_pct"] and contract and t.close>=bh.close.mean() and cp>=P["close_position_b_min"]:
            found.append(("B","缩量整理后温和放量阳线站回MA5"))
    return [{"代码":s["code"],"名称":s["name"],"类型":typ,"数据日期":t.date,
      "收盘":round(t.close,3),"MA5":round(ma5,3),"MA5乖离率%":round(dev,2),
      "当日量/昨日量":round(vr,2),"昨日量/前5日均量":round(prev_rel,2),
      "收盘位置":round(cp,2),"形态说明":why,
      "风险观察":"关注是否跌回MA5及当日低点；非买入指令"} for typ,why in found]

def main():
    summary={"北京时间":NOW.isoformat(),"目标数据日期":TODAY,"数据源":"东方财富公开行情接口"}
    errors=[]; candidates=[]
    try:
        stocks,universe_meta=universe()
        summary.update(过滤后股票数=len(stocks),接口报告数量=universe_meta["reported_total"],
          股票列表原始行数=universe_meta["raw_rows"],股票列表分页数=universe_meta["pages_fetched"],
          股票列表单页大小=universe_meta["page_size"])
    except Exception as e:
        summary.update(状态="失败",致命错误=str(e))
        (OUT/"run_summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf-8")
        raise
    valid_count=0; date_mismatch=0
    with cf.ThreadPoolExecutor(max_workers=CFG["workers"]) as ex:
        fs={ex.submit(history,s):s for s in stocks}
        for f in cf.as_completed(fs):
            s=fs[f]
            try:
                df=f.result()
                valid_count+=1
                if df.iloc[-1].date!=TODAY:
                    date_mismatch+=1
                else:
                    candidates.extend(match(s,df))
            except Exception as e: errors.append({"code":s["code"],"error":str(e)[:160]})
    candidates=sorted(candidates,key=lambda x:(x["类型"],-x["当日量/昨日量"]))[:CFG["max_candidates"]]
    pd.DataFrame(candidates).to_csv(OUT/"candidates.csv",index=False,encoding="utf-8-sig")
    rate=valid_count/max(len(stocks),1)
    status="完成" if rate>=0.98 else "数据不完整"
    summary.update(状态=status,请求股票数=len(stocks),有效K线数=valid_count,
      请求失败数=len(errors),最新K线日期不等于目标日期数=date_mismatch,
      请求成功率=round(rate,4),候选数=len(candidates),错误样本=errors[:25],
      完成时间UTC=datetime.now(timezone.utc).isoformat(),
      提醒="14:50当日K线为盘中未完成数据；阈值未经过历史回测；公开接口无SLA。")
    (OUT/"run_summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf-8")
    lines=["# A股形态扫描报告","",f"- 北京时间：{NOW.isoformat()}",f"- 数据日期：{TODAY}",
      f"- 股票数：{len(stocks)}",f"- 请求成功率：{rate:.1%}",f"- 候选数：{len(candidates)}",
      f"- 状态：{status}","","> 仅为规则初筛，不构成买卖建议。盘中K线尚未完成，需人工复核。","",
      "## 候选清单"]
    if candidates:
        lines += ["|代码|名称|类型|收盘|MA5|乖离率|量比|昨量/前5日均量|","|---|---|---|---:|---:|---:|---:|---:|"]
        for x in candidates:
            lines.append(f"|{x['代码']}|{x['名称']}|{x['类型']}|{x['收盘']}|{x['MA5']}|{x['MA5乖离率%']}%|{x['当日量/昨日量']}|{x['昨日量/前5日均量']}|")
    else: lines.append("0只符合当前初筛条件，或当日数据尚未可用。")
    lines += ["","## 数据质量与风险",f"- 请求失败数：{len(errors)}",
      "- 参数尚未回测，不可据此推断胜率或收益。","- 需抽样核验代码范围、复权、OHLC、成交量与数据日期。"]
    (OUT/"report.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    print(json.dumps(summary,ensure_ascii=False,indent=2))
    if rate<0.98: raise SystemExit("有效K线覆盖率低于98%，本次报告标记为数据不完整")

if __name__=="__main__": main()
