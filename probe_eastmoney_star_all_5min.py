#!/usr/bin/env python3
"""Collect the exact 13:05-labelled 5-minute K-line for every STAR stock."""
import concurrent.futures, json, time
from datetime import datetime, timedelta, timezone
from pathlib import Path
import requests

BJ=timezone(timedelta(hours=8))
NOW=datetime.now(BJ)
TRADE_DATE=NOW.strftime("%Y-%m-%d")
DAY=NOW.strftime("%Y%m%d")
TARGET="13:05"
LIST_URL="https://push2.eastmoney.com/api/qt/clist/get"
KLINE_URL="https://push2his.eastmoney.com/api/qt/stock/kline/get"
UT="fa5fd1943c7b386f172d6893dbfba10b"
HEADERS={"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36","Referer":"https://quote.eastmoney.com/","Accept":"application/json,text/plain,*/*"}

def get_universe():
    s=requests.Session(); out=[]; pages=1
    for page in range(1,20):
        params={"pn":page,"pz":100,"po":1,"np":1,"ut":UT,"fltt":2,"invt":2,"fid":"f12","fs":"m:1+t:23","fields":"f12,f14,f13"}
        last=None
        for attempt in range(8):
            try:
                r=s.get(LIST_URL,params=params,headers=HEADERS,timeout=20)
                r.raise_for_status(); data=(r.json().get("data") or {})
                if page==1: pages=max(1,(int(data.get("total",0))+99)//100)
                for row in data.get("diff") or []:
                    code=str(row.get("f12","")).zfill(6)
                    if code.startswith(("688","689")):
                        out.append({"code":code,"name":row.get("f14"),"market":str(row.get("f13","1"))})
                last=None; break
            except Exception as e:
                last=repr(e); wait=min(2*(2**attempt),15); print(f"Stock list page {page} attempt {attempt+1}/8 failed: {last}; retry in {wait}s",flush=True); time.sleep(wait)
        if last: raise RuntimeError(f"Stock list page {page} failed after retries: {last}")
        if page>=pages: break
        time.sleep(0.15)
    unique={x["code"]:x for x in out}
    return sorted(unique.values(),key=lambda x:x["code"])

def collect(stock):
    item=dict(stock); item["secid"]=f'{stock["market"]}.{stock["code"]}'
    params={"secid":item["secid"],"ut":UT,"fields1":"f1,f2,f3,f4,f5,f6","fields2":"f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61","klt":"5","fqt":"0","beg":DAY,"end":DAY,"lmt":"1000"}
    for attempt in range(4):
        started=time.monotonic()
        try:
            r=requests.get(KLINE_URL,params=params,headers=HEADERS,timeout=15)
            item["http_status"]=r.status_code
            if r.status_code==200:
                rows=((r.json().get("data") or {}).get("klines") or [])
                item["today_rows"]=len(rows)
                # Preserve raw row; the provider's timestamp boundary convention is not assumed.
                matches=[x for x in rows if x.split(",")[0].endswith(TARGET)]
                item["target_bar_count"]=len(matches)
                item["target_13_05_raw"]=matches
                item["last_row"]=rows[-1] if rows else None
                item["elapsed_seconds"]=round(time.monotonic()-started,3)
                return item
            item["error"]=f"HTTP_{r.status_code}: {r.text[:100]}"
        except Exception as e: item["error"]=repr(e)
        if attempt<3: time.sleep(0.6*(attempt+1))
    item["elapsed_seconds"]=round(time.monotonic()-started,3)
    return item

def main():
    t=time.monotonic(); universe=get_universe()
    print(f"STAR symbols={len(universe)}; target label={TARGET}; Beijing={NOW.isoformat()}",flush=True)
    results=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        fs=[pool.submit(collect,x) for x in universe]
        for i,f in enumerate(concurrent.futures.as_completed(fs),1):
            results.append(f.result())
            if i%50==0 or i==len(fs): print(f"Progress {i}/{len(fs)}",flush=True)
    results.sort(key=lambda x:x["code"])
    matched=[x for x in results if x.get("target_bar_count",0)>0]
    report={"provider":"Eastmoney push2his native 5-minute K-line","tested_at_beijing":NOW.isoformat(),"trade_date":TRADE_DATE,"target_timestamp_label":TARGET,"universe_count":len(universe),"http_200_count":sum(x.get("http_status")==200 for x in results),"nonempty_today_count":sum(x.get("today_rows",0)>0 for x in results),"target_bar_found_count":len(matched),"target_bar_missing_count":len(universe)-len(matched),"error_count":sum("error" in x for x in results),"total_elapsed_seconds":round(time.monotonic()-t,2),"target_timestamp_note":"Only rows whose raw timestamp ends with 13:05 are counted. This does not assume whether the provider labels a bar by its start or end; confirm convention separately.","results":results}
    Path("output").mkdir(exist_ok=True)
    Path("output/eastmoney_star_1305_1310.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k!="results"},ensure_ascii=False,indent=2),flush=True)
if __name__=="__main__": main()
