#!/usr/bin/env python3
"""Diagnostic probe for Mairui intraday 5-minute A-share K-lines.

Requires MAIRUI_LICENCE environment variable. Reads only; does not touch production data.
"""
import json, os, time
from datetime import datetime, timezone, timedelta
from pathlib import Path
import requests

BJ = timezone(timedelta(hours=8))
NOW = datetime.now(BJ)
TODAY = NOW.strftime("%Y-%m-%d")
LICENCE = os.environ.get("MAIRUI_LICENCE", "").strip()
SAMPLES = {
    "main_sh": ("600000.SH", "浦发银行"),
    "star": ("688001.SH", "华兴源创"),
    "main_sz": ("000001.SZ", "平安银行"),
    "chinext": ("300750.SZ", "宁德时代"),
}
BASE = "https://api.mairuiapi.com"
TIMEOUT = 20

def get_json(url):
    started = time.monotonic()
    r = requests.get(url, timeout=TIMEOUT)
    elapsed = round(time.monotonic() - started, 3)
    try:
        payload = r.json()
    except Exception:
        payload = {"non_json_body": r.text[:500]}
    return {"http_status": r.status_code, "elapsed_seconds": elapsed, "payload": payload}

def main():
    if not LICENCE:
        raise SystemExit("Missing MAIRUI_LICENCE GitHub Actions secret. Add it under repository Settings > Secrets and variables > Actions.")
    report = {
        "tested_at_beijing": NOW.isoformat(),
        "trade_date": TODAY,
        "provider": "Mairui API",
        "period": "5-minute",
        "samples": {},
        "note": "Read-only diagnostic. Compare /today incremental endpoint and /latest endpoint. K-line close is only final after its interval has ended."
    }
    for key, (code, name) in SAMPLES.items():
        safe_code = code
        item = {"code": code, "name": name}
        # Current-day incremental endpoint introduced by Mairui.
        today_url = f"{BASE}/hsstock/today/{safe_code}/5/{LICENCE}?lt=10"
        latest_url = f"{BASE}/hsstock/latest/{safe_code}/5/n/{LICENCE}?lt=10"
        try:
            item["today_endpoint"] = get_json(today_url)
        except Exception as e:
            item["today_endpoint"] = {"error": repr(e)}
        try:
            item["latest_endpoint"] = get_json(latest_url)
        except Exception as e:
            item["latest_endpoint"] = {"error": repr(e)}
        for endpoint_name in ("today_endpoint", "latest_endpoint"):
            p = item[endpoint_name].get("payload")
            if isinstance(p, list):
                item[endpoint_name]["rows_today"] = [
                    row for row in p
                    if isinstance(row, dict) and str(row.get("t", "")).startswith(TODAY)
                ]
                item[endpoint_name]["row_count"] = len(p)
        report["samples"][key] = item
    Path("output").mkdir(exist_ok=True)
    Path("output/mairui_5min_probe.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)

if __name__ == "__main__":
    main()
