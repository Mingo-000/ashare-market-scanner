#!/usr/bin/env python3
"""Small cross-board probe for 13-session historical 5m coverage."""
import concurrent.futures as cf, json, re, time
from pathlib import Path
import pandas as pd
import requests
from ashare.analysis.afternoon_1440 import BOARDS
from ashare.collectors.afternoon_1440 import fetch, load_universe
from ashare.storage.paths import data_root

HEAD={"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
      "Referer":"https://finance.qq.com/","Accept":"application/json,text/plain,*/*"}
TIMEOUT=(5,15); TARGET="14:45"; UT="fa5fd1943c7b386f172d6893dbfba10b"

def load_history(board):
    files=sorted((data_root()/"boards"/board/"daily").glob("*.csv"))
    if not files: raise RuntimeError(f"{board}: no daily history CSV files")
    d=pd.concat([pd.read_csv(f,dtype={"code":str},encoding="utf-8-sig") for f in files],ignore_index=True)
    d["date"]=pd.to_datetime(d["date"],errors="coerce")
    for c in ("open","high","low","close","volume"): d[c]=pd.to_numeric(d[c],errors="coerce")
    d=d.dropna(subset=["date","open","high","low","close","volume"])
    d=d.sort_values(["code","date"]).drop_duplicates(["code","date"],keep="last")
    return {str(k):g.reset_index(drop=True) for k,g in d.groupby("code")}

def dates_from_repo():
    hs={b:load_history(b) for b in BOARDS}
    ds=sorted({pd.Timestamp(x).strftime("%Y-%m-%d") for b in hs for g in hs[b].values() for x in g["date"].dropna().unique()})
    return hs,ds[-13:]

def samples():
    out=[]
    for board in BOARDS:
        ss=load_universe(board)
        n=len(ss)
        idx=sorted(set([0,n//3,(2*n)//3,n-1]))
        out.extend(ss[i] for i in idx)
    return out

def tencent(stock):
    _,bars,diag=fetch(stock,"2026-12-01")
    return [{"dt":x["dt"].strftime("%Y-%m-%d %H:%M"),"volume":x["volume"]} for x in bars],diag

def sina(stock):
    sym=("sh" if stock["sec_code"].startswith("sh.") else "sz")+stock["code"]
    u="https://quotes.sina.cn/cn/api/json_v2.php/CN_MarketDataService.getKLineData"
    r=requests.get(u,params={"symbol":sym,"scale":"5","ma":"no","datalen":"1023"},headers=HEAD,timeout=TIMEOUT)
    r.raise_for_status()
    raw=r.json() if r.text.strip().startswith("[") else []
    rows=[]
    for x in raw:
        dt=pd.to_datetime(x.get("day"),errors="coerce")
        if pd.isna(dt):continue
        rows.append({"dt":dt.strftime("%Y-%m-%d %H:%M"),"volume":float(x.get("volume") or 0)})
    return rows,{"raw":len(raw),"parsed":len(rows)}

def eastmoney(stock,start,end):
    secid=("1." if stock["sec_code"].startswith("sh.") else "0.")+stock["code"]
    u="https://push2his.eastmoney.com/api/qt/stock/kline/get"
    p={"secid":secid,"ut":UT,"fields1":"f1,f2,f3,f4,f5,f6",
       "fields2":"f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61",
       "klt":"5","fqt":"0","beg":start.replace("-",""),"end":end.replace("-",""),"lmt":"1000"}
    r=requests.get(u,params=p,headers=HEAD,timeout=TIMEOUT);r.raise_for_status()
    raw=(r.json().get("data") or {}).get("klines") or []
    rows=[]
    for line in raw:
        a=line.split(",")
        if len(a)<6:continue
        dt=pd.to_datetime(a[0],errors="coerce")
        if pd.isna(dt):continue
        rows.append({"dt":dt.strftime("%Y-%m-%d %H:%M"),"volume":float(a[5] or 0)})
    return rows,{"raw":len(raw),"parsed":len(rows)}

def one(stock,hs,days):
    board=stock["board"]; hist=hs[board].get(stock["sec_code"])
    daily={}
    if hist is not None:
        z=hist[pd.to_datetime(hist["date"],errors="coerce")==pd.Timestamp(days[0])]
        if len(z):daily={"volume":float(z.iloc[-1]["volume"])}
    out={"board":board,"code":stock["code"],"name":stock["name"],"test_start":days[0],"test_end":days[-1],"daily_volume_on_start":daily.get("volume")}
    for src,fn in [("tencent",lambda:tencent(stock)),("sina",lambda:sina(stock)),("eastmoney",lambda:eastmoney(stock,days[0],days[-1]))]:
        try:
            rows,diag=fn()
            valid=[x for x in rows if x["dt"][:10] in days]
            dates=sorted(set(x["dt"][:10] for x in valid))
            target=[x for x in valid if x["dt"].endswith(" "+TARGET)]
            dayvol=sum(x["volume"] for x in valid if x["dt"].startswith(days[0]))
            ratio=(daily["volume"]/dayvol) if daily.get("volume") and dayvol else None
            out[src]={"raw_rows":diag.get("raw",diag.get("parsed")),"parsed_rows":len(rows),
              "window_rows":len(valid),"days_covered":len(dates),"first_date":dates[0] if dates else None,
              "last_date":dates[-1] if dates else None,"target_1445_days":len(set(x["dt"][:10] for x in target)),
              "daily_volume_divided_by_5m_sum":round(ratio,3) if ratio else None,"error":None}
        except Exception as e:out[src]={"error":repr(e)[:250]}
    return out

def main():
    t=time.monotonic();hs,days=dates_from_repo();ss=samples();results=[]
    with cf.ThreadPoolExecutor(max_workers=8) as pool:
        fs=[pool.submit(one,s,hs,days) for s in ss]
        for f in cf.as_completed(fs):results.append(f.result())
    results.sort(key=lambda x:(x["board"],x["code"]))
    summary={}
    for src in ("tencent","sina","eastmoney"):
        good=[x[src] for x in results if x.get(src,{}).get("error") is None]
        summary[src]={"sample_success":len(good),"samples":len(results),
          "mean_days_covered":round(sum(x["days_covered"] for x in good)/len(good),2) if good else 0,
          "mean_target_days":round(sum(x["target_1445_days"] for x in good)/len(good),2) if good else 0,
          "volume_factor_ratios":[x["daily_volume_divided_by_5m_sum"] for x in good if x.get("daily_volume_divided_by_5m_sum") is not None]}
    report={"test_window":days,"sample_count":len(ss),"target_label":TARGET,
      "summary":summary,"results":results,"elapsed_seconds":round(time.monotonic()-t,1)}
    Path("output").mkdir(exist_ok=True)
    Path("output/historical_5m_provider_probe.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps({"test_window":days,"summary":summary,"results":results,"elapsed_seconds":report["elapsed_seconds"]},ensure_ascii=False),flush=True)
if __name__=="__main__":main()
