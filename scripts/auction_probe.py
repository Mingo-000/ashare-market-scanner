#!/usr/bin/env python3
import argparse, csv, json, time
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
import akshare as ak
import pandas as pd
import requests

SAMPLES = ["600410", "002197", "002261", "000158", "002281"]
EXPECTED_TIMES = [f"09:{m:02d}:00" for m in range(15, 26)]

def read_day(path):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return {r["code"].split(".")[-1]: r for r in csv.DictReader(f)}

def verify_pool(data_root, signal_date):
    prior_date = "2026-12-01"
    rows = {}
    for board in ("main_sh", "main_sz"):
        prev = read_day(data_root / board / "daily" / f"{prior_date}.csv")
        cur = read_day(data_root / board / "daily" / f"{signal_date}.csv")
        for code in SAMPLES:
            if code not in cur:
                continue
            if code not in prev:
                raise RuntimeError(f"Previous-day close missing for {code}")
            pclose = Decimal(prev[code]["close"])
            expected = (pclose * Decimal("1.10")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            close = Decimal(cur[code]["close"])
            name = cur[code]["name"]
            if "ST" in name.upper() or close != expected:
                raise RuntimeError(f"Sample failed limit-up verification: {code} {name}, prev={pclose}, close={close}, expected={expected}")
            rows[code] = {"code": code, "name": name, "board": board, "signal_date": signal_date,
                          "previous_close": str(pclose), "limit_up_price": str(expected),
                          "signal_close": str(close), "pool_check": "PASS"}
    missing = sorted(set(SAMPLES) - set(rows))
    if missing:
        raise RuntimeError("Samples absent from A-layer main-board CSV: " + ",".join(missing))
    return rows

def cv(v):
    if pd.isna(v): return ""
    if hasattr(v, "isoformat"): return v.isoformat()
    return str(v)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--signal-date", default="2026-12-02")
    ap.add_argument("--auction-date", default="2026-12-03")
    ap.add_argument("--data-root", default="data_ro/data/boards")
    a = ap.parse_args()
    out = Path("output/auction_probe") / a.auction_date
    out.mkdir(parents=True, exist_ok=True)
    pool = verify_pool(Path(a.data_root), a.signal_date)
    (out / "verified_sample_pool.json").write_text(json.dumps(list(pool.values()), ensure_ascii=False, indent=2), encoding="utf-8")

    ak_rows, em_rows = [], []
    audit = {"signal_date": a.signal_date, "auction_date": a.auction_date,
             "stock_pool": list(pool.values()), "sources": {},
             "expected_minutes_0915_0925": EXPECTED_TIMES,
             "notes": ["AKShare pre-minute endpoint is documented as current-trading-day only.",
                       "Eastmoney trends2/get minute trends are filtered to 09:15-09:25 only; regular 09:30-15:00 rows are not auction data.",
                       "09:15-09:25 source-reported rows are virtual auction snapshots; volume/amount are not assumed to be actual matched trades.",
                       "09:25 final matched result is evaluated separately from minute snapshots."]}
    for code, stock in pool.items():
        item = {"code": code, "name": stock["name"], "board": stock["board"]}
        try:
            df = ak.stock_zh_a_hist_pre_min_em(symbol=code, start_time="09:15:00", end_time="09:26:00")
            if df is None or df.empty: raise RuntimeError("AKShare returned empty dataframe")
            records = []
            for row in df.to_dict("records"):
                rec = {k: cv(v) for k, v in row.items()}
                rec.update({"code": code, "name": stock["name"], "source": "AKShare/Eastmoney pre_min"})
                records.append(rec)
            pd.DataFrame(records).to_csv(out / f"akshare_raw_{code}.csv", index=False, encoding="utf-8-sig")
            day_rows = [r for r in records if str(r.get("时间", "")).startswith(a.auction_date)]
            auc = [r for r in day_rows if str(r.get("时间", ""))[-8:] in EXPECTED_TIMES]
            ak_rows.extend(auc)
            observed = [str(r.get("时间", ""))[-8:] for r in auc]
            missing = [t for t in EXPECTED_TIMES if t not in observed]
            final = next((r for r in auc if str(r.get("时间", "")).endswith("09:25:00")), {})
            item.update({"akshare_status": "PASS" if not missing else "PARTIAL",
                         "akshare_rows_0915_0925": len(auc), "akshare_missing_minutes": missing,
                         "akshare_0925_row": final, "akshare_returned_rows_total": len(records)})
        except Exception as e:
            item.update({"akshare_status": "ERROR", "akshare_error": repr(e)})
        time.sleep(0.3)
        try:
            secid = ("1." if stock["board"] == "main_sh" else "0.") + code
            params = {"secid": secid, "ndays": "1", "iscr": "0", "iscca": "0",
                      "fields1": "f1,f2,f3,f4,f5,f6,f7,f8,f9,f10,f11,f12,f13",
                      "fields2": "f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61"}
            resp = requests.get("https://push2.eastmoney.com/api/qt/stock/trends2/get", params=params,
                                headers={"User-Agent": "Mozilla/5.0"}, timeout=20)
            resp.raise_for_status()
            payload = resp.json()
            (out / f"eastmoney_trends_{code}.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            trends = (payload.get("data") or {}).get("trends") or []
            matched = [line for line in trends if str(line).startswith(a.auction_date) and len(str(line).split(",")) > 1 and "09:15" <= str(line).split(",")[0][-5:] <= "09:25"]
            em_rows.extend([{"code": code, "name": stock["name"], "board": stock["board"],
                             "source": "Eastmoney trends2/get", "raw_trend": line} for line in matched])
            item.update({"eastmoney_status": "PASS" if matched else "NO_MATCHING_DATE_ROWS",
                         "eastmoney_trend_rows_total": len(trends), "eastmoney_auction_rows": len(matched),
                         "eastmoney_first_auction_row": matched[0] if matched else "",
                         "eastmoney_last_auction_row": matched[-1] if matched else ""})
        except Exception as e:
            item.update({"eastmoney_status": "ERROR", "eastmoney_error": repr(e)})
        audit["sources"][code] = item
        print(json.dumps(item, ensure_ascii=False), flush=True)
        time.sleep(0.3)

    pd.DataFrame(ak_rows).to_csv(out / "akshare_auction_0915_0925.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(em_rows).to_csv(out / "eastmoney_auction_raw_rows.csv", index=False, encoding="utf-8-sig")
    audit["akshare_complete_stocks"] = sum(v.get("akshare_status") == "PASS" for v in audit["sources"].values())
    audit["akshare_partial_or_failed"] = len(pool) - audit["akshare_complete_stocks"]
    audit["eastmoney_stocks_with_auction_rows"] = sum(v.get("eastmoney_auction_rows", 0) > 0 for v in audit["sources"].values())
    audit["status"] = "PASS" if audit["akshare_complete_stocks"] == len(pool) else "PARTIAL_OR_SOURCE_LIMITATION"
    (out / "auction_probe_audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(audit, ensure_ascii=False, indent=2), flush=True)
    if audit["akshare_complete_stocks"] == 0 and audit["eastmoney_stocks_with_auction_rows"] == 0:
        raise SystemExit("Both public sources returned no usable auction rows; inspect audit/artifacts.")

if __name__ == "__main__":
    main()

# PR synchronization trigger after isolated runner registration.
