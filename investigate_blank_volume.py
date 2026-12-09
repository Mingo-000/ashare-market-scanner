#!/usr/bin/env python3
"""Investigate the 29 BaoStock rows with blank volume/amount in run #4."""
import csv, json, time
from datetime import datetime, timezone, timedelta
from pathlib import Path
import requests
import baostock as bs
from ashare.providers.baostock_concurrency import login_with_slot, logout_with_slot

BJ=timezone(timedelta(hours=8))
DATES=["2026-11-17","2026-11-18","2026-11-19","2026-11-20","2026-11-23","2026-11-24","2026-11-25","2026-11-26","2026-11-27","2026-11-30"]
CASES=[
("sh.600185","珠免集团",["2026-11-17","2026-11-18","2026-11-19","2026-11-20","2026-11-23","2026-11-24","2026-11-25"]),
("sh.600381","青海春天",["2026-11-27"]),
("sh.600567","山鹰国际",["2026-11-19","2026-11-20","2026-11-23","2026-11-24","2026-11-25"]),
("sh.603580","艾艾精工",["2026-11-23"]),
("sh.603595","东尼电子",["2026-11-25"]),
("sh.605255","天普股份",["2026-11-17","2026-11-18"]),
("sh.688798","艾为电子",["2026-11-17","2026-11-18","2026-11-19","2026-11-20","2026-11-23"]),
("sz.000635","英力特",["2026-11-17","2026-11-18","2026-11-19","2026-11-20","2026-11-23"]),
("sz.002122","汇洲智能",["2026-11-20"]),
("sz.002872","天圣制药",["2026-11-23"]),
]
SINA="https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/CN_MarketData.getKLineData"
s=requests.Session(); s.headers.update({"User-Agent":"Mozilla/5.0","Referer":"https://finance.sina.com.cn/"})
def main():
    login, connection_slot=login_with_slot(bs)
    if login.error_code!="0": raise RuntimeError(login.error_msg)
    out=[]
    try:
      for code,name,dates in CASES:
        q=bs.query_history_k_data_plus(code,"date,code,open,high,low,close,volume,amount,turn,tradestatus,isST",min(dates),max(dates),frequency="d",adjustflag="3")
        bao=[]
        while q.next(): bao.append(dict(zip(q.fields,q.get_row_data())))
        if q.error_code!="0": raise RuntimeError(code+" "+q.error_msg)
        market,num=code.split("."); symbol=("sh" if market=="sh" else "sz")+num
        try:
          resp=s.get(SINA,params={"symbol":symbol,"scale":"240","ma":"no","datalen":"100"},timeout=(10,30)); resp.raise_for_status()
          sina=resp.json()
          smap={x.get("day"):x for x in sina} if isinstance(sina,list) else {}
          sina_error=None
        except Exception as e:
          smap={}; sina_error=repr(e)
        bmap={x.get("date"):x for x in bao}
        for day in dates:
          b=bmap.get(day); si=smap.get(day)
          out.append({"code":code,"name":name,"date":day,
            "baostock":None if b is None else {k:b.get(k) for k in ("open","high","low","close","volume","amount","turn","tradestatus","isST")},
            "sina":None if si is None else {k:si.get(k) for k in ("open","high","low","close","volume")},
            "sina_error":sina_error,
            "classification":"pending"})
          time.sleep(0.15)
    finally: logout_with_slot(bs, connection_slot)
    # classify conservatively: do not infer zero or fill values automatically.
    for x in out:
      b=x["baostock"]; si=x["sina"]
      if b is None: x["classification"]="BAOSTOCK_ROW_MISSING"
      elif b.get("volume") not in ("",None) and b.get("amount") not in ("",None): x["classification"]="NO_LONGER_BLANK_ON_RECHECK"
      elif b.get("tradestatus")=="0": x["classification"]="SUSPENDED_BUT_VOLUME_AMOUNT_BLANK_ANOMALY"
      elif si and si.get("volume") not in ("",None): x["classification"]="BAOSTOCK_BLANK_SINA_HAS_VOLUME"
      elif si is None: x["classification"]="NO_SINA_MATCH_UNRESOLVED"
      else: x["classification"]="BOTH_SOURCES_MISSING_OR_UNCLEAR"
    report={"checked_at_beijing":datetime.now(BJ).isoformat(),"source_run":46465509251,
      "case_count":len(CASES),"row_count":len(out),"classification_counts":{},
      "rows":out,"policy":"Diagnostic only. No missing values are imputed or written into production history."}
    for x in out: report["classification_counts"][x["classification"]]=report["classification_counts"].get(x["classification"],0)+1
    Path("output").mkdir(exist_ok=True)
    Path("output/blank_volume_investigation.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False,indent=2),flush=True)
if __name__=="__main__": main()
