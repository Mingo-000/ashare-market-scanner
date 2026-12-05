#!/usr/bin/env python3
"""Fetch a full-board Eastmoney intraday quote snapshot; preserve daily history."""
import csv, json, os, re, sys, time
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import urlencode
import requests

from ashare.storage.paths import data_root, results_root

BJ = timezone(timedelta(hours=8))
BOARD = ""
SNAPSHOT_LABEL = "1430"
VALID = ("main_sh", "main_sz", "star", "chinext")
FS = {
    "main_sh": "m:1+t:2",
    "main_sz": "m:0+t:6",
    "star": "m:1+t:23",
    "chinext": "m:0+t:80",
}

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
            t0 = time.perf_counter()
            r = SESSION.get(BASE, params=params, timeout=(10, 25))
            elapsed = time.perf_counter() - t0
            r.raise_for_status()
            payload = r.json()
            data = payload.get("data")
            if not isinstance(data, dict) or not isinstance(data.get("diff"), (list, dict)):
                raise RuntimeError("Unexpected API response shape: " + str(payload)[:300])
            diff = data["diff"]
            if isinstance(diff, dict):
                diff = list(diff.values())
            total = int(data.get("total") or 0)
            return total, diff, elapsed
        except Exception as e:
            last = repr(e)
            if attempt < 3:
                time.sleep(attempt * 2)
    raise RuntimeError("Eastmoney page " + str(page) + " failed after retries: " + str(last))

def main(board_name=None, snapshot_label=None):
    global BOARD, SNAPSHOT_LABEL
    BOARD = (board_name or os.getenv("BOARD", "")).strip()
    SNAPSHOT_LABEL = (snapshot_label or os.getenv("SNAPSHOT_LABEL", "1430")).strip()
    if BOARD not in VALID:
        raise RuntimeError("BOARD must be one of: " + ", ".join(VALID))
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", SNAPSHOT_LABEL):
        raise RuntimeError("SNAPSHOT_LABEL may contain only letters, numbers, _ and -")
    started = datetime.now(BJ)
    wall_start = time.perf_counter()
    date = started.strftime("%Y-%m-%d")
    report = {
        "board": BOARD, "source": "Eastmoney public push2 clist/get",
        "started_at_beijing": started.isoformat(), "snapshot_date": date,
        "snapshot_label": SNAPSHOT_LABEL, "verdict": "FAILED",
        "universe_total": 0, "received": 0, "saved": 0,
        "filtered_st": 0, "invalid_quote_rows": 0, "pages": 0,
        "first_page_seconds": None, "pagination_seconds": None,
        "total_fetch_and_process_seconds": None, "fatal_error": None,
    }
    try:
        fetch_start = time.perf_counter()
        total, first, first_page_seconds = get_page(1)
        report["first_page_seconds"] = round(first_page_seconds, 3)
        report["universe_total"] = total
        raw = list(first)
        pages = (total + 99) // 100
        for p in range(2, pages + 1):
            _, batch, _ = get_page(p)
            raw.extend(batch)
            report["pages"] = p
            time.sleep(0.25)
        report["pagination_seconds"] = round(time.perf_counter() - fetch_start, 3)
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
                "snapshot_label": SNAPSHOT_LABEL, "board": BOARD, "code": code,
                "name": name, "quote_status": status, "last": vals["f2"],
                "pct_change": vals["f3"], "volume_lot": vals["f5"],
                "amount_yuan": vals["f6"], "amplitude_pct": vals["f7"],
                "turnover_pct": vals["f8"], "high": vals["f15"], "low": vals["f16"],
                "open": vals["f17"], "prev_close": vals["f18"],
            })
        outdir = data_root() / "boards" / BOARD / "intraday"
        outdir.mkdir(parents=True, exist_ok=True)
        outfile = outdir / (date + "_" + SNAPSHOT_LABEL + ".csv")
        header = ["snapshot_date","snapshot_time_beijing","snapshot_label","board","code","name","quote_status",
                  "last","pct_change","volume_lot","amount_yuan","amplitude_pct","turnover_pct",
                  "high","low","open","prev_close"]
        with outfile.open("w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=header)
            w.writeheader()
            w.writerows(sorted(rows, key=lambda x: x["code"]))
        report.update({
            "saved": len(rows), "filtered_st": filtered_st, "invalid_quote_rows": invalid,
            "file": str(outfile),
            "verdict": "PASS_SNAPSHOT" if len(rows) > 0 and invalid == 0 else "NEEDS_REVIEW",
            "note": "Point-in-time quote snapshot only; NOT a 14:30-14:35 five-minute candle or a completed daily candle, and not an A/B strategy scan result."
        })
    except Exception as e:
        report["fatal_error"] = repr(e)
    report["finished_at_beijing"] = datetime.now(BJ).isoformat()
    report["total_fetch_and_process_seconds"] = round(time.perf_counter() - wall_start, 3)
    report_path = results_root("intraday-snapshot") / (BOARD + "_intraday_report_" + SNAPSHOT_LABEL + ".json")
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
    if report["verdict"] != "PASS_SNAPSHOT":
        sys.exit(1)

if __name__ == "__main__":
    main()
