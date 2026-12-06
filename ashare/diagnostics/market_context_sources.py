"""Legacy read-only Eastmoney feasibility audit; not used by production collection.

Production market-context collection now uses the THS adapter in
ashare.collectors.market_context_ths. This module remains only for historical
troubleshooting and must not be treated as the active source configuration.
"""
from __future__ import annotations

import json
import os
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from ashare.storage.paths import diagnostics_root

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; AShareMarketScanner/1.0)",
    "Referer": "https://quote.eastmoney.com/",
}
INDEXES = {
    "sse_composite": "1.000001",
    "szse_component": "0.399001",
    "chinext": "0.399006",
    "star50": "1.000688",
    "csi300": "1.000300",
    "csi1000": "1.000852",
    "cn2000": "0.399303",
}


def get_json(url: str, attempts: int = 3, opener=None, sleep=time.sleep) -> dict:
    opener = opener or urllib.request.urlopen
    last_error = None
    for attempt in range(attempts):
        try:
            request = urllib.request.Request(url, headers=HEADERS)
            with opener(request, timeout=20) as response:
                raw = response.read().decode("utf-8")
            return json.loads(raw)
        except Exception as exc:
            last_error = repr(exc)
            if attempt + 1 < attempts:
                sleep(1.5 * (attempt + 1))
    raise RuntimeError(last_error)


def clist_url(fs: str, fields: str, pz: int = 1000) -> str:
    params = {
        "pn": "1", "pz": str(pz), "po": "1", "np": "1",
        "fltt": "2", "invt": "2", "fid": "f3",
        "fs": fs, "fields": fields,
    }
    return "https://push2.eastmoney.com/api/qt/clist/get?" + urllib.parse.urlencode(params, safe=",:+!")


def parse_sector_list(payload: dict) -> dict:
    data = payload.get("data") or {}
    rows = data.get("diff") or []
    if not rows:
        raise ValueError("No sector rows returned")
    return {
        "total": data.get("total"),
        "rows_returned": len(rows),
        "sample": [
            {"code": row.get("f12"), "name": row.get("f14"), "change_pct": row.get("f3")}
            for row in rows[:5]
        ],
        "sample_codes": [row.get("f12") for row in rows[:5] if row.get("f12")],
    }


def parse_members(payload: dict) -> dict:
    data = payload.get("data") or {}
    rows = data.get("diff") or []
    return {
        "total": data.get("total"), "rows_returned": len(rows),
        "sample": [{"code": row.get("f12"), "name": row.get("f14")} for row in rows[:5]],
    }


def history_url(secid: str, start: str, end: str) -> str:
    params = {
        "secid": secid, "klt": "101", "fqt": "0", "beg": start, "end": end,
        "fields1": "f1,f2,f3,f4,f5,f6",
        "fields2": "f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61",
    }
    return "https://push2his.eastmoney.com/api/qt/stock/kline/get?" + urllib.parse.urlencode(params)


def parse_history(payload: dict) -> dict:
    data = payload.get("data") or {}
    rows = data.get("klines") or []
    return {
        "code": data.get("code"), "name": data.get("name"),
        "rows_returned": len(rows),
        "first_row": rows[0] if rows else None,
        "last_row": rows[-1] if rows else None,
    }


def record_call(audit: dict, name: str, url: str, parser: Callable, fetch_json: Callable) -> dict:
    item = {"name": name, "url": url, "ok": False}
    try:
        item.update({"ok": True, "result": parser(fetch_json(url))})
    except Exception as exc:
        item["error"] = repr(exc)
    audit["checks"].append(item)
    return item


def run_source_audit(
    start: str,
    end: str,
    today: str,
    created_at_utc: str,
    fetch_json: Callable[[str], dict] = get_json,
) -> dict:
    audit = {
        "audit_date": today,
        "created_at_utc": created_at_utc,
        "period": {"start": start, "end": end},
        "purpose": "read_only_source_feasibility_audit_not_production_collection",
        "checks": [],
        "limitations": [
            "Current constituent endpoints do not establish historical point-in-time membership.",
            "Vendor capital-flow values are vendor-calculated estimates, not exchange-confirmed institutional flows.",
            "Endpoint availability in this test does not imply a service-level guarantee or redistribution license.",
        ],
    }

    fields = "f12,f14,f3,f104,f105,f128,f136"
    for kind, fs in (
        ("eastmoney_industry_list", "m:90+t:2+f:!50"),
        ("eastmoney_concept_list", "m:90+t:3+f:!50"),
    ):
        item = record_call(audit, kind, clist_url(fs, fields), parse_sector_list, fetch_json)
        if item["ok"]:
            for code in item["result"]["sample_codes"][:3]:
                member_fs = "b:" + code + "+f:!50"
                record_call(
                    audit, kind + "_current_members_" + code,
                    clist_url(member_fs, "f12,f13,f14,f2,f3"), parse_members, fetch_json,
                )
                record_call(
                    audit, kind + "_daily_history_" + code,
                    history_url("90." + code, start, end), parse_history, fetch_json,
                )

    for name, secid in INDEXES.items():
        record_call(audit, "index_daily_" + name, history_url(secid, start, end), parse_history, fetch_json)

    critical = [
        item for item in audit["checks"]
        if item["name"] in (
            "eastmoney_industry_list", "eastmoney_concept_list",
            "index_daily_sse_composite", "index_daily_szse_component",
        )
    ]
    audit["verdict"] = (
        "PASS_ENDPOINT_FEASIBILITY"
        if critical and all(item["ok"] for item in critical)
        else "NEEDS_REVIEW"
    )
    audit["successful_checks"] = sum(bool(item["ok"]) for item in audit["checks"])
    audit["failed_checks"] = sum(not item["ok"] for item in audit["checks"])
    return audit


def main() -> int:
    now = datetime.now().astimezone()
    start = os.getenv("AUDIT_START_DATE", "20260901")
    end = os.getenv("AUDIT_END_DATE", "20261201")
    audit = run_source_audit(
        start, end, now.strftime("%Y-%m-%d"), datetime.now(timezone.utc).isoformat()
    )
    target_dir = diagnostics_root() / "market-context-source-audit"
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / (audit["audit_date"] + ".json")
    path.write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({
        "verdict": audit["verdict"], "successful_checks": audit["successful_checks"],
        "failed_checks": audit["failed_checks"], "report": str(path),
    }, ensure_ascii=False))
    return 0 if audit["verdict"] == "PASS_ENDPOINT_FEASIBILITY" else 1


if __name__ == "__main__":
    raise SystemExit(main())
