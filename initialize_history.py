#!/usr/bin/env python3
"""One-time bootstrap: fetch the latest 10 trading sessions of daily bars for the A-share universe."""
import concurrent.futures as cf
import csv, json, random, threading, time
from datetime import datetime, timezone, timedelta
from pathlib import Path
import requests

ROOT=Path(__file__).resolve().parent
DATA=ROOT/"data"; DAILY=DATA/"daily"; DAILY.mkdir(parents=True,exist_ok=True)
OUT=ROOT/"output"; OUT.mkdir(exist_ok=True)
BJ=timezone(timedelta(hours=8))
HEAD={"User-Agent":"Mozilla/5.0","Referer":"https://quote.eastmoney.com/"}
LIST_URL="https://push2.eastmoney.com/api/qt/clist/get"
K_URL="https://push2his.eastmoney.com/api/qt/stock/kline/get"
FS="m:1+t:2,m:1+t:23,m:0+t:6,m:0+t:80"
FIELDS="f12,f14"
WORKERS=12
RETRIES=10
local=threading.local()

def session():
    if not hasattr(local,"s"):
        local.s=requests.Session()
    return local.s

def get_json(url,params):
    last=None
    # Eastmoney sometimes returns transient 502s from one edge host.
    # Rotate between the standard and delay edge, retaining the same API path.
    hosts=["push2.eastmoney.com","push2delay.eastmoney.com"]
    for attempt in range(RETRIES):
        try:
            host=hosts[attempt % len(hosts)]
            request_url=url.replace("push2.eastmoney.com",host)
            r=session().get(request_url,params=params,headers=HEAD,timeout=35)
            r.raise_for_status()
            obj=r.json()
            if not isinstance(obj,dict): raise ValueError("non-object JSON")
            if obj.get("data") is None and "data" not in obj:
                raise ValueError("JSON response missing data field")
            return obj
        except Exception as e:
            last=f"attempt {attempt+1}/{RETRIES}: {e}"
            # Back off between retries, but keep the total wait bounded.
            time.sleep(min(20,2+attempt*2)+random.random()*2)
    raise RuntimeError(last or "request failed")

def get_universe():
    rows=[]; total=None; page=1; page_size=100
    while page<=100:
        obj=get_json(LIST_URL,{"pn":page,"pz":page_size,"po":1,"np":1,
          "ut":"bd1d9ddb04089700cf9c27f6f7426281","fltt":2,"invt":2,
          "fid":"f3","fs":FS,"fields":FIELDS})
        d=obj.get("data") or {}; batch=d.get("diff") or []
        if total is None: total=int(d.get("total") or 0)
        if not batch: break
        rows.extend(batch)
        if total and len(rows)>=total: break
        if len(batch)==0: break
        page+=1
        time.sleep(0.8)
    if total and len(rows)<int(total*0.98):
        raise RuntimeError(f"incomplete stock universe pagination: received {len(rows)} of reported {total} rows after {page} pages")
    stocks=[]; seen=set()
    for x in rows:
        code=str(x.get("f12") or ""); name=str(x.get("f14") or "")
        if not code or code in seen or not code.startswith(("6","0","3")): continue
        if "ST" in name.upper() or "退" in name: continue
        stocks.append({"code":code,"name":name,"secid":("1." if code.startswith("6") else "0.")+code})
        seen.add(code)
    if not stocks: raise RuntimeError("universe empty")
    if len(stocks)<4000:
        raise RuntimeError(f"universe unexpectedly small: {len(stocks)} A-share stocks; refusing partial initialization")
    return stocks,{"reported_total":total or 0,"raw_rows":len(rows),"pages":page}

def fetch_one(stock):
    obj=get_json(K_URL,{"secid":stock["secid"],"klt":101,"fqt":1,"lmt":15,
      "end":"20500101","iscca":1,"fields1":"f1,f2,f3,f4,f5,f6",
      "fields2":"f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61"})
    kl=(obj.get("data") or {}).get("klines") or []
    records=[]
    for line in kl:
        a=line.split(",")
        if len(a)<7: continue
        try:
            vals=[float(a[i]) for i in range(1,7)]
            if vals[0]<=0 or vals[1]<=0 or vals[2]<=0 or vals[3]<=0 or vals[4]<0: continue
            records.append({"date":a[0],"code":stock["code"],"name":stock["name"],
              "open":vals[0],"close":vals[1],"high":vals[2],"low":vals[3],
              "volume":vals[4],"amount":vals[5]})
        except (ValueError,IndexError): continue
    records.sort(key=lambda x:x["date"])
    return records[-10:]

def main():
    started=time.monotonic()
    stocks,meta=get_universe()
    all_rows=[]; errors=[]
    with cf.ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futures={pool.submit(fetch_one,s):s for s in stocks}
        done=0
        for fut in cf.as_completed(futures):
            s=futures[fut]; done+=1
            try: all_rows.extend(fut.result())
            except Exception as e: errors.append({"code":s["code"],"error":str(e)[:180]})
            if done%250==0: print(f"progress {done}/{len(stocks)} rows={len(all_rows)} errors={len(errors)}",flush=True)
    dates=sorted({r["date"] for r in all_rows})
    if len(dates)<8: raise RuntimeError(f"only {len(dates)} distinct trading dates returned")
    # Store at most the latest 10 market-wide trading dates.
    dates=dates[-10:]
    all_rows=[r for r in all_rows if r["date"] in dates]
    by_date={d:[] for d in dates}
    for row in all_rows: by_date[row["date"]].append(row)
    header=["date","code","name","open","close","high","low","volume","amount"]
    for d,rows in by_date.items():
        path=DAILY/(d+".csv")
        with path.open("w",newline="",encoding="utf-8-sig") as f:
            w=csv.DictWriter(f,fieldnames=header); w.writeheader(); w.writerows(sorted(rows,key=lambda x:x["code"]))
    with (DATA/"universe.csv").open("w",newline="",encoding="utf-8-sig") as f:
        w=csv.DictWriter(f,fieldnames=["code","name","secid"]); w.writeheader(); w.writerows(stocks)
    summary={"status":"complete" if len(errors)==0 else "partial",
      "started_beijing":datetime.now(BJ).isoformat(),"universe_count":len(stocks),
      "reported_total":meta["reported_total"],"raw_list_rows":meta["raw_rows"],
      "pages":meta["pages"],"successful_stocks":len(stocks)-len(errors),
      "failed_stocks":len(errors),"success_rate":round((len(stocks)-len(errors))/len(stocks),4),
      "trading_dates":dates,"rows_saved":len(all_rows),
      "rows_per_date":{d:len(by_date[d]) for d in dates},
      "elapsed_seconds":round(time.monotonic()-started,1),
      "errors_sample":errors[:50],
      "note":"Initial historical snapshot; verify coverage and data quality before enabling scheduled live scans."}
    (OUT/"history_init_summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(summary,ensure_ascii=False,indent=2),flush=True)
    if summary["success_rate"]<0.98: raise SystemExit("coverage below 98%; do not treat initialization as complete")
if __name__=="__main__": main()
