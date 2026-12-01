#!/usr/bin/env python3
"""Probe all STAR Market (科创板) symbols using Eastmoney's public 5-minute K-line endpoint.
Read-only diagnostic; does not touch production data or strategy workflows.
"""
import concurrent.futures, json, time
from datetime import datetime, timedelta, timezone
from pathlib import Path
import requests

BJ = timezone(timedelta(hours=8))
NOW = datetime.now(BJ)
TODAY = NOW.strftime("%Y%m%d")
LIST_URL = "https://push2.eastmoney.com/api/qt/clist/get"
KLINE_URL = "https://push2his.eastmoney.com/api/qt/stock/kline/get"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
    "Referer": "https://quote.eastmoney.com/",
}
FIELDS_LIST = "f12,f14,f13"
FIELDS1 = "f1,f2,f3,f4,f5,f6"
FIELDS2 = "f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61"

def get_universe():
    s = requests.Session()
    out, page, pages = [], 1, 1
    while page <= pages:
        params = {
            "pn": page, "pz": 100, "po": 1, "np": 1,
            "ut": "fa5fd1943c7b386f172d6893dbfba10b",
            "fltt": 2, "invt": 2, "fid": "f12",
            "fs": "m:1+t:23", "fields": FIELDS_LIST,
        }
        r = s.get(LIST_URL, params=params, headers=HEADERS, timeout=20)
        r.raise_for_status()
        j = r.json()
        data = j.get("data") or {}
        if page == 1:
            pages = max(1, (int(data.get("total", 0)) + 99) // 100)
        for row in data.get("diff") or []:
            code = str(row.get("f12", "")).zfill(6)
            if code.startswith("688") or code.startswith("689"):
                out.append({"code": code, "name": row.get("f14"), "market": str(row.get("f13", "1"))})
        page += 1
    # De-duplicate while preserving order
    seen, unique = set(), []
    for x in out:
        if x["code"] not in seen:
            seen.add(x["code"]); unique.append(x)
    return unique

def probe(stock):
    code, market = stock["code"], stock["market"]
    secid = f"{market}.{code}"
    params = {
        "secid": secid, "ut": "fa5fd1943c7b386f172d6893dbfba10b",
        "fields1": FIELDS1, "fields2": FIELDS2, "klt": "5", "fqt": "0",
        "beg": TODAY, "end": TODAY, "lmt": "1000",
        "_": str(int(time.time() * 1000)),
    }
    item = dict(stock, secid=secid)
    for attempt in range(3):
        started = time.monotonic()
        try:
            r = requests.get(KLINE_URL, params=params, headers=HEADERS, timeout=18)
            item["http_status"] = r.status_code
            item["elapsed_seconds"] = round(time.monotonic() - started, 3)
            if r.status_code == 200:
                payload = r.json()
                data = payload.get("data") or {}
                rows = data.get("klines") or []
                item["response_name"] = data.get("name")
                item["row_count"] = len(rows)
                item["first_row"] = rows[0] if rows else None
                item["last_row"] = rows[-1] if rows else None
                item["target_time_candidates"] = [x for x in rows if x.split(",")[0].endswith(("14:30", "14:35"))]
                return item
            item["error"] = f"HTTP_{r.status_code}: {r.text[:160]}"
        except Exception as e:
            item["error"] = repr(e)
        if attempt < 2:
            time.sleep(0.8 * (attempt + 1))
    return item

def main():
    t0 = time.monotonic()
    universe = get_universe()
    print(f"STAR universe count: {len(universe)}", flush=True)
    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(probe, x) for x in universe]
        for i, f in enumerate(concurrent.futures.as_completed(futures), 1):
            results.append(f.result())
            if i % 25 == 0 or i == len(universe):
                print(f"Progress: {i}/{len(universe)}", flush=True)
    results.sort(key=lambda x: x["code"])
    nonempty = [x for x in results if x.get("row_count", 0) > 0]
    report = {
        "provider": "Eastmoney public push2his endpoint",
        "tested_at_beijing": NOW.isoformat(), "trade_date": NOW.strftime("%Y-%m-%d"),
        "board": "STAR Market / 科创板 (688/689)",
        "universe_count": len(universe),
        "http_200_count": sum(x.get("http_status") == 200 for x in results),
        "nonempty_kline_count": len(nonempty),
        "empty_kline_count": sum(x.get("http_status") == 200 and x.get("row_count", 0) == 0 for x in results),
        "error_count": sum("error" in x for x in results),
        "total_elapsed_seconds": round(time.monotonic() - t0, 2),
        "total_returned_bars": sum(x.get("row_count", 0) for x in results),
        "symbols_with_48_bars": sum(x.get("row_count") == 48 for x in results),
        "symbols_with_24_bars": sum(x.get("row_count") == 24 for x in results),
        "target_interval_candidates_count": sum(bool(x.get("target_time_candidates")) for x in results),
        "results": results,
        "caveats": [
            "HTTP 200 alone is not a valid data success; empty K-line responses are counted separately.",
            "Intraday row counts depend on test time; 48 bars is expected only after a complete regular session.",
            "Timestamp start/end convention is not inferred; target time candidates are raw observations only.",
            "Unofficial public endpoints may rate-limit, block, or change without notice.",
            "This probe does not validate OHLCV against Eastmoney app or prove suitability for live trading."
        ]
    }
    Path("output").mkdir(exist_ok=True)
    Path("output/eastmoney_star_all_5min.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    # Compact CSV-like text for quick inspection in Actions logs
    print(json.dumps({k:v for k,v in report.items() if k != "results"}, ensure_ascii=False, indent=2), flush=True)
    print("DETAIL_FILE=output/eastmoney_star_all_5min.json", flush=True)

if __name__ == "__main__":
    main()
