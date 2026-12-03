#!/usr/bin/env python3
"""Incrementally backfill missing A-share daily bars and Eastmoney sector context.

Existing per-board daily files are immutable: a date file is never overwritten.
Only complete stock-session files are promoted into data/boards/.
Sector history and flow are stored separately; missing values remain missing.
"""
import csv
import json
import os
import re
import sys
import time
import socket
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
import urllib.request

import requests
import baostock as bs

ROOT = Path(__file__).resolve().parent
BJ = timezone(timedelta(hours=8))
NOW = datetime.now(BJ)
START_DATE = os.getenv("START_DATE", "2026-06-01")
END_DATE = os.getenv("END_DATE", "2026-12-02")
AS_OF = NOW.date().isoformat()
BOARD_DIR = ROOT / "data" / "boards"
CTX = ROOT / "data" / "market_context" / "eastmoney_sectors"
AUDIT_DIR = ROOT / "output" / "market_context_history"
for p in (CTX, AUDIT_DIR):
    p.mkdir(parents=True, exist_ok=True)

BOARDS = ("main_sh", "main_sz", "star", "chinext")
STOCK_FIELDS = "date,code,open,high,low,close,volume,amount,tradestatus,isST"
CSV_FIELDS = ["date","code","name","open","high","low","close","volume","amount","tradestatus"]
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36",
           "Referer": "https://quote.eastmoney.com/"}
socket.setdefaulttimeout(30)
SESSION = requests.Session()
SESSION.headers.update(HEADERS)

def board_for(code):
    if re.fullmatch(r"sh\.(60|68)\d{4}", code):
        return "star" if code.startswith("sh.68") else "main_sh"
    if re.fullmatch(r"sz\.00\d{4}", code):
        return "main_sz"
    if re.fullmatch(r"sz\.30\d{4}", code):
        return "chinext"
    return None

def bs_rows(q):
    rows = []
    while q.next():
        rows.append(dict(zip(q.fields, q.get_row_data())))
    if q.error_code != "0":
        raise RuntimeError(q.error_msg)
    return rows

def east_json(url, attempts=4):
    last = None
    for attempt in range(attempts):
        try:
            response = SESSION.get(url, timeout=25)
            response.raise_for_status()
            payload = response.json()
            if payload.get("rc", 0) not in (0, None):
                raise RuntimeError("Eastmoney rc=" + str(payload.get("rc")))
            return payload
        except Exception as exc:
            last = repr(exc)
            time.sleep(min(1.5 * (attempt + 1), 8))
    raise RuntimeError(last)

def clist_url(fs, fields, page=1, size=1000):
    params = {"pn": page, "pz": size, "po": 1, "np": 1, "fltt": 2,
              "invt": 2, "fid": "f3", "fs": fs, "fields": fields}
    return "https://push2.eastmoney.com/api/qt/clist/get?" + urlencode(params, safe=",:+!")

def history_url(secid, start, end):
    params = {"secid": secid, "klt": 101, "fqt": 0, "beg": start.replace("-",""),
              "end": end.replace("-",""), "fields1": "f1,f2,f3,f4,f5,f6",
              "fields2": "f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61"}
    return "https://push2his.eastmoney.com/api/qt/stock/kline/get?" + urlencode(params)

def flow_url(secid, start, end):
    params = {"secid": secid, "klt": 101, "lmt": 1000,
              "fields1": "f1,f2,f3,f7", "fields2": "f51,f52,f53,f54,f55,f56,f57"}
    return "https://push2his.eastmoney.com/api/qt/stock/fflow/daykline/get?" + urlencode(params)

def write_csv(path, rows, fields):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)

def get_sector_lists(audit):
    sectors = []
    for sector_type, fs in (("industry","m:90+t:2+f:!50"), ("concept","m:90+t:3+f:!50")):
        first = east_json(clist_url(fs, "f12,f14", 1, 1000))
        data = first.get("data") or {}
        total = int(data.get("total") or 0)
        pages = max(1, (total + 999) // 1000)
        rows = list(data.get("diff") or [])
        for page in range(2, pages + 1):
            payload = east_json(clist_url(fs, "f12,f14", page, 1000))
            rows.extend((payload.get("data") or {}).get("diff") or [])
            time.sleep(0.15)
        seen = set()
        for row in rows:
            code, name = row.get("f12"), row.get("f14")
            if not code or not name or code in seen:
                continue
            seen.add(code)
            sectors.append({"source":"eastmoney","sector_type":sector_type,
                            "sector_code":code,"sector_name":name,
                            "first_seen_at":AS_OF,"last_seen_at":AS_OF,
                            "snapshot_date":AS_OF})
        audit["sector_universe"][sector_type] = {"reported_total":total,
            "received":len(rows),"unique_valid":len(seen),"pages":pages}
        if total and len(seen) < total:
            audit["warnings"].append(f"{sector_type} list short: expected {total}, got {len(seen)}")
    return sectors

def collect_stock_history(audit, trade_dates):
    missing_by_board = {}
    all_missing_dates = set()
    for board in BOARDS:
        folder = BOARD_DIR / board / "daily"
        missing = [d for d in trade_dates if not (folder / (d + ".csv")).exists()]
        missing_by_board[board] = missing
        all_missing_dates.update(missing)
    audit["stock_daily"]["existing_date_files"] = {
        b: len(trade_dates) - len(missing_by_board[b]) for b in BOARDS}
    audit["stock_daily"]["missing_dates"] = {b: missing_by_board[b] for b in BOARDS}
    if not all_missing_dates:
        audit["stock_daily"]["status"] = "NO_MISSING_DATES"
        return

    expected = {b: defaultdict(dict) for b in BOARDS}
    universe_errors = []
    login = bs.login()
    if login.error_code != "0":
        raise RuntimeError("BaoStock login failed: " + login.error_msg)
    try:
        for date in sorted(all_missing_dates):
            q = bs.query_all_stock(day=date)
            if q.error_code != "0":
                universe_errors.append({"date":date,"error":q.error_msg})
                continue
            rows = bs_rows(q)
            for x in rows:
                code, name = x.get("code",""), x.get("code_name","")
                board = board_for(code)
                if board not in BOARDS or x.get("tradeStatus") != "1":
                    continue
                if "ST" in name.upper() or "退" in name:
                    continue
                expected[board][date][code] = name
        audit["stock_daily"]["universe_errors"] = universe_errors
        codes = sorted({c for b in BOARDS for d in expected[b].values() for c in d})
        audit["stock_daily"]["unique_stocks_to_fetch"] = len(codes)
        if not codes:
            audit["stock_daily"]["status"] = "NO_HISTORICAL_UNIVERSE"
            return

        start, end = min(all_missing_dates), max(all_missing_dates)
        by_code_date = defaultdict(dict)
        fetch_errors = []
        for i, code in enumerate(codes, 1):
            last = None
            for attempt in range(3):
                try:
                    q = bs.query_history_k_data_plus(code, STOCK_FIELDS, start, end,
                                                     frequency="d", adjustflag="3")
                    if q.error_code != "0":
                        raise RuntimeError(q.error_msg)
                    rows = bs_rows(q)
                    for row in rows:
                        date = row.get("date","")
                        if date in all_missing_dates:
                            by_code_date[code][date] = row
                    last = None
                    break
                except Exception as exc:
                    last = repr(exc)
                    if attempt < 2:
                        try: bs.logout()
                        except Exception: pass
                        relogin = bs.login()
                        if relogin.error_code != "0":
                            last += "; relogin: " + relogin.error_msg
                        time.sleep(2 * (attempt + 1))
            if last:
                fetch_errors.append({"code":code,"error":last})
            if i % 250 == 0:
                print(f"BaoStock history progress {i}/{len(codes)}", flush=True)

        date_reports = []
        for board in BOARDS:
            for date in missing_by_board[board]:
                exp = expected[board].get(date, {})
                out, missing, invalid = [], [], []
                for code, name in sorted(exp.items()):
                    row = by_code_date.get(code, {}).get(date)
                    if not row:
                        missing.append(code)
                        continue
                    try:
                        nums = {k:float(row.get(k,"")) for k in ("open","high","low","close")}
                        if any(v <= 0 for v in nums.values()):
                            raise ValueError("non-positive OHLC")
                        volume = float(row.get("volume",""))
                        amount = float(row.get("amount",""))
                        status = row.get("tradestatus","")
                        if volume < 0 or amount < 0 or status not in ("0","1"):
                            raise ValueError("invalid volume/amount/tradestatus")
                        if status == "0":
                            volume, amount = 0.0, 0.0
                        out.append({"date":date,"code":code,"name":name,
                            "open":row["open"],"high":row["high"],"low":row["low"],
                            "close":row["close"],"volume":str(int(volume)) if volume.is_integer() else str(volume),
                            "amount":str(amount),"tradestatus":status})
                    except Exception as exc:
                        invalid.append({"code":code,"error":repr(exc)})
                coverage = len(out) / len(exp) if exp else 0.0
                report = {"board":board,"date":date,"expected":len(exp),"received":len(out),
                          "missing_count":len(missing),"invalid_count":len(invalid),
                          "coverage_pct":round(coverage*100,4),
                          "missing_sample":missing[:30],"invalid_sample":invalid[:10]}
                date_reports.append(report)
                target = BOARD_DIR / board / "daily" / (date + ".csv")
                if exp and not missing and not invalid and not target.exists():
                    write_csv(target, out, CSV_FIELDS)
                    report["persisted"] = True
                else:
                    report["persisted"] = False
        audit["stock_daily"]["date_results"] = date_reports
        audit["stock_daily"]["fetch_error_count"] = len(fetch_errors)
        audit["stock_daily"]["fetch_error_sample"] = fetch_errors[:50]
        audit["stock_daily"]["complete_dates"] = sum(1 for x in date_reports if x["persisted"])
        audit["stock_daily"]["incomplete_dates"] = sum(1 for x in date_reports if not x["persisted"])
        audit["stock_daily"]["status"] = "PASS" if not universe_errors and not fetch_errors and not audit["stock_daily"]["incomplete_dates"] else "PARTIAL"
    finally:
        try: bs.logout()
        except Exception: pass

def collect_sector_data(audit, sectors, trade_dates):
    master = CTX / f"sector_master_snapshot_{AS_OF}.csv"
    if not master.exists():
        write_csv(master, sectors, ["source","sector_type","sector_code","sector_name",
                                    "first_seen_at","last_seen_at","snapshot_date"])
        audit["sector_master"]["persisted"] = True
    else:
        audit["sector_master"]["persisted"] = False

    kline_by_date = defaultdict(list)
    flow_by_date = defaultdict(list)
    missing_kline = []
    missing_flow = []
    member_rows = []
    member_errors = []
    kline_first_date = {}
    flow_first_date = {}
    for i, sector in enumerate(sectors, 1):
        code = sector["sector_code"]
        secid = "90." + code
        try:
            payload = east_json(history_url(secid, START_DATE, END_DATE))
            data = payload.get("data") or {}
            klines = data.get("klines") or []
            for line in klines:
                p = line.split(",")
                if len(p) < 11:
                    continue
                date = p[0]
                if date < START_DATE or date > END_DATE:
                    continue
                kline_first_date[code] = min(date, kline_first_date.get(code, date))
                kline_by_date[date].append({
                    "trade_date":date,"source":"eastmoney","sector_type":sector["sector_type"],
                    "sector_code":code,"sector_name":sector["sector_name"],
                    "open":p[1],"close":p[2],"high":p[3],"low":p[4],
                    "volume":p[5],"amount":p[6],"amplitude_pct":p[7],
                    "change_pct":p[8],"change_amount":p[9],"turnover_rate":p[10],
                    "source_timestamp":None,"collected_at":NOW.isoformat()})
            if not klines:
                missing_kline.append(code)
        except Exception as exc:
            missing_kline.append({"code":code,"error":repr(exc)})
        try:
            payload = east_json(flow_url(secid, START_DATE, END_DATE))
            data = payload.get("data") or {}
            for line in data.get("klines") or []:
                p = line.split(",")
                if len(p) < 6:
                    continue
                date = p[0]
                if date < START_DATE or date > END_DATE:
                    continue
                flow_first_date[code] = min(date, flow_first_date.get(code, date))
                flow_by_date[date].append({
                    "trade_date":date,"source":"eastmoney_vendor_calculated",
                    "sector_type":sector["sector_type"],"sector_code":code,
                    "sector_name":sector["sector_name"],
                    "main_net_inflow":p[1],"small_net_inflow":p[2],
                    "medium_net_inflow":p[3],"large_net_inflow":p[4],
                    "super_large_net_inflow":p[5],
                    "main_net_inflow_pct":p[6] if len(p)>6 else "",
                    "flow_methodology":"Eastmoney vendor-calculated order-size classification; not exchange-confirmed institutional flow",
                    "collected_at":NOW.isoformat()})
            if not data.get("klines"):
                missing_flow.append(code)
        except Exception as exc:
            missing_flow.append({"code":code,"error":repr(exc)})
        # Save a current membership snapshot only. It must never be used as historical membership.
        try:
            fs = "b:" + code + "+f:!50"
            first = east_json(clist_url(fs, "f12,f13,f14", 1, 1000))
            md = first.get("data") or {}
            total = int(md.get("total") or 0)
            rows = list(md.get("diff") or [])
            pages = max(1, (total+999)//1000)
            for page in range(2,pages+1):
                more = east_json(clist_url(fs, "f12,f13,f14", page, 1000))
                rows.extend(((more.get("data") or {}).get("diff") or []))
            if total and len(rows) < total:
                member_errors.append({"sector_code":code,"expected":total,"received":len(rows)})
            for x in rows:
                member_rows.append({"snapshot_date":AS_OF,"source":"eastmoney_current_snapshot",
                    "sector_type":sector["sector_type"],"sector_code":code,
                    "sector_name":sector["sector_name"],"stock_code":x.get("f12"),
                    "market":x.get("f13"),"stock_name":x.get("f14"),
                    "historical_membership":False,"collected_at":NOW.isoformat()})
        except Exception as exc:
            member_errors.append({"sector_code":code,"error":repr(exc)})
        if i % 25 == 0:
            print(f"Eastmoney sectors progress {i}/{len(sectors)}", flush=True)
        time.sleep(0.12)

    kline_coverage = []
    flow_coverage = []
    for date in trade_dates:
        expected_k = {code for code, first in kline_first_date.items() if first <= date}
        received_k = {row["sector_code"] for row in kline_by_date.get(date, [])}
        missing_k = sorted(expected_k - received_k)
        kline_coverage.append({"date":date,"expected_active_sectors":len(expected_k),
            "received_sectors":len(received_k),"missing_count":len(missing_k),"missing_sample":missing_k[:20]})
        expected_f = {code for code, first in flow_first_date.items() if first <= date}
        received_f = {row["sector_code"] for row in flow_by_date.get(date, [])}
        missing_f = sorted(expected_f - received_f)
        flow_coverage.append({"date":date,"expected_active_sectors":len(expected_f),
            "received_sectors":len(received_f),"missing_count":len(missing_f),"missing_sample":missing_f[:20]})

    kline_fields = ["trade_date","source","sector_type","sector_code","sector_name","open","close","high","low",
                    "volume","amount","amplitude_pct","change_pct","change_amount","turnover_rate",
                    "source_timestamp","collected_at"]
    flow_fields = ["trade_date","source","sector_type","sector_code","sector_name","main_net_inflow",
                   "small_net_inflow","medium_net_inflow","large_net_inflow","super_large_net_inflow",
                   "main_net_inflow_pct","flow_methodology","collected_at"]
    saved_kline, saved_flow = 0, 0
    kline_incomplete_set = {x["date"] for x in kline_coverage
                            if x["missing_count"] or x["received_sectors"] == 0}
    flow_incomplete_set = {x["date"] for x in flow_coverage
                           if x["missing_count"] or x["received_sectors"] == 0}
    for date in trade_dates:
        kp = CTX / "daily" / (date + ".csv")
        fp = CTX / "capital_flow" / (date + ".csv")
        # Promote only fully validated date files; partial rows remain in the audit,
        # so a later rerun can repair them instead of freezing an incomplete CSV.
        if not kp.exists() and date not in kline_incomplete_set and kline_by_date.get(date):
            write_csv(kp, sorted(kline_by_date[date],key=lambda x:x["sector_code"]), kline_fields)
            saved_kline += 1
        if not fp.exists() and date not in flow_incomplete_set and flow_by_date.get(date):
            write_csv(fp, sorted(flow_by_date[date],key=lambda x:x["sector_code"]), flow_fields)
            saved_flow += 1
    member_path = CTX / "members" / f"current_{AS_OF}.csv"
    if member_rows and not member_path.exists():
        write_csv(member_path, member_rows, ["snapshot_date","source","sector_type","sector_code",
            "sector_name","stock_code","market","stock_name","historical_membership","collected_at"])
    kline_missing_dates = [x for x in kline_coverage if x["missing_count"] or x["received_sectors"] == 0]
    audit["sector_daily"].update({"sectors_total":len(sectors),
        "rows_total":sum(map(len,kline_by_date.values())),"dates_with_data":len(kline_by_date),
        "files_saved":saved_kline,"sectors_without_history":missing_kline,
        "date_coverage":kline_coverage,"incomplete_dates":kline_missing_dates,
        "status":"PASS" if not missing_kline and not kline_missing_dates else "PARTIAL"})
    flow_missing_dates = [x for x in flow_coverage if x["missing_count"] or x["received_sectors"] == 0]
    audit["sector_capital_flow"].update({"rows_total":sum(map(len,flow_by_date.values())),
        "dates_with_data":len(flow_by_date),"files_saved":saved_flow,
        "sectors_without_flow":missing_flow,"date_coverage":flow_coverage,
        "incomplete_dates":flow_missing_dates,
        "status":"PASS" if not missing_flow and not flow_missing_dates else "PARTIAL",
        "methodology":"Vendor-calculated order-size flow; not actual institutional ownership flow"})
    audit["sector_membership"].update({"current_snapshot_rows":len(member_rows),
        "current_snapshot_file":str(member_path.relative_to(ROOT)) if member_rows else None,
        "current_snapshot_errors":member_errors,
        "historical_membership_backfill":"NOT_AVAILABLE_FROM_CURRENT_EASTMONEY_CONSTITUENT_ENDPOINT",
        "warning":"Current membership snapshot is not historical membership and must not be backfilled into prior dates."})

def main():
    audit = {"created_at":NOW.isoformat(),"period":{"start":START_DATE,"end":END_DATE},
        "source_policy":"Eastmoney is the primary trading-sector taxonomy; no index data is collected.",
        "existing_data_policy":"Never overwrite an existing daily stock, sector, or flow file.",
        "warnings":[],"sector_universe":{},"stock_daily":{"status":"NOT_STARTED"},
        "sector_master":{},"sector_daily":{},"sector_capital_flow":{},"sector_membership":{}}
    try:
        login = bs.login()
        if login.error_code != "0":
            raise RuntimeError("BaoStock login failed: "+login.error_msg)
        cal = bs.query_trade_dates(start_date=START_DATE,end_date=END_DATE)
        trade_dates = [x["calendar_date"] for x in bs_rows(cal) if x.get("is_trading_day")=="1"]
        bs.logout()
        if not trade_dates:
            raise RuntimeError("No trading dates returned by BaoStock calendar")
        audit["period"].update({"trading_sessions":len(trade_dates),
            "first_session":trade_dates[0],"last_session":trade_dates[-1]})
        collect_stock_history(audit,trade_dates)
        sectors = get_sector_lists(audit)
        if not sectors:
            raise RuntimeError("Eastmoney returned no industry/concept sectors")
        audit["sector_universe"]["total_sectors"] = len(sectors)
        collect_sector_data(audit,sectors,trade_dates)
        audit["verdict"] = "PASS" if (audit["stock_daily"].get("status") in ("PASS","NO_MISSING_DATES") and audit["sector_daily"].get("status") == "PASS" and audit["sector_capital_flow"].get("status") == "PASS") else "PARTIAL"
    except Exception as exc:
        audit["fatal_error"] = repr(exc)
        audit["verdict"] = "FAILED"
    path = AUDIT_DIR / (NOW.date().isoformat() + ".json")
    path.write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps({"verdict":audit["verdict"],"report":str(path),
        "stock_status":audit.get("stock_daily",{}).get("status"),
        "sectors":audit.get("sector_universe",{}).get("total_sectors"),
        "sector_rows":audit.get("sector_daily",{}).get("rows_total"),
        "flow_rows":audit.get("sector_capital_flow",{}).get("rows_total")},ensure_ascii=False),flush=True)
    if audit["verdict"] != "PASS":
        sys.exit(2)

if __name__ == "__main__":
    main()
