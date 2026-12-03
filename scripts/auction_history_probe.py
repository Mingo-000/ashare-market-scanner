#!/usr/bin/env python3
import argparse, csv, json, time
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
import akshare as ak
import requests

BOARDS = ("main_sh", "main_sz")  # Re-run after pool-crosscheck scope fix
def read_csv(path):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

def trading_dates(root):
    return sorted(p.stem for p in (root / "main_sh" / "daily").glob("2026-*.csv"))

def make_month_pool(root, month):
    dates = trading_dates(root)
    output, daily_counts = [], []
    for auction_date in [d for d in dates if d.startswith(month)]:
        idx = dates.index(auction_date)
        if idx < 2:
            daily_counts.append({"auction_date": auction_date, "status": "MISSING_PRIOR_DAYS"})
            continue
        signal_date, prior_date = dates[idx-1], dates[idx-2]
        day_pool, count_by_board = [], {}
        for board in BOARDS:
            prev_rows = read_csv(root / board / "daily" / f"{signal_date}.csv")
            prior_rows = {r["code"]: r for r in read_csv(root / board / "daily" / f"{prior_date}.csv")}
            for r in prev_rows:
                old, name = prior_rows.get(r["code"]), r.get("name", "")
                if not old or "ST" in name.upper() or "退" in name:
                    continue
                try:
                    old_close, close = Decimal(old["close"]), Decimal(r["close"])
                    limit_price = (old_close * Decimal("1.10")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                except Exception:
                    continue
                if close == limit_price:
                    day_pool.append({"auction_date": auction_date, "signal_date": signal_date,
                        "prior_date": prior_date, "code": r["code"], "name": name, "board": board,
                        "previous_close": str(old_close), "limit_up_price": str(limit_price),
                        "signal_close": str(close)})
            count_by_board[board] = sum(x["board"] == board for x in day_pool)
        output.extend(day_pool)
        daily_counts.append({"auction_date": auction_date, "signal_date": signal_date, "prior_date": prior_date,
            "main_sh": count_by_board.get("main_sh", 0), "main_sz": count_by_board.get("main_sz", 0),
            "total": len(day_pool), "status": "POOL_BUILT"})
    return output, daily_counts

def safe_request(label, fn):
    start = time.time()
    try:
        result = fn()
        return {"source": label, "elapsed_seconds": round(time.time()-start, 3), **result}
    except Exception as e:
        return {"source": label, "elapsed_seconds": round(time.time()-start, 3), "status": "ERROR", "error": repr(e)}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-root", default="data_ro/data/boards")
    ap.add_argument("--month", default="2026-11")
    ap.add_argument("--probe-date", default="2026-11-30")
    ap.add_argument("--sample-size", type=int, default=2)
    a = ap.parse_args()
    out = Path("output/auction_history_202611"); out.mkdir(parents=True, exist_ok=True)
    pool, counts = make_month_pool(Path(a.data_root), a.month)
    fields = ["auction_date","signal_date","prior_date","code","name","board","previous_close","limit_up_price","signal_close"]
    with (out/"november_daily_stock_pool.csv").open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows(pool)
    (out/"november_pool_summary.json").write_text(json.dumps({"month":a.month,"trading_days":len(counts),
        "stock_days":len(pool),"daily_counts":counts},ensure_ascii=False,indent=2),encoding="utf-8")
    day_pool=[x for x in pool if x["auction_date"]==a.probe_date]
    samples=day_pool[:a.sample_size]
    if not samples: raise RuntimeError(f"No historical pool for {a.probe_date}")
    audit={"month":a.month,"probe_date":a.probe_date,"sample_size":len(samples),"sample_pool":samples,"sources":[]}
    signal_date=samples[0]["signal_date"]
    def pool_crosscheck():
        df=ak.stock_zt_pool_em(date=signal_date.replace("-",""))
        if df is None or df.empty:
            return {"status":"NO_DATA","signal_date":signal_date}
        code_col=next((x for x in ("代码","股票代码") if x in df.columns),None)
        name_col=next((x for x in ("名称","股票简称") if x in df.columns),None)
        if not code_col:
            return {"status":"SCHEMA_MISMATCH","columns":list(df.columns)}
        source={}
        for _,row in df.iterrows():
            code=str(row[code_col]).split(".")[0].zfill(6)
            name=str(row[name_col]) if name_col else ""
            if code.startswith(("600","601","603","605","000","001","002","003")) and "ST" not in name.upper() and "退" not in name:
                source[code]=name
        target={x["code"].split(".")[-1] for x in day_pool}
        diagnostics=[]
        for sample_code in ("000026","600105","603407","002008","600330"):
            pool_row=next((x for x in day_pool if x["code"].endswith(sample_code)),None)
            if not pool_row:
                continue
            hist=ak.stock_zh_a_hist_em(symbol=sample_code,period="daily",start_date=signal_date.replace("-",""),
                                       end_date=signal_date.replace("-",""),adjust="")
            records=hist.to_dict("records") if hist is not None else []
            diagnostics.append({"code":sample_code,"a_layer_previous_close":pool_row["previous_close"],
                "a_layer_signal_close":pool_row["signal_close"],"akshare_daily_rows":records[:1]})
        return {"status":"PASS" if target==set(source) else "MISMATCH","signal_date":signal_date,
                "a_layer_main_board_non_st_count":len(target),"akshare_main_board_non_st_count":len(source),
                "intersection_count":len(target & set(source)),
                "missing_from_akshare":sorted(target-set(source))[:100],
                "extra_in_akshare":sorted(set(source)-target)[:100],
                "price_source_diagnostics":diagnostics}
    audit["pool_crosscheck"]=safe_request("AKShare historical limit-up pool",pool_crosscheck)
    print(json.dumps({"pool_crosscheck":audit["pool_crosscheck"]},ensure_ascii=False),flush=True)
    for stock in samples:
        code=stock["code"].split(".")[-1]; prefix="sh" if stock["board"]=="main_sh" else "sz"
        secid=("1." if prefix=="sh" else "0.")+code
        def ak_probe():
            df=ak.stock_zh_a_hist_pre_min_em(symbol=code,start_time="09:15:00",end_time="09:26:00")
            records=df.to_dict("records") if df is not None else []
            dates=sorted({str(x.get("时间",""))[:10] for x in records})
            rows=[x for x in records if str(x.get("时间","")).startswith(a.probe_date)]
            return {"status":"DATA" if rows else "NO_HISTORICAL_ROWS","requested_date":a.probe_date,
                    "returned_dates":dates,"requested_date_rows":len(rows),"preview":rows[:2]}
        def em_probe():
            params={"secid":secid,"ndays":"1","iscr":"1","iscca":"0",
                "fields1":"f1,f2,f3,f4,f5,f6,f7,f8,f9,f10,f11,f12,f13",
                "fields2":"f51,f52,f53,f54,f55,f56,f57,f58"}
            r=requests.get("https://push2.eastmoney.com/api/qt/stock/trends2/get",params=params,
                headers={"User-Agent":"Mozilla/5.0","Referer":"https://quote.eastmoney.com/"},timeout=20)
            r.raise_for_status(); payload=r.json(); trends=(payload.get("data") or {}).get("trends") or []
            rows=[x for x in trends if str(x).startswith(a.probe_date)]
            return {"status":"DATA" if rows else "NO_HISTORICAL_ROWS","requested_date":a.probe_date,
                    "returned_rows_total":len(trends),"requested_date_rows":len(rows),"preview":rows[:2]}
        def ashare_probe():
            r=requests.get("https://api.ashareapi.com/v1/auction",
                params={"code":prefix+code,"mode":"stock-history","date":a.probe_date},
                headers={"User-Agent":"auction-history-probe/1.0"},timeout=20)
            return {"status":"DATA" if r.ok else f"HTTP_{r.status_code}","http_status":r.status_code,"body":r.text[:1000]}
        def zhun_probe():
            r=requests.post("https://zhunData.cn/api/zhunzi_v1/hist-quotes/bidding",
                json={"code":code,"date":a.probe_date},headers={"Content-Type":"application/json"},timeout=20)
            return {"status":"DATA" if r.ok else f"HTTP_{r.status_code}","http_status":r.status_code,"body":r.text[:1000]}
        for label,fn in [("AKShare pre_min",ak_probe),("Eastmoney trends2",em_probe),
                         ("AshareAPI historical",ashare_probe),("ZhunData bidding",zhun_probe)]:
            item=safe_request(label,fn); item.update({"code":stock["code"],"name":stock["name"],"auction_date":a.probe_date})
            audit["sources"].append(item); print(json.dumps(item,ensure_ascii=False),flush=True); time.sleep(.4)
    (out/"historical_source_probe.json").write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps({"month_pool_stock_days":len(pool),"trading_days":len(counts),"probe_samples":len(samples)},ensure_ascii=False),flush=True)

if __name__=="__main__": main()
