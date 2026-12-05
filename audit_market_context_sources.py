#!/usr/bin/env python3
"""Read-only source feasibility audit for Eastmoney sector/index endpoints.

This script does not write production market data. It checks endpoint reachability,
response shape, recent/history coverage, and whether constituent endpoints expose
a dated historical membership query (they currently appear to expose current lists).
"""
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ashare.storage.paths import diagnostics_root

BASE = Path(__file__).resolve().parent
BJ = timezone(timedelta(hours=8))
OUT = diagnostics_root() / "market_context_source_audit"
OUT.mkdir(parents=True, exist_ok=True)
TODAY = datetime.now(BJ).strftime("%Y-%m-%d")
START = os.getenv("AUDIT_START_DATE", "20260901")
END = os.getenv("AUDIT_END_DATE", "20261201")
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; AShareMarketScanner/1.0)", "Referer": "https://quote.eastmoney.com/"}


def get_json(url, attempts=3):
    last = None
    for i in range(attempts):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=20) as resp:
                raw = resp.read().decode("utf-8")
            return json.loads(raw)
        except Exception as exc:
            last = repr(exc)
            time.sleep(1.5 * (i + 1))
    raise RuntimeError(last)


def record_call(audit, name, url, parser):
    item = {"name": name, "url": url, "ok": False}
    try:
        payload = get_json(url)
        parsed = parser(payload)
        item.update({"ok": True, "result": parsed})
    except Exception as exc:
        item["error"] = repr(exc)
    audit["checks"].append(item)
    return item


def clist_url(fs, fields, pz=1000):
    params = {
        "pn": "1", "pz": str(pz), "po": "1", "np": "1",
        "fltt": "2", "invt": "2", "fid": "f3",
        "fs": fs, "fields": fields,
    }
    return "https://push2.eastmoney.com/api/qt/clist/get?" + urllib.parse.urlencode(params, safe=",:+!")


def parse_sector_list(payload):
    data = payload.get("data") or {}
    rows = data.get("diff") or []
    if not rows:
        raise ValueError("No sector rows returned")
    return {
        "total": data.get("total"),
        "rows_returned": len(rows),
        "sample": [{"code": x.get("f12"), "name": x.get("f14"), "change_pct": x.get("f3")} for x in rows[:5]],
        "sample_codes": [x.get("f12") for x in rows[:5] if x.get("f12")],
    }


def parse_members(payload):
    data = payload.get("data") or {}
    rows = data.get("diff") or []
    return {"total": data.get("total"), "rows_returned": len(rows),
            "sample": [{"code": x.get("f12"), "name": x.get("f14")} for x in rows[:5]]}


def history_url(secid):
    params = {
        "secid": secid, "klt": "101", "fqt": "0", "beg": START, "end": END,
        "fields1": "f1,f2,f3,f4,f5,f6",
        "fields2": "f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61",
    }
    return "https://push2his.eastmoney.com/api/qt/stock/kline/get?" + urllib.parse.urlencode(params)


def parse_history(payload):
    data = payload.get("data") or {}
    rows = data.get("klines") or []
    return {"code": data.get("code"), "name": data.get("name"),
            "rows_returned": len(rows), "first_row": rows[0] if rows else None,
            "last_row": rows[-1] if rows else None}


def main():
    audit = {
        "audit_date": TODAY,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "period": {"start": START, "end": END},
        "purpose": "read_only_source_feasibility_audit_not_production_collection",
        "checks": [],
        "limitations": [
            "Current constituent endpoints do not establish historical point-in-time membership.",
            "Vendor capital-flow values are vendor-calculated estimates, not exchange-confirmed institutional flows.",
            "Endpoint availability in this test does not imply a service-level guarantee or redistribution license."
        ],
    }

    fields = "f12,f14,f3,f104,f105,f128,f136"
    for kind, fs in [("eastmoney_industry_list", "m:90+t:2+f:!50"),
                     ("eastmoney_concept_list", "m:90+t:3+f:!50")]:
        item = record_call(audit, kind, clist_url(fs, fields), parse_sector_list)
        if item["ok"]:
            codes = item["result"]["sample_codes"]
            for code in codes[:3]:
                member_fs = "b:" + code + "+f:!50"
                record_call(audit, kind + "_current_members_" + code,
                            clist_url(member_fs, "f12,f13,f14,f2,f3", 1000), parse_members)
                record_call(audit, kind + "_daily_history_" + code,
                            history_url("90." + code), parse_history)

    indices = {
        "sse_composite": "1.000001",
        "szse_component": "0.399001",
        "chinext": "0.399006",
        "star50": "1.000688",
        "csi300": "1.000300",
        "csi1000": "1.000852",
        "cn2000": "0.399303",
    }
    for name, secid in indices.items():
        record_call(audit, "index_daily_" + name, history_url(secid), parse_history)

    critical = [x for x in audit["checks"] if x["name"] in
                ("eastmoney_industry_list", "eastmoney_concept_list",
                 "index_daily_sse_composite", "index_daily_szse_component")]
    audit["verdict"] = "PASS_ENDPOINT_FEASIBILITY" if critical and all(x["ok"] for x in critical) else "NEEDS_REVIEW"
    audit["successful_checks"] = sum(bool(x["ok"]) for x in audit["checks"])
    audit["failed_checks"] = sum(not x["ok"] for x in audit["checks"])
    path = OUT / (TODAY + ".json")
    path.write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"verdict": audit["verdict"], "successful_checks": audit["successful_checks"],
                      "failed_checks": audit["failed_checks"], "report": str(path)}, ensure_ascii=False))
    if audit["verdict"] != "PASS_ENDPOINT_FEASIBILITY":
        sys.exit(1)


if __name__ == "__main__":
    main()
