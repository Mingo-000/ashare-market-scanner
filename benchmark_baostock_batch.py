#!/usr/bin/env python3
"""Benchmark BaoStock daily-bar batch throughput on a balanced A-share sample."""
import csv, json, re, time
from datetime import datetime, timedelta, timezone
from pathlib import Path
import baostock as bs

BJ=timezone(timedelta(hours=8))
TODAY=datetime.now(BJ).date()
OUT=Path("output"); OUT.mkdir(exist_ok=True)
DATA=Path("data"); DATA.mkdir(exist_ok=True)
FIELDS="date,code,open,high,low,close,volume,amount"

def board(code):
    if re.fullmatch(r"sh\.(60|68)\d{4}",code):
        return "star" if code.startswith("sh.68") else "main_sh"
    if re.fullmatch(r"sz\.00\d{4}",code): return "main_sz"
    if re.fullmatch(r"sz\.30\d{4}",code): return "chinext"
    return None

def main():
    started=time.monotonic()
    login=bs.login()
    if login.error_code!="0": raise RuntimeError("BaoStock login failed: "+login.error_msg)
    try:
        cal=bs.query_trade_dates(start_date=(TODAY-timedelta(days=40)).isoformat(),end_date=TODAY.isoformat())
        if cal.error_code!="0": raise RuntimeError("trade calendar failed: "+cal.error_msg)
        days=[]
        while cal.next():
            x=dict(zip(cal.fields,cal.get_row_data()))
            if x.get("is_trading_day")=="1" and x.get("calendar_date","")<TODAY.isoformat():
                days.append(x["calendar_date"])
        if not days: raise RuntimeError("No completed trading date found")
        end=max(days); end_date=datetime.strptime(end,"%Y-%m-%d").date()
        start=(end_date-timedelta(days=25)).isoformat()
        rs=bs.query_all_stock(day=end)
        if rs.error_code!="0": raise RuntimeError("stock list failed: "+rs.error_msg)
        universe=[]
        while rs.next():
            x=dict(zip(rs.fields,rs.get_row_data()))
            code=x.get("code",""); name=x.get("code_name","")
            b=board(code)
            if b and x.get("tradeStatus")=="1" and "ST" not in name.upper() and "退" not in name:
                universe.append({"code":code,"name":name,"board":b})
        if rs.error_code!="0": raise RuntimeError("stock list read failed: "+rs.error_msg)
        universe.sort(key=lambda x:x["code"])
        board_counts={k:sum(1 for x in universe if x["board"]==k) for k in ("main_sh","star","main_sz","chinext")}
        sample=[]
        # Deterministic, evenly distributed sample: up to 50 names per board.
        for b in ("main_sh","star","main_sz","chinext"):
            sample.extend([x for x in universe if x["board"]==b][:50])
        if len(sample)<100: raise RuntimeError("Sample universe unexpectedly small: "+str(len(sample)))
        results=[]; errors=[]; rows_total=0
        for i,stock in enumerate(sample,1):
            q=bs.query_history_k_data_plus(stock["code"],FIELDS,start,end,frequency="d",adjustflag="3")
            if q.error_code!="0":
                errors.append({"code":stock["code"],"error":q.error_msg})
                continue
            rows=[]
            while q.next():
                row=dict(zip(q.fields,q.get_row_data()))
                rows.append(row)
            if q.error_code!="0":
                errors.append({"code":stock["code"],"error":"read: "+q.error_msg})
                continue
            rows_total+=len(rows)
            dates=[x["date"] for x in rows]
            valid=(len(rows)>0 and len(dates)==len(set(dates)) and all(
                float(x["open"])>0 and float(x["high"])>0 and float(x["low"])>0
                and float(x["close"])>0 and float(x["volume"])>=0 for x in rows))
            results.append({"code":stock["code"],"name":stock["name"],"board":stock["board"],
                "rows":len(rows),"first_date":min(dates) if dates else None,
                "last_date":max(dates) if dates else None,"valid":valid})
            if i%25==0: print("progress %d/%d success=%d errors=%d rows=%d"%(i,len(sample),len(results),len(errors),rows_total),flush=True)
        elapsed=round(time.monotonic()-started,1)
        success=len(results)
        rate=success/len(sample)
        sec_per_stock=elapsed/len(sample)
        estimated=round(sec_per_stock*len(universe),1)
        report={
          "tested_at_beijing":datetime.now(BJ).isoformat(),"as_of_date":end,
          "history_start":start,"universe_count":len(universe),"board_counts":board_counts,
          "sample_count":len(sample),"sample_success":success,"sample_errors":len(errors),
          "success_rate":round(rate,4),"rows_received":rows_total,
          "stocks_with_valid_rows":sum(1 for x in results if x["valid"]),
          "stocks_with_10_rows":sum(1 for x in results if x["rows"]>=10),
          "elapsed_seconds":elapsed,"seconds_per_stock":round(sec_per_stock,3),
          "estimated_full_universe_seconds":estimated,
          "estimated_full_universe_minutes":round(estimated/60,1),
          "errors_sample":errors[:30],"sample_results":results,
          "verdict":"PASS_SAMPLE" if rate>=0.98 and not errors and all(x["valid"] for x in results) else "NEEDS_REVIEW",
          "note":"This is a balanced throughput/data-quality sample, not a full-universe initialization."
        }
    finally:
        bs.logout()
    (OUT/"baostock_batch_benchmark.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False,indent=2),flush=True)
    if report["verdict"]!="PASS_SAMPLE": raise SystemExit("Batch benchmark did not pass")

if __name__=="__main__": main()
