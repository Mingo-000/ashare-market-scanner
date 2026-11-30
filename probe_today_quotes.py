#!/usr/bin/env python3
"""Probe Eastmoney's paginated current-quote list endpoint; no historical K-line requests."""
import json, time
from datetime import datetime, timezone, timedelta
from pathlib import Path
import requests

OUT=Path("output"); OUT.mkdir(exist_ok=True)
URL="https://push2.eastmoney.com/api/qt/clist/get"
HEAD={"User-Agent":"Mozilla/5.0","Referer":"https://quote.eastmoney.com/"}
FS="m:1+t:2,m:1+t:23,m:0+t:6,m:0+t:80"
FIELDS="f12,f14,f2,f3,f5,f6,f15,f16,f17,f18"
def main():
    started=time.monotonic(); rows=[]; page=1; total=None; sizes=[]; errors=[]
    session=requests.Session()
    while page<=100:
        params={"pn":page,"pz":100,"po":1,"np":1,
          "ut":"bd1d9ddb04089700cf9c27f6f7426281","fltt":2,"invt":2,
          "fid":"f3","fs":FS,"fields":FIELDS}
        try:
            r=session.get(URL,params=params,headers=HEAD,timeout=20)
            r.raise_for_status()
            raw=r.content; sizes.append(len(raw)); obj=r.json()
            data=obj.get("data") or {}
            if total is None: total=int(data.get("total") or 0)
            batch=data.get("diff") or []
            if not batch: break
            rows.extend(batch)
            if len(batch)<100 or (total and len(rows)>=total): break
            page+=1; time.sleep(0.12)
        except Exception as e:
            errors.append({"page":page,"error":str(e)[:200]}); break
    valid=[]; missing={k:0 for k in FIELDS.split(",")}
    for x in rows:
        code=str(x.get("f12") or "")
        name=str(x.get("f14") or "")
        if code.startswith(("6","0","3")) and "ST" not in name.upper() and "退" not in name:
            valid.append(x)
        for k in missing:
            if x.get(k) is None: missing[k]+=1
    now=datetime.now(timezone(timedelta(hours=8))).isoformat()
    result={"test_time_beijing":now,"endpoint":"Eastmoney clist/get current quote list",
      "reported_total":total,"pages_read":page,"raw_rows":len(rows),
      "A_share_rows_after_code_name_filter":len(valid),
      "response_bytes_total":sum(sizes),"response_bytes_per_page":sizes,
      "elapsed_seconds":round(time.monotonic()-started,2),
      "fields_requested":FIELDS,"missing_field_counts":missing,
      "sample_rows":valid[:5],"errors":errors,
      "scope_note":"Current snapshot only; this endpoint does not provide the prior 5-10 trading days needed to validate the user's A/B patterns."}
    (OUT/"today_quote_probe.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
    (OUT/"today_quote_probe.md").write_text(
      "# 当日行情批量接口测试\n\n"+
      f"- 测试时间：{now}\n- 接口报告总数：{total}\n- 翻页数：{page}\n- 原始行数：{len(rows)}\n"+
      f"- 代码/名称初步过滤后：{len(valid)}\n- 响应总字节：{sum(sizes):,}\n"+
      f"- 总耗时：{result['elapsed_seconds']} 秒\n- 请求字段：{FIELDS}\n"+
      f"- 缺失字段计数：{json.dumps(missing,ensure_ascii=False)}\n"+
      f"- 错误：{json.dumps(errors,ensure_ascii=False)}\n\n"+
      "注意：这是当日行情快照测试，不含历史日K/分钟K。A/B形态仍需历史数据或此前已保存的历史指标。\n",encoding="utf-8")
    print(json.dumps(result,ensure_ascii=False,indent=2))
    if errors or not valid: raise SystemExit(1)
if __name__=="__main__": main()
