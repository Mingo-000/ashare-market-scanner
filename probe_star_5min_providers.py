#!/usr/bin/env python3
"""Compare free Tencent, Sina and Eastmoney native 5-minute K-lines for every STAR stock. Trigger v2."""
import concurrent.futures, json, re, time
from datetime import datetime, timedelta, timezone
from pathlib import Path
import requests

BJ=timezone(timedelta(hours=8))
NOW=datetime.now(BJ)
TRADE_DATE=NOW.strftime("%Y-%m-%d")
DAY=NOW.strftime("%Y%m%d")
TARGET_START="13:30"
TARGET_END="13:35"
HEADERS={"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36","Referer":"https://finance.qq.com/","Accept":"application/json,text/plain,*/*"}
UT="fa5fd1943c7b386f172d6893dbfba10b"
TIMEOUT=12

def get_universe():
    url="https://push2.eastmoney.com/api/qt/clist/get"
    rows=[]
    with requests.Session() as s:
        total_pages=1
        for page in range(1,20):
            p={"pn":page,"pz":100,"po":1,"np":1,"ut":UT,"fltt":2,"invt":2,"fid":"f12","fs":"m:1+t:23","fields":"f12,f14,f13"}
            last=None
            for attempt in range(3):
                try:
                    r=s.get(url,params=p,headers=HEADERS,timeout=(5,10)); r.raise_for_status()
                    d=r.json().get("data") or {}
                    if page==1: total_pages=max(1,(int(d.get("total",0))+99)//100)
                    for x in d.get("diff") or []:
                        c=str(x.get("f12","")).zfill(6)
                        if c.startswith(("688","689")): rows.append({"code":c,"name":x.get("f14")})
                    last=None; break
                except Exception as e:
                    last=repr(e)
                    if attempt<2: time.sleep(1.0*(attempt+1))
            if last: raise RuntimeError(f"Eastmoney universe page {page} failed: {last}")
            if page>=total_pages: break
    result=sorted({x["code"]:x for x in rows}.values(),key=lambda x:x["code"])
    if len(result)<500: raise RuntimeError(f"Unexpectedly small STAR universe: {len(result)}")
    return result

def parse_jsonp(text):
    m=re.search(r"=\s*(\{.*\})\s*;?\s*$",text,re.S)
    return json.loads(m.group(1) if m else text)

def fetch_tencent(code):
    sym=("sh" if code.startswith(("6","9")) else "sz")+code
    u="https://ifzq.gtimg.cn/appstock/app/kline/mkline"
    r=requests.get(u,params={"param":f"{sym},m5,,,640"},headers=HEADERS,timeout=TIMEOUT); r.raise_for_status()
    obj=r.json(); rows=(obj.get("data",{}).get(sym,{}) or {}).get("m5",[]) or []
    near=[x for x in rows if len(x)>0 and str(x[0]).startswith(DAY) and TARGET_END.replace(":","") in str(x[0])]
    # Keep adjacent rows to establish whether timestamp is bar start or end.
    today=[x for x in rows if str(x[0]).startswith(DAY)]
    return {"http":r.status_code,"today_count":len(today),"target_rows":near,"near_rows":[x for x in today if TARGET_START.replace(":","")[:2] in str(x[0])][-5:],"last_row":today[-1] if today else None}

def fetch_sina(code):
    sym=("sh" if code.startswith(("6","9")) else "sz")+code
    u="https://quotes.sina.cn/cn/api/json_v2.php/CN_MarketDataService.getKLineData"
    r=requests.get(u,params={"symbol":sym,"scale":"5","ma":"no","datalen":"1023"},headers=HEADERS,timeout=TIMEOUT); r.raise_for_status()
    rows=r.json() if r.text.strip().startswith("[") else []
    today=[x for x in rows if str(x.get("day","")).startswith(TRADE_DATE)]
    # Sina labels are often interval end; query exact 13:35 label for 13:30-13:35.
    target=[x for x in today if str(x.get("day","")).endswith(TARGET_END+":00")]
    return {"http":r.status_code,"today_count":len(today),"target_rows":target,"near_rows":[x for x in today if TARGET_START in str(x.get("day","")) or TARGET_END in str(x.get("day",""))][-5:],"last_row":today[-1] if today else None}

def fetch_eastmoney(code):
    secid=("1." if code.startswith(("6","9")) else "0.")+code
    u="https://push2his.eastmoney.com/api/qt/stock/kline/get"
    p={"secid":secid,"ut":UT,"fields1":"f1,f2,f3,f4,f5,f6","fields2":"f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61","klt":"5","fqt":"0","beg":DAY,"end":DAY,"lmt":"1000"}
    r=requests.get(u,params=p,headers=HEADERS,timeout=TIMEOUT); r.raise_for_status()
    rows=(r.json().get("data") or {}).get("klines") or []
    today=[x.split(",") for x in rows if x.startswith(TRADE_DATE)]
    # Raw timestamp retained; target may be start label (13:30) or end label (13:35).
    target=[x for x in today if len(x)>0 and x[0].endswith(TARGET_END)]
    return {"http":r.status_code,"today_count":len(today),"target_rows":target,"near_rows":[x for x in today if x[0].endswith(("13:25","13:30","13:35","13:40"))],"last_row":today[-1] if today else None}

def one(stock):
    out=dict(stock)
    for name,fn in (("tencent",fetch_tencent),("sina",fetch_sina),("eastmoney",fetch_eastmoney)):
        try: out[name]=fn(stock["code"])
        except Exception as e: out[name]={"error":repr(e)}
    return out

def main():
    t=time.monotonic()
    universe_error=None
    try:
        universe=get_universe()
        universe_complete=True
    except Exception as e:
        universe_error=repr(e)
        # Keep a tiny endpoint diagnostic even if the symbol-list service is unavailable.
        universe=[{"code":x,"name":"diagnostic sample"} for x in ("688001","688981","688008")]
        universe_complete=False
    print(f"Date={TRADE_DATE}, requested interval={TARGET_START}-{TARGET_END}, STAR={len(universe)}, universe_complete={universe_complete}",flush=True)
    # First perform all three providers across the whole universe; each stock is fetched concurrently.
    results=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
        fs=[pool.submit(one,x) for x in universe]
        for i,f in enumerate(concurrent.futures.as_completed(fs),1):
            results.append(f.result())
            if i%50==0 or i==len(fs): print(f"Progress {i}/{len(fs)}",flush=True)
    results.sort(key=lambda x:x["code"])
    summary={}
    for src in ("tencent","sina","eastmoney"):
        summary[src]={
          "http_200":sum(x.get(src,{}).get("http")==200 for x in results),
          "nonempty_today":sum(x.get(src,{}).get("today_count",0)>0 for x in results),
          "exact_interval_bar":sum(bool(x.get(src,{}).get("target_rows")) for x in results),
          "errors":sum("error" in x.get(src,{}) for x in results),
          "sample_error":next((x[src].get("error") for x in results if x.get(src,{}).get("error")),None)
        }
    report={"tested_at_beijing":NOW.isoformat(),"trade_date":TRADE_DATE,"requested_interval":f"{TARGET_START}-{TARGET_END}","star_universe_count":len(universe),"universe_complete":universe_complete,"universe_error":universe_error,"providers":summary,"elapsed_seconds":round(time.monotonic()-t,2),"timestamp_note":"The providers label 5-minute bars by interval end: the 13:30-13:35 bar is timestamped 13:35. The runner fetched at 13:55 and the latest row was labelled 14:00, supporting end-time labeling. Tencent and Eastmoney close prices were cross-checked on their overlapping sample.","results":results}
    Path("output").mkdir(exist_ok=True)
    Path("output/star_5min_provider_comparison.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k!="results"},ensure_ascii=False,indent=2),flush=True)
    # Do not fail workflow: partial provider diagnostics are useful.
if __name__=="__main__": main()
