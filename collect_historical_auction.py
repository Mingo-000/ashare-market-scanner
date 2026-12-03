#!/usr/bin/env python3
"""Opt-in historical next-day auction snapshots for main-board A/B limit-up events.

Provider: Meoz daily_auc_detail + daily_auc. API calls are disabled by default.
Unmatched quantity is stored as volume with its direction; it is never described
as actual cash inflow.
"""
import csv
import json
import os
import time
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
CANDIDATES = ROOT / "output" / "hybrid_55day_v2" / "hybrid_daily_v2_candidates.csv"
DATA_DIR = ROOT / "data" / "auction_history"
OUT = DATA_DIR / "historical_main_board_auction.csv"
AUDIT_DIR = ROOT / "output" / "auction_history"
AUDIT_DIR.mkdir(parents=True, exist_ok=True)
DATA_DIR.mkdir(parents=True, exist_ok=True)

MINUTES = ("0920", "0921", "0922", "0923", "0924")
DETAIL_FIELDS = (
    "tradedate,symbol,time,m_price,auc_pct_chg,auc_vol,auc_amt,um_vol,um_side,"
    "auc_turnover_rate,auc_turnover,auc_to_pre_vol_pct"
)
FINAL_FIELDS = (
    "tradedate,symbol,name,m_price,auc_pct_chg,open_bid_pct,auc_amt,auc_vol,"
    "auc_vol_ratio,auc_to_pre_vol_pct,auc_to_pre_auc_vol_ratio,um_vol,"
    "auc_turnover_rate,auc_turnover"
)
FIELDS = [
    "signal_date", "auction_date", "board", "code", "name", "pattern_A",
    "pattern_B", "signal_close", "source"
]
for minute in MINUTES:
    suffix = minute[0:2] + minute[2:4]
    FIELDS += [
        "time_" + suffix, "match_price_" + suffix, "change_pct_" + suffix,
        "matched_volume_lots_" + suffix, "matched_amount_yuan_" + suffix,
        "unmatched_volume_lots_" + suffix, "unmatched_side_" + suffix,
        "auction_turnover_pct_" + suffix, "auction_to_prevday_volume_pct_" + suffix
    ]
FIELDS += [
    "final_open_price_0925", "final_auction_volume_lots_0925",
    "final_auction_amount_yuan_0925", "final_unmatched_volume_lots_0925",
    "final_open_bid_pct", "final_auction_turnover_pct",
    "final_auction_to_prevday_volume_pct", "status", "error"
]

NODES = {
    "main_sh": "https://sh.meoz.cn:6688/api",
    "main_sz": "https://sz.meoz.cn:6688/api"
}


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


def decode_items(payload):
    if payload.get("code") != 200:
        raise RuntimeError("Meoz API code=%s message=%s" % (payload.get("code"), payload.get("message")))
    data = payload.get("data") or {}
    fields = data.get("fields") or []
    items = data.get("items") or []
    return [dict(zip(fields, item)) for item in items]


def api_call(board, body, api_key):
    body = dict(body)
    body["apikey"] = api_key
    last_error = ""
    attempts = 0
    for attempt in range(3):
        attempts += 1
        try:
            req = Request(
                NODES[board],
                data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                headers={"Content-Type": "application/json", "Accept": "application/json"},
                method="POST"
            )
            with urlopen(req, timeout=35) as response:
                payload = json.loads(response.read().decode("utf-8"))
            return decode_items(payload), attempts
        except Exception as exc:
            last_error = repr(exc)
            if attempt < 2:
                time.sleep(1.0 * (attempt + 1))
    error = RuntimeError(last_error)
    error.api_attempts = attempts
    raise error


def collect_date_board(day, board, candidates, api_key):
    symbols = sorted({x["bare_code"] for x in candidates})
    snapshots = {code: {} for code in symbols}
    errors = []
    request_count = 0
    for minute in MINUTES:
        body = {
            "apiname": "daily_auc_detail",
            "fields": DETAIL_FIELDS,
            "params": {
                "side": "after", "limit": 6000, "trademin": minute,
                "tradedate": day.replace("-", ""), "symbols": symbols
            }
        }
        try:
            rows, calls = api_call(board, body, api_key)
            request_count += calls
            for row in rows:
                code = str(row.get("symbol", "")).zfill(6)
                if code in snapshots:
                    snapshots[code][minute] = row
        except Exception as exc:
            request_count += getattr(exc, "api_attempts", 0)
            errors.append({"date": day, "board": board, "minute": minute, "error": repr(exc)})
        time.sleep(0.15)

    final_map = {}
    try:
        body = {
            "apiname": "daily_auc",
            "fields": FINAL_FIELDS,
            "params": {"tradedate": day.replace("-", ""), "symbols": symbols}
        }
        final_rows, calls = api_call(board, body, api_key)
        request_count += calls
        final_map = {str(r.get("symbol", "")).zfill(6): r for r in final_rows}
    except Exception as exc:
        request_count += getattr(exc, "api_attempts", 0)
        errors.append({"date": day, "board": board, "minute": "0925_final", "error": repr(exc)})

    results = []
    for item in candidates:
        code = item["bare_code"]
        final = final_map.get(code, {})
        result = {
            "signal_date": item["signal_date"], "auction_date": day,
            "board": board, "code": code, "name": item["name"],
            "pattern_A": item["pattern_A"], "pattern_B": item["pattern_B"],
            "signal_close": item["signal_close"], "source": "Meoz daily_auc_detail + daily_auc",
            "final_open_price_0925": final.get("m_price", ""),
            "final_auction_volume_lots_0925": final.get("auc_vol", ""),
            "final_auction_amount_yuan_0925": final.get("auc_amt", ""),
            "final_unmatched_volume_lots_0925": final.get("um_vol", ""),
            "final_open_bid_pct": final.get("open_bid_pct", ""),
            "final_auction_turnover_pct": final.get("auc_turnover_rate", ""),
            "final_auction_to_prevday_volume_pct": final.get("auc_to_pre_vol_pct", "")
        }
        minute_complete = True
        for minute in MINUTES:
            suffix = minute
            row = snapshots.get(code, {}).get(minute, {})
            if not row:
                minute_complete = False
            result["time_" + suffix] = row.get("time", "")
            result["match_price_" + suffix] = row.get("m_price", "")
            result["change_pct_" + suffix] = row.get("auc_pct_chg", "")
            result["matched_volume_lots_" + suffix] = row.get("auc_vol", "")
            result["matched_amount_yuan_" + suffix] = row.get("auc_amt", "")
            result["unmatched_volume_lots_" + suffix] = row.get("um_vol", "")
            result["unmatched_side_" + suffix] = row.get("um_side", "")
            result["auction_turnover_pct_" + suffix] = row.get("auc_turnover_rate", "")
            result["auction_to_prevday_volume_pct_" + suffix] = row.get("auc_to_pre_vol_pct", "")
        final_complete = bool(final) and final.get("m_price") not in ("", None)
        result["status"] = "PASS" if minute_complete and final_complete else "PARTIAL"
        result["error"] = ""
        results.append(result)
    return results, errors, request_count


def main():
    enabled = os.getenv("ENABLE_PAID_AUCTION_API", "false").lower() == "true"
    api_key = os.getenv("MEOZ_API_KEY", "").strip()
    audit = {
        "provider": "Meoz daily_auc_detail + daily_auc",
        "period": ["2026-06-01", "2026-12-02"],
        "enabled": enabled,
        "snapshot_times": ["09:20", "09:21", "09:22", "09:23", "09:24"],
        "final_time": "09:25",
        "unmatched_quantity_unit": "lots",
        "unmatched_quantity_is_cash_inflow": False,
        "notes": [
            "The five pre-open snapshots include matched price/volume and unmatched volume/direction.",
            "09:25 final price, volume and amount are stored separately from pre-open virtual matching snapshots.",
            "Only main-board A/B signal-day limit-up stocks are included.",
            "Historical membership mapping is not inferred from today's sector constituents."
        ]
    }
    if not enabled:
        audit.update({"status": "SKIPPED_OPT_IN_REQUIRED", "reason": "Paid historical auction API is disabled by default."})
        (AUDIT_DIR / "historical_auction_audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(audit, ensure_ascii=False), flush=True)
        return
    if not api_key:
        audit.update({"status": "BLOCKED_MISSING_API_KEY", "reason": "Set GitHub Secret MEOZ_API_KEY before enabling paid collection."})
        (AUDIT_DIR / "historical_auction_audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(audit, ensure_ascii=False), flush=True)
        return
    if not CANDIDATES.exists():
        raise RuntimeError("Missing six-month replay candidate file: " + str(CANDIDATES))

    daily_files = sorted((ROOT / "data" / "boards" / "main_sh" / "daily").glob("*.csv"))
    dates = [p.stem for p in daily_files]
    next_date = {dates[i]: dates[i + 1] for i in range(len(dates) - 1)}
    existing = read_csv(OUT)
    complete = {(r.get("code"), r.get("auction_date")) for r in existing if r.get("status") == "PASS"}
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
        bare = str(row.get("code", "")).split(".")[-1].zfill(6)
        if not bare.isdigit():
            continue
        pool[(bare, auction_date)] = {
            "signal_date": signal_date, "auction_date": auction_date, "board": board,
            "bare_code": bare, "name": row.get("name", ""),
            "pattern_A": row.get("pattern_A", ""), "pattern_B": row.get("pattern_B", ""),
            "signal_close": row.get("signal_close", "")
        }

    groups = {}
    for item in pool.values():
        groups.setdefault((item["auction_date"], item["board"]), []).append(item)
    todo = [(day, board, items) for (day, board), items in sorted(groups.items())
            if any((x["bare_code"], day) not in complete for x in items)]
    new_rows = []
    all_errors = []
    request_count = 0
    for day, board, items in todo:
        pending = [x for x in items if (x["bare_code"], day) not in complete]
        rows, errors, calls = collect_date_board(day, board, pending, api_key)
        new_rows.extend(rows)
        all_errors.extend(errors)
        request_count += calls
        print("Auction progress %s %s: %d/%d" % (day, board, len(rows), len(pending)), flush=True)

    merged = {(r.get("code"), r.get("auction_date")): r for r in existing}
    for row in new_rows:
        merged[(row.get("code"), row.get("auction_date"))] = row
    combined = list(merged.values())
    write_csv(OUT, combined)
    complete_after = {(r.get("code"), r.get("auction_date")) for r in combined if r.get("status") == "PASS"}
    audit.update({
        "status": "PASS" if set(pool.keys()).issubset(complete_after) else ("NO_ELIGIBLE_EVENTS" if not pool else "PARTIAL"),
        "candidate_pool": len(pool), "already_complete": len(complete),
        "groups_requested": len(todo), "new_records": len(new_rows),
        "api_requests": request_count, "complete_records": len(complete_after),
        "incomplete_records": len(pool) - len(set(pool.keys()).intersection(complete_after)),
        "errors": all_errors[:100], "output": str(OUT.relative_to(ROOT))
    })
    (AUDIT_DIR / "historical_auction_audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(audit, ensure_ascii=False), flush=True)
    if audit["status"] not in ("PASS", "NO_ELIGIBLE_EVENTS"):
        raise SystemExit("Historical auction snapshots are incomplete; see audit.")


if __name__ == "__main__":
    main()
