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

def verify_pool(data_root, signal_date, prior_date, pool_mode):
    rows = {}
    for board in ("main_sh", "main_sz"):
        prev = read_day(data_root / board / "daily" / f"{prior_date}.csv")
        cur = read_day(data_root / board / "daily" / f"{signal_date}.csv")
        candidates = SAMPLES if pool_mode == "samples" else sorted(cur)
        for code in candidates:
            if code not in cur or code not in prev:
                continue
            name = cur[code]["name"]
            if "ST" in name.upper() or "退" in name:
                continue
            pclose = Decimal(prev[code]["close"])
            expected = (pclose * Decimal("1.10")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            close = Decimal(cur[code]["close"])
            if close == expected:
                rows[code] = {"code": code, "name": name, "board": board, "signal_date": signal_date,
                              "previous_close": str(pclose), "limit_up_price": str(expected),
                              "signal_close": str(close), "pool_check": "PASS"}
    if pool_mode == "samples":
        missing = sorted(set(SAMPLES) - set(rows))
        if missing:
            raise RuntimeError("Samples absent from A-layer main-board limit-up pool: " + ",".join(missing))
    if not rows:
        raise RuntimeError(f"No eligible main-board limit-up stocks found for {signal_date}")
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
    ap.add_argument("--prior-date", default="2026-12-01")
    ap.add_argument("--pool-mode", choices=("samples", "full"), default="samples")
    a = ap.parse_args()
    out = Path("output/auction_probe") / a.auction_date
    out.mkdir(parents=True, exist_ok=True)
    pool = verify_pool(Path(a.data_root), a.signal_date, a.prior_date, a.pool_mode)
    (out / "verified_stock_pool.json").write_text(json.dumps(list(pool.values()), ensure_ascii=False, indent=2), encoding="utf-8")

    ak_rows, ak_final_rows, em_rows, em_final_rows = [], [], [], []
    audit = {"signal_date": a.signal_date, "prior_date": a.prior_date, "auction_date": a.auction_date, "pool_mode": a.pool_mode, "stock_pool_count": len(pool),
             "stock_pool": list(pool.values()), "sources": {},
             "expected_minutes_0915_0925": EXPECTED_TIMES,
             "notes": ["AKShare pre-minute endpoint is documented as current-trading-day only.",
                       "Eastmoney trends2/get minute trends are filtered to 09:15-09:25 only; regular 09:30-15:00 rows are not auction data.",
                       "09:15-09:25 source-reported rows are virtual auction snapshots; volume/amount are not assumed to be actual matched trades.",
                       "09:25 final matched result is evaluated separately from minute snapshots."]}
    for code, stock in pool.items():
        item = {"code": code, "name": stock["name"], "board": stock["board"]}
        try:
            df = None
            last_error = None
            for attempt in range(3):
                try:
                    df = ak.stock_zh_a_hist_pre_min_em(symbol=code, start_time="09:15:00", end_time="09:26:00")
                    if df is None or df.empty: raise RuntimeError("AKShare returned empty dataframe")
                    break
                except Exception as exc:
                    last_error = exc
                    if attempt < 2: time.sleep(1.0 * (2 ** attempt))
            if df is None: raise RuntimeError(f"AKShare failed after 3 attempts: {last_error!r}")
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
            final = next((r for r in day_rows if str(r.get("时间", "")).endswith("09:26:00")), {})
            if final: ak_final_rows.append(final)
            item.update({"akshare_status": "PASS" if not missing and final else "PARTIAL",
                         "akshare_rows_0915_0925": len(auc), "akshare_missing_minutes": missing,
                         "akshare_final_0926_row": final, "akshare_returned_rows_total": len(records)})
        except Exception as e:
            item.update({"akshare_status": "ERROR", "akshare_error": repr(e)})
        time.sleep(0.3)
        try:
            secid = ("1." if stock["board"] == "main_sh" else "0.") + code
            params = {"secid": secid, "ndays": "1", "iscr": "1", "iscca": "0",
                      "fields1": "f1,f2,f3,f4,f5,f6,f7,f8,f9,f10,f11,f12,f13",
                      "fields2": "f51,f52,f53,f54,f55,f56,f57,f58"}
            headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126 Safari/537.36",
                       "Accept": "application/json,text/plain,*/*", "Referer": "https://quote.eastmoney.com/"}
            payload = None
            last_error = None
            with requests.Session() as session:
                session.headers.update(headers)
                for attempt in range(3):
                    try:
                        resp = session.get("https://push2.eastmoney.com/api/qt/stock/trends2/get", params=params, timeout=20)
                        resp.raise_for_status()
                        payload = resp.json()
                        if payload.get("data") is None:
                            raise RuntimeError("Eastmoney response data is null")
                        break
                    except (requests.RequestException, ValueError, RuntimeError) as exc:
                        last_error = exc
                        if attempt < 2:
                            time.sleep(0.6 * (2 ** attempt))
                if payload is None:
                    raise RuntimeError(f"Eastmoney failed after 3 attempts: {last_error!r}")
            (out / f"eastmoney_trends_{code}.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            trends = (payload.get("data") or {}).get("trends") or []
            day_rows = [str(line) for line in trends if str(line).startswith(a.auction_date)]
            minute_rows = [line for line in day_rows if len(line.split(",")) > 1 and "09:15" <= line.split(",")[0][-5:] <= "09:25"]
            final_row = next((line for line in day_rows if line.startswith(a.auction_date + " 09:26,")), None)
            em_rows.extend([{"code": code, "name": stock["name"], "board": stock["board"],
                             "source": "Eastmoney trends2/get", "logical_time": line.split(",")[0][-5:], "raw_trend": line} for line in minute_rows])
            if final_row:
                cells = final_row.split(",")
                em_final_rows.append({"code": code, "name": stock["name"], "board": stock["board"],
                                      "source": "Eastmoney trends2/get", "logical_auction_time": "09:25",
                                      "source_time": "09:26", "auction_price_f53": cells[2] if len(cells) > 2 else "",
                                      "auction_volume_hands_f56": cells[5] if len(cells) > 5 else "",
                                      "auction_amount_yuan_f57": cells[6] if len(cells) > 6 else "", "raw_trend": final_row})
                ak_final = item.get("akshare_final_0926_row") or {}
                checks = {
                    "price_match": bool(ak_final) and Decimal(str(ak_final.get("收盘"))) == Decimal(cells[2]),
                    "volume_match": bool(ak_final) and Decimal(str(ak_final.get("成交量"))) == Decimal(cells[5]),
                    "amount_match": bool(ak_final) and Decimal(str(ak_final.get("成交额"))) == Decimal(cells[6]),
                }
                item["final_match_crosscheck"] = checks
                item["final_match_crosscheck_pass"] = all(checks.values())
            else:
                item["final_match_crosscheck"] = {"price_match": False, "volume_match": False, "amount_match": False}
                item["final_match_crosscheck_pass"] = False
            observed = [line.split(",")[0][-5:] for line in minute_rows]
            missing = [f"09:{m:02d}" for m in range(15, 26) if f"09:{m:02d}" not in observed]
            item.update({"eastmoney_status": "PASS" if len(minute_rows) == 11 and final_row else "PARTIAL",
                         "eastmoney_trend_rows_total": len(trends), "eastmoney_auction_rows": len(minute_rows),
                         "eastmoney_missing_minutes": missing, "eastmoney_final_0926_row": final_row or "",
                         "eastmoney_first_auction_row": minute_rows[0] if minute_rows else "",
                         "eastmoney_last_auction_row": minute_rows[-1] if minute_rows else ""})
        except Exception as e:
            item.update({"eastmoney_status": "ERROR", "eastmoney_error": repr(e)})
        audit["sources"][code] = item
        print(json.dumps(item, ensure_ascii=False), flush=True)
        time.sleep(0.3)

    pd.DataFrame(ak_rows).to_csv(out / "akshare_auction_0915_0925.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(ak_final_rows).to_csv(out / "akshare_final_match_0926.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(em_rows).to_csv(out / "eastmoney_auction_0915_0925.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(em_final_rows).to_csv(out / "eastmoney_final_match_0926.csv", index=False, encoding="utf-8-sig")
    audit["akshare_complete_stocks"] = sum(v.get("akshare_status") == "PASS" for v in audit["sources"].values())
    audit["akshare_partial_or_failed"] = len(pool) - audit["akshare_complete_stocks"]
    audit["eastmoney_stocks_with_auction_rows"] = sum(bool(v.get("eastmoney_auction_rows", 0) == 11 and v.get("eastmoney_final_0926_row")) for v in audit["sources"].values())
    audit["cross_source_final_match_stocks"] = sum(bool(v.get("final_match_crosscheck_pass")) for v in audit["sources"].values())
    audit["status"] = "PASS" if audit["akshare_complete_stocks"] == len(pool) and audit["eastmoney_stocks_with_auction_rows"] == len(pool) and audit["cross_source_final_match_stocks"] == len(pool) else "PARTIAL_OR_SOURCE_LIMITATION"
    (out / "auction_probe_audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(audit, ensure_ascii=False, indent=2), flush=True)
    if audit["akshare_complete_stocks"] == 0 and audit["eastmoney_stocks_with_auction_rows"] == 0:
        raise SystemExit("Both public sources returned no usable auction rows; inspect audit/artifacts.")

if __name__ == "__main__":
    main()

# PR synchronization trigger after isolated runner registration.
