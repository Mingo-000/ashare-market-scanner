#!/usr/bin/env python3
"""Validate the BaoStock A-share universe and compare unadjusted bars with Sina."""
import json, re, time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
import baostock as bs
from ashare.providers.baostock_concurrency import login_with_slot, logout_with_slot

BJ = timezone(timedelta(hours=8))
TODAY = datetime.now(BJ).date()
START = TODAY - timedelta(days=45)
END = TODAY
OUT = Path("output")
OUT.mkdir(exist_ok=True)
SINA_URL = "https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/CN_MarketData.getKLineData"
FIELDS = "date,code,open,high,low,close,volume,amount"

session = requests.Session()
retry = Retry(
    total=4, connect=4, read=4, status=4,
    backoff_factor=1.5,
    status_forcelist=(429, 500, 502, 503, 504),
    allowed_methods=frozenset(["GET"]),
)
session.mount("https://", HTTPAdapter(max_retries=retry))
session.headers.update({
    "User-Agent": "Mozilla/5.0",
    "Referer": "https://finance.sina.com.cn/",
})

def classify_a_share(code):
    """Only accept correct exchange/board combinations, never index symbols."""
    if re.fullmatch(r"sh\.(60|68)\d{4}", code):
        return "star" if code.startswith("sh.68") else "main_sh"
    if re.fullmatch(r"sz\.00\d{4}", code):
        return "main_sz"
    if re.fullmatch(r"sz\.30\d{4}", code):
        return "chinext"
    return None

def fetch_bao_bars(code):
    rs = bs.query_history_k_data_plus(
        code, FIELDS, START.isoformat(), END.isoformat(),
        frequency="d", adjustflag="3"
    )
    if rs.error_code != "0":
        raise RuntimeError(f"BaoStock {code}: {rs.error_msg}")
    rows = []
    while rs.next():
        rows.append(dict(zip(rs.fields, rs.get_row_data())))
    if rs.error_code != "0":
        raise RuntimeError(f"BaoStock read {code}: {rs.error_msg}")
    return rows

def fetch_sina_bars(code):
    market, number = code.split(".")
    symbol = ("sh" if market == "sh" else "sz") + number
    response = session.get(
        SINA_URL,
        params={"symbol": symbol, "scale": "240", "ma": "no", "datalen": "60"},
        timeout=(10, 35),
    )
    response.raise_for_status()
    data = response.json()
    if not isinstance(data, list) or not data:
        raise RuntimeError(f"Sina {symbol}: empty or invalid response")
    return data

def main():
    started = time.monotonic()
    login, connection_slot = login_with_slot(bs)
    if login.error_code != "0":
        raise RuntimeError(f"BaoStock login failed: {login.error_msg}")
    report = {
        "tested_at_beijing": datetime.now(BJ).isoformat(),
        "as_of_date": None,
        "history_start": None,
        "adjustment": "unadjusted (BaoStock adjustflag=3; Sina daily K-line)",
        "universe_filter": "sh.60xxxx/sh.68xxxx and sz.00xxxx/sz.30xxxx only; excludes index symbols",
    }
    try:
        # Actions may start after midnight Beijing time. Resolve the latest open day first.
        cal = bs.query_trade_dates(
            start_date=(TODAY - timedelta(days=30)).isoformat(),
            end_date=TODAY.isoformat(),
        )
        if cal.error_code != "0":
            raise RuntimeError(f"query_trade_dates failed: {cal.error_msg}")
        trade_days = []
        while cal.next():
            item = dict(zip(cal.fields, cal.get_row_data()))
            if item.get("is_trading_day") == "1":
                trade_days.append(item.get("calendar_date"))
        if cal.error_code != "0":
            raise RuntimeError(f"query_trade_dates read failed: {cal.error_msg}")
        if not trade_days:
            raise RuntimeError("BaoStock calendar returned no trading days in the last 30 days")
        # query_all_stock(day=...) is a daily snapshot and may be empty for today's
        # trading date before the exchange/BaoStock publishes the completed snapshot.
        # Validation only needs a confirmed, completed trading-day universe.
        completed_trade_days = [d for d in trade_days if d < TODAY.isoformat()]
        if not completed_trade_days:
            raise RuntimeError(
                "No completed trading day found before today; refusing to query an "
                "unpublished same-day stock-list snapshot."
            )
        end_day = max(completed_trade_days)
        end_date = datetime.strptime(end_day, "%Y-%m-%d").date()
        global END, START
        END = end_date
        START = end_date - timedelta(days=45)
        report["as_of_date"] = end_day
        report["requested_calendar_date"] = TODAY.isoformat()
        report["history_start"] = START.isoformat()
        report["calendar_resolution"] = "latest BaoStock is_trading_day=1"

        rs = bs.query_all_stock(day=end_day)
        if rs.error_code != "0":
            raise RuntimeError(f"query_all_stock({end_day}) failed: {rs.error_msg}")
        all_rows = []
        while rs.next():
            all_rows.append(dict(zip(rs.fields, rs.get_row_data())))
        if rs.error_code != "0":
            raise RuntimeError(f"query_all_stock read failed: {rs.error_msg}")

        report["raw_stock_list_diagnostics"] = {
            "query_day": end_day,
            "raw_count": len(all_rows),
            "fields": list(all_rows[0].keys()) if all_rows else [],
            "first_rows": all_rows[:5],
            "trade_status_values": sorted({str(x.get("tradeStatus")) for x in all_rows})[:20],
            "code_examples": [x.get("code") for x in all_rows[:20]],
        }
        print("STOCK_LIST_DIAGNOSTICS=" + json.dumps(report["raw_stock_list_diagnostics"], ensure_ascii=False), flush=True)

        eligible, excluded = [], {
            "not_trading": 0, "unsupported_market_or_index": 0,
            "st_or_delisting_name": 0,
        }
        market_counts = {"main_sh": 0, "star": 0, "main_sz": 0, "chinext": 0}
        for row in all_rows:
            code = row.get("code", "")
            name = row.get("code_name", "")
            if row.get("tradeStatus", "") != "1":
                excluded["not_trading"] += 1
                continue
            market = classify_a_share(code)
            if market is None:
                excluded["unsupported_market_or_index"] += 1
                continue
            if "ST" in name.upper() or "退" in name:
                excluded["st_or_delisting_name"] += 1
                continue
            market_counts[market] += 1
            eligible.append({"code": code, "name": name, "market": market})

        eligible.sort(key=lambda x: x["code"])
        report["universe"] = {
            "raw_count": len(all_rows), "eligible_count": len(eligible),
            "market_counts": market_counts, "excluded_counts": excluded,
            "sample": eligible[:12],
            "index_leak_check": [
                x for x in eligible if x["code"].startswith("sh.000") or x["code"].startswith("sz.399")
            ],
        }
        if len(eligible) < 4000:
            report["diagnostic_failure"] = f"eligible universe unexpectedly small: {len(eligible)}"
            print("UNIVERSE_FILTER_DIAGNOSTICS=" + json.dumps(report["universe"], ensure_ascii=False), flush=True)
            raise RuntimeError(report["diagnostic_failure"])
        if report["universe"]["index_leak_check"]:
            raise RuntimeError("Index symbols leaked into eligible stock universe")

        samples = []
        for market in ("main_sh", "star", "main_sz", "chinext"):
            group = [x for x in eligible if x["market"] == market]
            samples.extend(group[:4])
        validations, errors = [], []
        for stock in samples:
            try:
                bao = fetch_bao_bars(stock["code"])
                sina = fetch_sina_bars(stock["code"])
                bmap = {x["date"]: x for x in bao}
                smap = {x.get("day"): x for x in sina}
                common = sorted(set(bmap) & set(smap))
                if not common:
                    raise RuntimeError("no overlapping dates between BaoStock and Sina")
                day = common[-1]
                b, s = bmap[day], smap[day]
                comparisons = {}
                for field in ("open", "high", "low", "close", "volume"):
                    bv, sv = float(b[field]), float(s[field])
                    diff = abs(bv - sv)
                    tolerance = max(
                        0.02 if field != "volume" else 1,
                        abs(sv) * (0.002 if field != "volume" else 0.01)
                    )
                    comparisons[field] = {
                        "baostock": bv, "sina": sv, "abs_diff": diff,
                        "within_tolerance": diff <= tolerance,
                    }
                validations.append({
                    "code": stock["code"], "name": stock["name"], "market": stock["market"],
                    "baostock_rows": len(bao), "sina_rows": len(sina),
                    "latest_baostock_date": max(bmap) if bmap else None,
                    "latest_sina_date": max(smap) if smap else None,
                    "comparison_date": day, "comparison": comparisons,
                    "all_fields_match": all(v["within_tolerance"] for v in comparisons.values()),
                })
            except Exception as exc:
                errors.append({"code": stock["code"], "error": str(exc)[:300]})

        report["sample_validation"] = validations
        report["sample_errors"] = errors
        report["sample_count"] = len(samples)
        report["sample_success_count"] = len(validations)
        report["sample_all_fields_match_count"] = sum(x["all_fields_match"] for x in validations)
        report["elapsed_seconds"] = round(time.monotonic() - started, 1)
        report["verdict"] = (
            "PASS" if len(validations) == len(samples) == 16 and not errors
            and all(x["all_fields_match"] and x["baostock_rows"] >= 8 for x in validations)
            and all(market_counts[x] >= 4 for x in market_counts)
            else "NEEDS_REVIEW"
        )
    finally:
        logout_with_slot(bs, connection_slot)

    (OUT / "alternative_validation.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
    if report.get("verdict") != "PASS":
        raise SystemExit("Alternative source validation did not pass; do not initialize production data.")

if __name__ == "__main__":
    main()
