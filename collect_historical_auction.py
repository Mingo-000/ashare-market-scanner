#!/usr/bin/env python3
"""Opt-in historical main-board auction snapshots.

Uses AshareAPI's paid stock-history auction endpoint only when explicitly enabled.
The endpoint exposes auction price and cumulative volume snapshots; it does not
expose unmatched-order volume, so those fields are intentionally left unavailable.
"""
import csv
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
CANDIDATES = ROOT / "output" / "hybrid_55day_v2" / "hybrid_daily_v2_candidates.csv"
DATA_DIR = ROOT / "data" / "auction_history"
OUT = DATA_DIR / "historical_main_board_auction.csv"
AUDIT_DIR = ROOT / "output" / "auction_history"
AUDIT_DIR.mkdir(parents=True, exist_ok=True)
DATA_DIR.mkdir(parents=True, exist_ok=True)
MINUTES = ("09:20", "09:21", "09:22", "09:23", "09:24")
FIELDS = [
    "signal_date", "auction_date", "board", "code", "name", "pattern_A", "pattern_B",
    "signal_close", "snapshot_source", "source_time_0920", "price_0920", "cum_volume_0920",
    "source_time_0921", "price_0921", "cum_volume_0921",
    "source_time_0922", "price_0922", "cum_volume_0922",
    "source_time_0923", "price_0923", "cum_volume_0923",
    "source_time_0924", "price_0924", "cum_volume_0924",
    "final_open_price_0925", "final_cum_volume_0925",
    "unmatched_order_volume", "unmatched_order_volume_available",
    "raw_snapshot_count", "status", "error"
]


def read_csv(path):
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def api_fetch(code, day, api_key):
    query = urlencode({"code": code, "mode": "stock-history", "date": day})
    url = "https://api.ashareapi.com/v1/auction?" + query
    req = Request(url, headers={
        "Authorization": "Bearer " + api_key,
        "Accept": "application/json",
        "User-Agent": "ashare-market-scanner/1.0"
    })
    with urlopen(req, timeout=30) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if not payload.get("ok", False):
        raise RuntimeError("auction API returned ok=false: " + str(payload.get("error", payload.get("message", "unknown"))))
    rows = payload.get("data") or []
    if not isinstance(rows, list):
        raise RuntimeError("unexpected auction data shape")
    meta = payload.get("meta") or {}
    return rows, meta


def collect_one(item, api_key):
    code = ("sh" if item["board"] == "main_sh" else "sz") + item["bare_code"]
    last_error = ""
    for attempt in range(3):
        try:
            rows, meta = api_fetch(code, item["auction_date"], api_key)
            rows = sorted(rows, key=lambda x: str(x.get("time", "")))
            result = {
                "signal_date": item["signal_date"], "auction_date": item["auction_date"],
                "board": item["board"], "code": item["bare_code"], "name": item["name"],
                "pattern_A": item["pattern_A"], "pattern_B": item["pattern_B"],
                "signal_close": item["signal_close"], "snapshot_source": "AshareAPI stock-history",
                "final_open_price_0925": meta.get("open_px", ""),
                "final_cum_volume_0925": "", "unmatched_order_volume": "",
                "unmatched_order_volume_available": "false",
                "raw_snapshot_count": len(rows), "status": "PARTIAL", "error": ""
            }
            for minute in MINUTES:
                exact = [r for r in rows if str(r.get("time", "")).startswith(minute)]
                selected = exact[-1] if exact else {}
                suffix = minute.replace(":", "")
                result["source_time_" + suffix] = selected.get("time", "")
                result["price_" + suffix] = selected.get("price", "")
                result["cum_volume_" + suffix] = selected.get("volume", "")
            final_rows = [r for r in rows if str(r.get("time", "")).startswith("09:25")]
            if final_rows:
                result["final_cum_volume_0925"] = final_rows[-1].get("volume", "")
            available = all(result.get("price_" + m.replace(":", "")) not in ("", None) for m in MINUTES)
            result["status"] = "PASS_PRICE_VOLUME_SNAPSHOTS" if available and result["final_open_price_0925"] not in ("", None) else "PARTIAL"
            return result
        except Exception as exc:
            last_error = repr(exc)
            if attempt < 2:
                time.sleep(1.0 * (attempt + 1))
    return {
        "signal_date": item["signal_date"], "auction_date": item["auction_date"],
        "board": item["board"], "code": item["bare_code"], "name": item["name"],
        "pattern_A": item["pattern_A"], "pattern_B": item["pattern_B"],
        "signal_close": item["signal_close"], "snapshot_source": "AshareAPI stock-history",
        "unmatched_order_volume_available": "false", "raw_snapshot_count": 0,
        "status": "FAILED", "error": last_error
    }


def main():
    enabled = os.getenv("ENABLE_PAID_AUCTION_API", "false").lower() == "true"
    api_key = os.getenv("ASHAREAPI_API_KEY", "").strip()
    audit = {
        "source": "AshareAPI /v1/auction mode=stock-history",
        "period": ["2026-06-01", "2026-12-02"],
        "enabled": enabled,
        "unmatched_order_volume_available": False,
        "notes": [
            "09:20-09:24 are sampled from the last source row tagged within each minute.",
            "The endpoint returns price and cumulative auction volume, not unmatched-order volume.",
            "No virtual unmatched amount is relabeled as actual cash inflow."
        ]
    }
    if not enabled:
        audit.update({"status": "SKIPPED_OPT_IN_REQUIRED", "reason": "Paid historical auction API is disabled by default."})
        (AUDIT_DIR / "historical_auction_audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(audit, ensure_ascii=False), flush=True)
        return
    if not api_key:
        audit.update({"status": "BLOCKED_MISSING_API_KEY", "reason": "Set GitHub Secret ASHAREAPI_API_KEY before enabling paid collection."})
        (AUDIT_DIR / "historical_auction_audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(audit, ensure_ascii=False), flush=True)
        return
    if not CANDIDATES.exists():
        raise RuntimeError("Missing six-month replay candidate file: " + str(CANDIDATES))

    daily_files = sorted((ROOT / "data" / "boards" / "main_sh" / "daily").glob("*.csv"))
    dates = [p.stem for p in daily_files]
    next_date = {dates[i]: dates[i + 1] for i in range(len(dates) - 1)}
    existing = read_csv(OUT)
    done = {(r.get("code"), r.get("auction_date")) for r in existing
            if r.get("status") == "PASS_PRICE_VOLUME_SNAPSHOTS"}
    pool = {}
    for row in read_csv(CANDIDATES):
        board = row.get("board", "")
        is_limit = str(row.get("limit_up_close", "")).strip().lower() in ("true", "1", "yes")
        if board not in ("main_sh", "main_sz") or not is_limit:
            continue
        signal_date = row.get("signal_date", "")
        auction_date = next_date.get(signal_date)
        if not auction_date:
            continue
        bare = str(row.get("code", "")).split(".")[-1]
        if not bare.isdigit():
            continue
        key = (bare, auction_date)
        pool[key] = {
            "signal_date": signal_date, "auction_date": auction_date, "board": board,
            "bare_code": bare, "name": row.get("name", ""),
            "pattern_A": row.get("pattern_A", ""), "pattern_B": row.get("pattern_B", ""),
            "signal_close": row.get("signal_close", "")
        }
    todo = [v for k, v in sorted(pool.items()) if k not in done]
    results = []
    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = [executor.submit(collect_one, item, api_key) for item in todo]
        for i, future in enumerate(as_completed(futures), 1):
            results.append(future.result())
            if i % 25 == 0:
                print("Auction historical progress %d/%d" % (i, len(todo)), flush=True)
    merged = {(r.get("code"), r.get("auction_date")): r for r in existing}
    for row in results:
        merged[(row.get("code"), row.get("auction_date"))] = row
    combined = list(merged.values())
    write_csv(OUT, combined)
    counts = {}
    for row in results:
        counts[row.get("status", "UNKNOWN")] = counts.get(row.get("status", "UNKNOWN"), 0) + 1
    complete = {(r.get("code"), r.get("auction_date")) for r in combined
                if r.get("status") == "PASS_PRICE_VOLUME_SNAPSHOTS"}
    audit.update({
        "status": "PASS" if set(pool.keys()).issubset(complete) else ("NO_ELIGIBLE_EVENTS" if not pool else "PARTIAL"),
        "candidate_pool": len(pool), "already_collected": len(done),
        "requested_this_run": len(todo), "collected_this_run": len(results),
        "complete_records": len(complete), "status_counts": counts,
        "output": str(OUT.relative_to(ROOT)), "unmatched_order_volume_available": False
    })
    (AUDIT_DIR / "historical_auction_audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(audit, ensure_ascii=False), flush=True)
    if audit["status"] != "PASS":
        raise SystemExit("Historical auction snapshots are incomplete; see audit.")


if __name__ == "__main__":
    main()
