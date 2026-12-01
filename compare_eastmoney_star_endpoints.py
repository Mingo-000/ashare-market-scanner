#!/usr/bin/env python3
"""Compare free Eastmoney intraday endpoints on the same 20 STAR stocks."""
import concurrent.futures, json, time
from datetime import datetime, timedelta, timezone
from pathlib import Path
import requests
BJ=timezone(timedelta(hours=8)); NOW=datetime.now(BJ); TODAY=NOW.strftime("%Y-%m-%d"); DAY=NOW.strftime("%Y%m%d")
UT="fa5fd1943c7b386f172d6893dbfba10b"
HEADERS={"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36","Referer":"https://quote.eastmoney.com/","Accept":"application/json,text/plain,*/*"}
STOCKS=[("688001","华兴源创"),("688003","天准科技"),("688005","容百科技"),("688006","杭可科技"),("688008","澜起科技"),("688009","中国通号"),("688012","中微公司"),("688016","心脉医疗"),("688018","乐鑫科技"),("688019","安集科技"),("688023","安恒信息"),("688029","南微医学"),("688036","传音控股"),("688041","海光信息"),("688048","长光华芯"),("688052","纳芯微"),("688065","凯赛生物"),("688072","拓荆科技"),("688082","盛美上海"),("688981","中芯国际")]
ROUTES=[("kline_push2his","https://push2his.eastmoney.com/api/qt/stock/kline/get","kline"),("kline_push2","https://push2.eastmoney.com/api/qt/stock/kline/get","kline"),("trends_push2","https://push2.eastmoney.com/api/qt/stock/trends2/get","trends"),("trends_push2his","https://push2his.eastmoney.com/api/qt/stock/trends2/get","trends"),("trends_push2delay","https://push2delay.eastmoney.com/api/qt/stock/trends2/get","trends")]
def request_one(stock, route):
 code,name=stock; route_name,url,kind=route; start=time.monotonic()
 params={"secid":"1."+code,"ut":UT,"fields1":"f1,f2,f3,f4,f5,f6,f7,f8,f9,f10,f11,f12,f13","fields2":"f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61,f62","_":str(int(time.time()*1000))}
 if kind=="kline": params.update({"klt":"5","fqt":"0","beg":DAY,"end":DAY,"lmt":"1000"})
 else: params.update({"ndays":"1","iscr":"0","iscca":"0"})
 result={"route":route_name,"code":code,"name":name}
 try:
  resp=requests.get(url,params=params,headers=HEADERS,timeout=12); result["http"]=resp.status_code
  if resp.status_code!=200: result["error"]="HTTP_"+str(resp.status_code); result["body"]=resp.text[:120]
  else:
   payload=resp.json(); data=payload.get("data") or {}
   if kind=="kline": rows=data.get("klines") or []
   else: rows=[x for x in (data.get("trends") or []) if str(x).startswith(TODAY)]
   result.update({"count":len(rows),"first":rows[0] if rows else None,"last":rows[-1] if rows else None,"rows":rows,"valid_payload":bool(data)})
 except Exception as e: result["error"]=repr(e)
 result["seconds"]=round(time.monotonic()-start,3); return result
def main():
 t=time.monotonic(); tasks=[(s,r) for r in ROUTES for s in STOCKS]; results=[]
 with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
  futs=[ex.submit(request_one,s,r) for s,r in tasks]
  for i,f in enumerate(concurrent.futures.as_completed(futs),1):
   results.append(f.result())
   if i%20==0 or i==len(futs): print(f"Progress {i}/{len(futs)}",flush=True)
 summary={}
 for route,_,_ in ROUTES:
  rr=[x for x in results if x["route"]==route]; counts=[x.get("count",0) for x in rr]
  summary[route]={"requests":len(rr),"http_200":sum(x.get("http")==200 for x in rr),"nonempty":sum(n>0 for n in counts),"empty":sum(n==0 for n in counts),"errors":sum("error" in x for x in rr),"median_seconds":round(sorted(x["seconds"] for x in rr)[len(rr)//2],3),"total_request_seconds":round(sum(x["seconds"] for x in rr),2)}
 report={"tested_at_beijing":NOW.isoformat(),"trade_date":TODAY,"board":"STAR Market only","symbols":[{"code":c,"name":n} for c,n in STOCKS],"workers":8,"elapsed_wall_seconds":round(time.monotonic()-t,2),"summary":summary,"results":results,"notes":["20 fixed STAR stocks, identical sample across routes.","HTTP 200 is not counted as usable unless rows are nonempty.","Minute trend rows are raw minute observations; timestamp boundary and 5-minute aggregation are not assumed.","Exact field and unit contract must be verified before production aggregation.","Unofficial endpoints may be throttled or changed; one run is not proof of stability."]}
 Path("output").mkdir(exist_ok=True); Path("output/eastmoney_endpoint_comparison.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
 print(json.dumps({"tested_at_beijing":report["tested_at_beijing"],"elapsed_wall_seconds":report["elapsed_wall_seconds"],"summary":summary},ensure_ascii=False,indent=2),flush=True); print("DETAIL_FILE=output/eastmoney_endpoint_comparison.json",flush=True)
if __name__=="__main__": main()
