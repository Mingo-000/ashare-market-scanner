#!/usr/bin/env python3
"""Validate BaoStock's A-share universe and unadjusted daily bars against Sina."""
import json, re, time, traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path
import requests
import baostock as bs

BJ = timezone(timedelta(hours=8))
TODAY = datetime.now(BJ).date()
START = TODAY - timedelta(days=35)
OUT = Path("output")
OUT.mkdir(exist_ok=True)
SINA_URL = "https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/CN_MarketData.getKLineData"
FIELDS = "date,code,open,high,low,close,volume,amount"

def fetch_bao_bars(code):
    rs = bs.query_history_k_data_plus(
        code, FIELDS, START.isoformat(), TODAY.isoformat(),
        frequency="d", adjustflag="3"
    )
    if rs.error_code != "0":
        raise RuntimeError(f"BaoStock {code}: {rs.error_msg}")
    rows = []
    while rs.next():
        x = dict(zip(rs.fields, rs.get_row_data()))
        rows.append(x)
    if rs.error_code != "0":
        raise RuntimeError(f"BaoStock read {code}: {rs.error_msg}")
    return rows

def fetch_sina_bars(code):
    market, number = code.split(".")
    symbol = ("sh" if market == "sh" else "sz") + number
    r = requests.get(
        SINA_URL,
        params={"symbol": symbol, "scale": "240", "ma": "no", "datalen": "60"},
        headers={"User-Agent": "Mozilla/5.0", "Referer": "https://finance.sina.com.cn/"},
        timeout=20,
    )
    r.raise_for_status()
    data = r.json()
    if not isinstance(data, list):
        raise RuntimeError(f"Sina {symbol}: response is not a list")
    return data

def main():
    started = time.monotonic()
    login = bs.login()
    if login.error_code != "0":
        raise RuntimeError(f"BaoStock login failed: {login.error_msg}")
    report = {
        "tested_at_beijing": datetime.now(BJ).isoformat(),
        "as_of_date": TODAY.isoformat(),
        "history_start": START.isoformat(),
        "adjustment": "unadjusted (BaoStock adjustflag=3; Sina daily K-line)",
    }
    try:
        rs = bs.query_all_stock(day=TODAY.isoformat())
        if rs.error_code != "0":
            raise RuntimeError(f"query_all_stock failed: {rs.error_msg}")
        all_rows = []
        while rs.next():
            all_rows.append(dict(zip(rs.fields, rs.get_row_data())))
        if rs.error_code != "0":
            raise RuntimeError(f"query_all_stock read failed: {rs.error_msg}")

        eligible, excluded = [], {"not_trading": 0, "unsupported_market": 0, "st_or_delisting_name": 0}
        market_counts = {"main_sh": 0, "star": 0, "main_sz": 0, "chinext": 0}
        for row in all_rows:
            code = row.get("code", "")
            name = row.get("code_name", "")
            status = row.get("tradeStatus", "")
            if status != "1":
                excluded["not_trading"] += 1
                continue
            if not re.fullmatch(r"(sh|sz)\.(60|68|00|30)\d{4}", code):
                excluded["unsupported_market"] += 1
                continue
            if "ST" in name.upper() or "退" in name or "退市" in name:
                excluded["st_or_delisting_name"] += 1
                continue
            if code.startswith("sh.68"): market = "star"
            elif code.startswith("sh.60"): market = "main_sh"
            elif code.startswith("sz.30"): market = "chinext"
            else: market = "main_sz"
            market_counts[market] += 1
            eligible.append({"code": code, "name": name, "market": market})

        report["universe"] = {
            "raw_count": len(all_rows), "eligible_count": len(eligible),
            "market_counts": market_counts, "excluded_counts": excluded,
            "sample": eligible[:12],
        }
        if len(eligible) < 4000:
            raise RuntimeError(f"eligible universe unexpectedly small: {len(eligible)}")

        # Deterministic, spread-out validation: up to 4 codes per target board.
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
                    tolerance = max(0.02 if field != "volume" else 1, abs(sv) * (0.002 if field != "volume" else 0.01))
                    comparisons[field] = {"baostock": bv, "sina": sv, "abs_diff": diff, "within_tolerance": diff <= tolerance}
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
            "PASS" if len(validations) >= 12 and not errors
            and all(x["all_fields_match"] and x["baostock_rows"] >= 8 for x in validations)
            else "NEEDS_REVIEW"
        )
    finally:
        bs.logout()

    (OUT / "alternative_validation.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
    if report.get("verdict") != "PASS":
        raise SystemExit("Alternative source validation did not pass; do not initialize production data.")

if __name__ == "__main__":
    main()
