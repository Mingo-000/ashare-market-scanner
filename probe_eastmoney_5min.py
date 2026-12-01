#!/usr/bin/env python3
"""Read-only probe of Eastmoney public intraday 5-minute A-share K-lines.

No API key or paid licence is required. This is a small-sample diagnostic only;
it does not modify production market-data workflows.
"""
import concurrent.futures
import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

BJ = timezone(timedelta(hours=8))
NOW = datetime.now(BJ)
TODAY = NOW.strftime("%Y%m%d")
BASE = "https://push2his.eastmoney.com/api/qt/stock/kline/get"
FIELDS1 = "f1,f2,f3,f4,f5,f6"
FIELDS2 = "f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
    "Referer": "https://quote.eastmoney.com/",
    "Accept": "application/json,text/plain,*/*",
}
# Representative samples across Shanghai, Shenzhen, STAR, ChiNext and Beijing.
SAMPLES = [
    ("1.600000", "浦发银行", "沪市主板"),
    ("1.600036", "招商银行", "沪市主板"),
    ("1.600519", "贵州茅台", "沪市主板"),
    ("1.601318", "中国平安", "沪市主板"),
    ("1.601899", "紫金矿业", "沪市主板"),
    ("1.603986", "兆易创新", "沪市主板"),
    ("1.688001", "华兴源创", "科创板"),
    ("1.688041", "海光信息", "科创板"),
    ("1.688981", "中芯国际", "科创板"),
    ("0.000001", "平安银行", "深市主板"),
    ("0.000858", "五粮液", "深市主板"),
    ("0.002415", "海康威视", "深市主板"),
    ("0.002594", "比亚迪", "深市主板"),
    ("0.300750", "宁德时代", "创业板"),
    ("0.300059", "东方财富", "创业板"),
    ("0.300124", "汇川技术", "创业板"),
    ("0.301308", "江波龙", "创业板"),
    ("0.301358", "湖南裕能", "创业板"),
    ("0.430047", "诺思兰德", "北交所"),
    ("0.920주001", "北交所格式待确认", "北交所格式测试"),
]

def probe(secid, name, board):
    started = time.monotonic()
    params = {
        "secid": secid,
        "ut": "fa5fd1943c7b386f172d6893dbfba10b",
        "fields1": FIELDS1,
        "fields2": FIELDS2,
        "klt": "5",
        "fqt": "0",
        "beg": TODAY,
        "end": TODAY,
        "lmt": "1000",
        "_": str(int(time.time() * 1000)),
    }
    item = {"secid": secid, "name": name, "board": board}
    try:
        r = requests.get(BASE, params=params, headers=HEADERS, timeout=15)
        item["http_status"] = r.status_code
        item["elapsed_seconds"] = round(time.monotonic() - started, 3)
        if r.status_code != 200:
            item["error"] = "HTTP_" + str(r.status_code)
            item["body_preview"] = r.text[:300]
            return item
        payload = r.json()
        data = payload.get("data") if isinstance(payload, dict) else None
        klines = (data or {}).get("klines") or []
        item["response_name"] = (data or {}).get("name")
        item["row_count"] = len(klines)
        item["first_rows"] = klines[:2]
        item["last_rows"] = klines[-4:]
        item["today_rows"] = [x for x in klines if str(x).startswith(NOW.strftime("%Y-%m-%d"))]
        # Do not assume whether the provider labels a bar by its start or end time.
        item["target_time_candidates"] = [
            x for x in item["today_rows"]
            if len(x.split(",")) > 0 and x.split(",")[0].endswith(("14:30", "14:35"))
        ]
        item["empty_reason_hint"] = "empty klines; could be non-trading day, unavailable intraday history, or endpoint restriction" if not klines else None
    except Exception as e:
        item["error"] = repr(e)
        item["elapsed_seconds"] = round(time.monotonic() - started, 3)
    return item

def main():
    t0 = time.monotonic()
    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(probe, *s) for s in SAMPLES]
        for f in concurrent.futures.as_completed(futures):
            results.append(f.result())
    results.sort(key=lambda x: next((i for i, s in enumerate(SAMPLES) if s[0] == x["secid"]), 999))
    ok = sum(1 for x in results if x.get("http_status") == 200 and "row_count" in x)
    nonempty = sum(1 for x in results if x.get("row_count", 0) > 0)
    report = {
        "provider": "Eastmoney public push2his K-line endpoint",
        "tested_at_beijing": NOW.isoformat(),
        "trade_date": NOW.strftime("%Y-%m-%d"),
        "period": "5-minute (klt=5), unadjusted (fqt=0)",
        "sample_count": len(SAMPLES),
        "http_200_count": ok,
        "nonempty_kline_count": nonempty,
        "elapsed_total_seconds": round(time.monotonic() - t0, 3),
        "target_interval_to_inspect": "14:30-14:35; raw timestamps are preserved without assuming start/end convention",
        "samples": results,
        "limitations": [
            "This is a 20-symbol probe, not proof of full-market coverage or sustainable request capacity.",
            "A 200 response with empty klines is not counted as a successful data result.",
            "Public unofficial endpoints may rate-limit, block, or change without notice.",
            "The 5-minute timestamp convention must be confirmed against live observed data before production use.",
            "The Beijing Stock Exchange sample uses a representative 4xxxxx code; the exact secid mapping must be verified before interpreting that row."
        ],
    }
    Path("output").mkdir(exist_ok=True)
    Path("output/eastmoney_5min_probe.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)

if __name__ == "__main__":
    main()
