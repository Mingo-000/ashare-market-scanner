#!/usr/bin/env python3
"""Free pytdx probe for all STAR-market 5-minute bars.

One request per symbol, one persistent TdxHq_API connection per worker thread.
This is a diagnostic collector, not a claim of real-time suitability.
"""
import concurrent.futures
import json
import socket
import threading
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

from pytdx.hq import TdxHq_API

BJ = timezone(timedelta(hours=8))
SERVERS = [
    ("180.153.18.170", 7709),
    ("180.153.18.172", 80),
    ("202.108.253.139", 80),
    ("60.191.117.167", 7709),
]
WORKERS = 8
_tls = threading.local()
_server = None

def probe_servers():
    checks = []
    for host, port in SERVERS:
        t = time.monotonic()
        try:
            with socket.create_connection((host, port), timeout=4):
                checks.append({"host": host, "port": port, "tcp_ok": True,
                               "connect_seconds": round(time.monotonic()-t, 3)})
        except Exception as e:
            checks.append({"host": host, "port": port, "tcp_ok": False,
                           "error": repr(e), "connect_seconds": round(time.monotonic()-t, 3)})
    return checks

def get_universe():
    # Eastmoney is used only to obtain today's current STAR symbol list.
    import requests
    url = "https://push2.eastmoney.com/api/qt/clist/get"
    params_base = {"pz": 100, "po": 1, "np": 1,
        "ut": "fa5fd1943c7b386f172d6893dbfba10b", "fltt": 2, "invt": 2,
        "fid": "f12", "fs": "m:1+t:23", "fields": "f12,f14,f13"}
    rows = []
    with requests.Session() as s:
        total_pages = None
        for page in range(1, 20):
            params = dict(params_base, pn=page)
            r = s.get(url, params=params, timeout=12,
                      headers={"User-Agent": "Mozilla/5.0"})
            r.raise_for_status()
            data = r.json().get("data") or {}
            if total_pages is None:
                total_pages = max(1, (int(data.get("total", 0))+99)//100)
            for x in data.get("diff") or []:
                code = str(x.get("f12", "")).zfill(6)
                if code.startswith(("688", "689")):
                    rows.append({"code": code, "name": x.get("f14")})
            if page >= total_pages:
                break
    return sorted({x["code"]: x for x in rows}.values(), key=lambda x:x["code"])

def api_for_thread():
    api = getattr(_tls, "api", None)
    if api is None:
        api = TdxHq_API()
        if not api.connect(_server[0], _server[1], time_out=5):
            raise ConnectionError("pytdx connect returned false")
        _tls.api = api
    return api

def fetch_one(stock):
    t = time.monotonic()
    code = stock["code"]
    market = 1 if code.startswith(("5", "6", "9")) else 0
    result = dict(stock, market=market)
    try:
        api = api_for_thread()
        bars = api.get_security_bars(0, market, code, 0, 2) or []
        result["bar_count"] = len(bars)
        result["bars"] = bars
        result["last_bar"] = bars[-1] if bars else None
        result["ok"] = bool(bars)
    except Exception as e:
        result["ok"] = False
        result["error"] = repr(e)
    result["elapsed_seconds"] = round(time.monotonic()-t, 3)
    return result

def main():
    started = time.monotonic()
    tested_at = datetime.now(BJ).isoformat()
    server_checks = probe_servers()
    Path("output").mkdir(exist_ok=True)
    tcp_ok = [x for x in server_checks if x["tcp_ok"]]
    if not tcp_ok:
        report = {"provider":"pytdx public quote servers", "tested_at_beijing":tested_at,
                  "server_checks":server_checks, "fatal_error":"No public server TCP port reachable.",
                  "total_elapsed_seconds":round(time.monotonic()-started,2)}
        Path("output/pytdx_star_5min_probe.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
        print(json.dumps(report,ensure_ascii=False,indent=2), flush=True)
        raise SystemExit(2)

    # Use the lowest-latency reachable endpoint for this controlled first test.
    global _server
    best = min(tcp_ok, key=lambda x:x["connect_seconds"])
    _server = (best["host"], best["port"])
    try:
        universe = get_universe()
    except Exception as e:
        report = {"provider":"pytdx public quote server; category=0 (5-minute)",
                  "tested_at_beijing":tested_at, "server_checks":server_checks,
                  "selected_server":_server, "fatal_error":"Could not obtain STAR symbol universe: "+repr(e),
                  "note":"TCP server reachability was tested before the symbol-list request failed.",
                  "total_elapsed_seconds":round(time.monotonic()-started,2)}
        Path("output/pytdx_star_5min_probe.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
        print(json.dumps(report,ensure_ascii=False,indent=2),flush=True)
        raise SystemExit(4)
    print(f"pytdx endpoint={_server[0]}:{_server[1]}, STAR symbols={len(universe)}, workers={WORKERS}",flush=True)
    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futures = [pool.submit(fetch_one, x) for x in universe]
        for i, f in enumerate(concurrent.futures.as_completed(futures), 1):
            results.append(f.result())
            if i % 50 == 0 or i == len(futures):
                print(f"Progress {i}/{len(futures)}", flush=True)
    results.sort(key=lambda x:x["code"])
    valid = [x for x in results if x.get("ok")]
    stamps = sorted({str(x.get("last_bar",{}).get("datetime")) for x in valid if x.get("last_bar")})
    report = {
        "provider":"pytdx public quote server; category=0 (5-minute)",
        "tested_at_beijing":tested_at, "selected_server":_server,
        "server_checks":server_checks, "universe_count":len(universe),
        "success_count":len(valid), "failure_count":len(universe)-len(valid),
        "success_rate_pct":round(100*len(valid)/len(universe),2) if universe else 0,
        "latest_bar_timestamps":stamps[-10:], "workers":WORKERS,
        "total_elapsed_seconds":round(time.monotonic()-started,2),
        "results":results
    }
    Path("output/pytdx_star_5min_probe.json").write_text(json.dumps(report,ensure_ascii=False,indent=2,default=str),encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k!="results"},ensure_ascii=False,indent=2),flush=True)
    if len(valid) == 0:
        raise SystemExit(3)

if __name__ == "__main__":
    main()
