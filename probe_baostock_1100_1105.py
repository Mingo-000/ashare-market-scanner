#!/usr/bin/env python3
"""Probe whether BaoStock exposes today's completed 11:00-11:05 5-minute bar."""
import json, time
from datetime import datetime, timedelta, timezone
from pathlib import Path
import baostock as bs
from ashare.providers.baostock_concurrency import login_with_slot, logout_with_slot

BJ = timezone(timedelta(hours=8))
TODAY = datetime.now(BJ).date().isoformat()
SAMPLES = {
    "main_sh": ("sh.600000", "浦发银行"),
    "star": ("sh.688001", "华兴源创"),
    "main_sz": ("sz.000001", "平安银行"),
    "chinext": ("sz.300750", "宁德时代"),
}
FIELDS = "date,time,code,open,high,low,close,volume,amount,adjustflag"
TARGET_TIME = "110500"  # BaoStock 5-minute bars are identified by bar-end timestamp.

def main():
    t0 = time.monotonic()
    report = {
        "tested_at_beijing": datetime.now(BJ).isoformat(),
        "trade_date": TODAY,
        "provider": "BaoStock",
        "frequency": "5",
        "adjustflag": "3 (unadjusted)",
        "target_interval": "11:00-11:05",
        "expected_bar_timestamp": TODAY.replace("-", "") + TARGET_TIME,
        "samples": {},
        "note": "Diagnostic only; close is the completed 11:00-11:05 bar close, not a live quote."
    }
    login, connection_slot = login_with_slot(bs)
    if login.error_code != "0":
        report["login_error"] = login.error_msg
    else:
        try:
            for board, (code, name) in SAMPLES.items():
                t = time.monotonic()
                item = {"code": code, "name": name}
                try:
                    rs = bs.query_history_k_data_plus(
                        code, FIELDS, start_date=TODAY, end_date=TODAY,
                        frequency="5", adjustflag="3"
                    )
                    if rs.error_code != "0":
                        raise RuntimeError(rs.error_code + ": " + rs.error_msg)
                    rows = []
                    while rs.next():
                        rows.append(dict(zip(rs.fields, rs.get_row_data())))
                    if rs.error_code != "0":
                        raise RuntimeError("read: " + rs.error_msg)
                    target = [r for r in rows if r.get("time") == TODAY.replace("-", "") + TARGET_TIME]
                    item.update({
                        "rows_returned_today": len(rows),
                        "target_bar_found": bool(target),
                        "target_bar": target[0] if target else None,
                        "elapsed_seconds": round(time.monotonic() - t, 3)
                    })
                except Exception as e:
                    item.update({"error": repr(e), "elapsed_seconds": round(time.monotonic() - t, 3)})
                report["samples"][board] = item
        finally:
            logout_with_slot(bs, connection_slot)
    found = [v.get("target_bar_found", False) for v in report["samples"].values()]
    report["verdict"] = ("TARGET_BAR_FOUND_ALL_SAMPLES" if found and all(found)
                         else "TARGET_BAR_PARTIAL" if any(found)
                         else "TARGET_BAR_NOT_VISIBLE_AT_TEST_TIME")
    report["elapsed_total_seconds"] = round(time.monotonic() - t0, 3)
    Path("output").mkdir(exist_ok=True)
    Path("output/baostock_1100_1105_probe.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)

if __name__ == "__main__":
    main()
