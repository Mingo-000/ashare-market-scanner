import json,time,traceback
from datetime import datetime
import requests

out={"tested_at_utc":datetime.utcnow().isoformat()+"Z","tests":{}}
def record(name,fn):
    t=time.time()
    try: out["tests"][name]={"ok":True,"elapsed_s":round(time.time()-t,2),"result":fn()}
    except Exception as e: out["tests"][name]={"ok":False,"elapsed_s":round(time.time()-t,2),"error":repr(e),"trace":traceback.format_exc()[-1200:]}

def baostock_test():
    import baostock as bs
    from ashare.providers.baostock_concurrency import login_with_slot, logout_with_slot
    lg, connection_slot=login_with_slot(bs)
    if lg.error_code!="0": raise RuntimeError(lg.error_msg)
    try:
        rs=bs.query_all_stock(day="2026-11-30")
        rows=[]
        while rs.next():
            rows.append(rs.get_row_data())
        if rs.error_code!="0": raise RuntimeError(rs.error_msg)
        q=bs.query_history_k_data_plus("sh.600000","date,code,open,high,low,close,volume,amount","2026-11-16","2026-11-30",frequency="d",adjustflag="2")
        bars=[]
        while q.next(): bars.append(q.get_row_data())
        if q.error_code!="0": raise RuntimeError(q.error_msg)
        return {"stock_count":len(rows),"sample_stock_rows":rows[:3],"sample_bar_count":len(bars),"sample_bars":bars[-3:]}
    finally: logout_with_slot(bs, connection_slot)

def sina_test():
    url="https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/CN_MarketData.getKLineData"
    r=requests.get(url,params={"symbol":"sh600000","scale":"240","ma":"no","datalen":"20"},headers={"User-Agent":"Mozilla/5.0","Referer":"https://finance.sina.com.cn/"},timeout=20)
    r.raise_for_status()
    data=r.json()
    if not isinstance(data,list) or not data: raise RuntimeError("empty/non-list K-line response")
    return {"status":r.status_code,"rows":len(data),"sample":data[-2:]}
record("baostock_universe_and_daily_kline",baostock_test)
record("sina_daily_kline",sina_test)
open("source_probe.json","w",encoding="utf-8").write(json.dumps(out,ensure_ascii=False,indent=2))
print(json.dumps(out,ensure_ascii=False,indent=2))
if not any(x.get("ok") for x in out["tests"].values()): raise SystemExit("all alternative source probes failed")
