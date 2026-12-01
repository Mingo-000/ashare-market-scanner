#!/usr/bin/env python3
"""BaoStock 5-minute K-line availability probe; diagnostic only, no production data writes."""
import json, time
from datetime import datetime, timedelta, timezone
from pathlib import Path
import baostock as bs

BJ = timezone(timedelta(hours=8))
TODAY = datetime.now(BJ).date()
START = TODAY - timedelta(days=14)
SAMPLES = {
    "main_sh": ("sh.600000", "浦发银行"),
    "star": ("sh.688001", "华兴源创"),
    "main_sz": ("sz.000001", "平安银行"),
    "chinext": ("sz.300750", "宁德时代"),
}
FIELDS = "date,time,code,open,high,low,close,volume,amount,adjustflag"

def collect(code, start, end):
    rs = bs.query_history_k_data_plus(
        code, FIELDS, start_date=start, end_date=end,
        frequency="5", adjustflag="3"
    )
    if rs.error_code != "0":
        raise RuntimeError("query error " + rs.error_code + ": " + rs.error_msg)
    rows = []
    while rs.next():
        rows.append(dict(zip(rs.fields, rs.get_row_data())))
    if rs.error_code != "0":
        raise RuntimeError("read error " + rs.error_code + ": " + rs.error_msg)
    return rows

def main():
    t0 = time.monotonic()
    report = {
        "tested_at_beijing": datetime.now(BJ).isoformat(),
        "provider": "BaoStock",
        "api": "query_history_k_data_plus",
        "frequency": "5",
        "adjustflag": "3 (unadjusted)",
        "requested_today": TODAY.isoformat(),
        "samples": {},
        "verdict": "FAILED",
        "important_note": "Diagnostic only. No full-universe scan and no production snapshot.",
    }
    login = bs.login()
    if login.error_code != "0":
        report["fatal_error"] = "login " + login.error_code + ": " + login.error_msg
    else:
        try:
            cal = bs.query_trade_dates(
                start_date=(TODAY - timedelta(days=20)).isoformat(),
                end_date=TODAY.isoformat()
            )
            trade_days = []
            while cal.next():
                x = dict(zip(cal.fields, cal.get_row_data()))
                if x.get("is_trading_day") == "1":
                    trade_days.append(x.get("calendar_date"))
            if cal.error_code != "0":
                raise RuntimeError("calendar: " + cal.error_msg)
            completed = [d for d in trade_days if d and d < TODAY.isoformat()]
            previous = max(completed) if completed else None
            report["latest_completed_trade_date"] = previous
            for board, (code, name) in SAMPLES.items():
                item = {"code": code, "name": name}
                for label, day in (("today", TODAY.isoformat()), ("previous_trade_day", previous)):
                    if not day:
                        item[label] = {"error": "no previous completed trade date"}
                        continue
                    t = time.monotonic()
                    try:
                        rows = collect(code, day, day)
                        item[label] = {
                            "row_count": len(rows),
                            "elapsed_seconds": round(time.monotonic() - t, 3),
                            "first_rows": rows[:2],
                            "last_rows": rows[-2:],
                            "bars_1425_to_1440": [
                                r for r in rows
                                if len(r.get("time", "")) >= 12 and "142500" <= r["time"][8:14] <= "144000"
                            ],
                            "has_1435_bar": any(
                                len(r.get("time", "")) >= 12 and r["time"][8:14] == "143500"
                                for r in rows
                            ),
                            "volume_sum_through_1435": round(sum(
                                float(r["volume"]) for r in rows
                                if r.get("time", "")[8:14] <= "143500" and r.get("volume", "")
                            ), 3),
                            "amount_sum_through_1435": round(sum(
                                float(r["amount"]) for r in rows
                                if r.get("time", "")[8:14] <= "143500" and r.get("amount", "")
                            ), 3),
                        }
                    except Exception as e:
                        item[label] = {"error": repr(e), "elapsed_seconds": round(time.monotonic() - t, 3)}
                report["samples"][board] = item
            today_counts = [
                x.get("today", {}).get("row_count", 0)
                for x in report["samples"].values()
            ]
            prev_counts = [
                x.get("previous_trade_day", {}).get("row_count", 0)
                for x in report["samples"].values()
            ]
            if all(n > 0 for n in prev_counts):
                report["verdict"] = "HISTORICAL_5MIN_DATA_CONFIRMED"
            if all(n > 0 for n in today_counts):
                report["today_data_visible_at_test_time"] = True
            else:
                report["today_data_visible_at_test_time"] = False
        except Exception as e:
            report["fatal_error"] = repr(e)
        finally:
            bs.logout()
    report["elapsed_total_seconds"] = round(time.monotonic() - t0, 3)
    Path("output").mkdir(exist_ok=True)
    Path("output/baostock_5min_probe.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
    if report["verdict"] == "FAILED":
        raise SystemExit("BaoStock 5-minute probe failed")

if __name__ == "__main__":
    main()
