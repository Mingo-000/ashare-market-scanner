#!/usr/bin/env python3
"""Fetch a full-board Eastmoney intraday quote snapshot; preserve daily history."""
import csv, json, os, re, sys, time
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import urlencode
import requests

BJ = timezone(timedelta(hours=8))
BOARD = os.getenv("BOARD", "").strip()
VALID = ("main_sh", "main_sz", "star", "chinext")
FS = {
    "main_sh": "m:1+t:2",
    "main_sz": "m:0+t:6",
    "star": "m:1+t:23",
    "chinext": "m:0+t:80",
}
if BOARD not in VALID:
    raise RuntimeError("BOARD must be one of: " + ", ".join(VALID))

BASE = "https://push2.eastmoney.com/api/qt/clist/get"
FIELDS = "f2,f3,f5,f6,f7,f8,f12,f14,f15,f16,f17,f18"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
    "Referer": "https://quote.eastmoney.com/",
}
SESSION = requests.Session()
SESSION.headers.update(HEADERS)

def number(v):
    if v is None or v == "" or v == "-":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None

def get_page(page, page_size=100):
    params = {
        "pn": page, "pz": page_size, "po": 1, "np": 1, "fid": "f3",
        "fs": FS[BOARD], "fields": FIELDS, "fltt": 2, "invt": 2,
        "ut": "bd1d9ddb04089700cf9c27f6f7426281",
    }
    last = None
    for attempt in range(1, 4):
        try:
            r = SESSION.get(BASE, params=params, timeout=(10, 25))
            r.raise_for_status()
            payload = r.json()
            data = payload.get("data")
            if not isinstance(data, dict) or not isinstance(data.get("diff"), (list, dict)):
                raise RuntimeError("Unexpected API response shape: " + str(payload)[:300])
            diff = data["diff"]
            if isinstance(diff, dict):
                diff = list(diff.values())
            total = int(data.get("total") or 0)
            return total, diff
        except Exception as e:
            last = repr(e)
            if attempt < 3:
                time.sleep(attempt * 2)
    raise RuntimeError("Eastmoney page " + str(page) + " failed after retries: " + str(last))

def main():
    started = datetime.now(BJ)
    date = started.strftime("%Y-%m-%d")
    report = {
        "board": BOARD, "source": "Eastmoney public push2 clist/get",
        "started_at_beijing": started.isoformat(), "snapshot_date": date,
        "verdict": "FAILED", "universe_total": 0, "received": 0,
        "saved": 0, "filtered_st": 0, "invalid_quote_rows": 0,
        "pages": 0, "fatal_error": None,
    }
    try:
        total, first = get_page(1)
        report["universe_total"] = total
        raw = list(first)
        pages = (total + 99) // 100
        for p in range(2, pages + 1):
            _, batch = get_page(p)
            raw.extend(batch)
            report["pages"] = p
            time.sleep(0.25)
        report["pages"] = max(1, pages)
        report["received"] = len(raw)
        if total <= 0 or len(raw) != total:
            raise RuntimeError("Universe pagination mismatch: expected %s, received %s" % (total, len(raw)))

        seen = set()
        rows = []
        invalid = 0
        filtered_st = 0
        for item in raw:
            code = str(item.get("f12") or "").strip()
            name = str(item.get("f14") or "").strip()
            if not code or not name or code in seen:
                invalid += 1
                continue
            seen.add(code)
            if "ST" in name.upper() or "退" in name:
                filtered_st += 1
                continue
            vals = {k: number(item.get(k)) for k in ("f2","f3","f5","f6","f7","f8","f15","f16","f17","f18")}
            # A '-' quote is normal for suspended securities; preserve the row
            # but mark it explicitly rather than inventing a price or volume.
            price = vals["f2"]
            if price is None:
                status = "NO_QUOTE_OR_SUSPENDED"
            elif vals["f17"] is None or vals["f18"] is None:
                invalid += 1
                continue
            else:
                status = "QUOTED"
            rows.append({
                "snapshot_date": date, "snapshot_time_beijing": started.strftime("%H:%M:%S"),
                "board": BOARD, "code": code, "name": name, "quote_status": status,
                "last": vals["f2"], "pct_change": vals["f3"], "volume_lot": vals["f5"],
                "amount_yuan": vals["f6"], "amplitude_pct": vals["f7"],
                "turnover_pct": vals["f8"], "high": vals["f15"], "low": vals["f16"],
                "open": vals["f17"], "prev_close": vals["f18"],
            })
        outdir = Path("data/boards") / BOARD / "intraday"
        outdir.mkdir(parents=True, exist_ok=True)
        outfile = outdir / (date + "_1430.csv")
        header = ["snapshot_date","snapshot_time_beijing","board","code","name","quote_status",
                  "last","pct_change","volume_lot","amount_yuan","amplitude_pct","turnover_pct",
                  "high","low","open","prev_close"]
        with outfile.open("w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=header)
            w.writeheader()
            w.writerows(sorted(rows, key=lambda x: x["code"]))
        report.update({
            "saved": len(rows), "filtered_st": filtered_st, "invalid_quote_rows": invalid,
            "file": str(outfile), "verdict": "PASS_SNAPSHOT" if len(rows) > 0 and invalid == 0 else "NEEDS_REVIEW",
            "note": "This is a point-in-time quote snapshot, not a completed daily candle. It is not yet an A/B strategy scan result."
        })
    except Exception as e:
        report["fatal_error"] = repr(e)
    report["finished_at_beijing"] = datetime.now(BJ).isoformat()
    Path("output").mkdir(exist_ok=True)
    Path("output").joinpath(BOARD + "_intraday_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
    if report["verdict"] != "PASS_SNAPSHOT":
        sys.exit(1)

if __name__ == "__main__":
    main()
