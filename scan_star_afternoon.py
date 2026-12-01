#!/usr/bin/env python3
"""Single-shot STAR Market afternoon 5-minute scan and email report."""
import concurrent.futures as cf
import csv, json, os, re, smtplib, ssl, time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from email.mime.image import MIMEImage
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
import requests
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "output"
OUT.mkdir(exist_ok=True)
BJ = timezone(timedelta(hours=8))
CFG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
P = CFG["params"]
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
    "Referer": "https://gu.qq.com/",
    "Accept": "application/json,text/plain,*/*",
}
UNIVERSE_FILE = ROOT / "data/boards/star/universe.csv"
DAILY_DIR = ROOT / "data/boards/star/daily"
WAIT_UNTIL = os.getenv("WAIT_UNTIL", "14:46")
SKIP_WAIT = os.getenv("SKIP_WAIT", "false").lower() == "true"
TARGET_MODE = os.getenv("TARGET_MODE", "auto")
MIN_COVERAGE = 0.98
TIMEOUT = (5, 12)
URL = "https://ifzq.gtimg.cn/appstock/app/kline/mkline"

def wait_until():
    if SKIP_WAIT:
        return
    hh, mm = map(int, WAIT_UNTIL.split(":"))
    now = datetime.now(BJ)
    target = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
    if now < target:
        seconds = (target - now).total_seconds()
        print(f"Waiting until {target.isoformat()} Beijing time ({seconds:.0f}s)", flush=True)
        time.sleep(seconds)

def read_universe():
    # Use the BaoStock-validated active STAR universe refreshed by the
    # repository's daily update. It already excludes ST, delisting and
    # non-trading stocks, which are outside this strategy's stock pool.
    df = pd.read_csv(UNIVERSE_FILE, dtype=str, encoding="utf-8-sig")
    df = df[df["board"].eq("star")].drop_duplicates("code")
    result = []
    for _, row in df.iterrows():
        sec_code = str(row["code"])
        code = sec_code.split(".")[-1]
        name = str(row["name"])
        if code.startswith(("688", "689")):
            result.append({"code": code, "name": name, "sec_code": sec_code,
                           "strategy_eligible": True})
    if len(result) < 400:
        raise RuntimeError(f"Validated STAR strategy universe unexpectedly small: {len(result)}")
    return sorted(result, key=lambda x: x["code"])
def read_daily_history():
    files = sorted(DAILY_DIR.glob("*.csv"))
    if not files:
        raise RuntimeError("No STAR daily history files found in data/boards/star/daily")
    frames = []
    for f in files:
        d = pd.read_csv(f, dtype={"code": str}, encoding="utf-8-sig")
        frames.append(d)
    df = pd.concat(frames, ignore_index=True)
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    for col in ("open", "high", "low", "close", "volume"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.dropna(subset=["date", "open", "high", "low", "close", "volume"])
    df = df.sort_values(["code", "date"]).drop_duplicates(["code", "date"], keep="last")
    return {code: g.reset_index(drop=True) for code, g in df.groupby("code")}

def parse_tencent_bar_time(value):
    """
    Tencent mkline m5 timestamps use compact YYYYMMDDHHMM strings.
    Full-universe cross-check against BaoStock confirms these timestamps
    already align with BaoStock's 5-minute bar-end labels; do not add 5 minutes.
    """
    stamp = str(value).strip()
    formats = (
        "%Y%m%d%H%M",       # Tencent native format, e.g. 202611300935
        "%Y%m%d %H:%M",     # tolerate spaced variants
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
    )
    dt = None
    for fmt in formats:
        try:
            dt = datetime.strptime(stamp, fmt)
            break
        except ValueError:
            pass
    if dt is None:
        raise ValueError(f"Unsupported Tencent m5 timestamp: {stamp!r}")
    return dt


def fetch_bars(stock, trade_date):
    code = stock["code"]
    sym = ("sh" if code.startswith(("6", "9")) else "sz") + code
    r = requests.get(URL, params={"param": f"{sym},m5,,,640"}, headers=HEADERS, timeout=TIMEOUT)
    r.raise_for_status()
    obj = r.json()
    node = (obj.get("data", {}).get(sym, {}) or {})
    rows = node.get("m5", []) or []
    parsed = []
    parse_errors = []
    for x in rows:
        if not isinstance(x, (list, tuple)) or len(x) < 6:
            parse_errors.append(repr(x)[:100])
            continue
        try:
            dt = parse_tencent_bar_time(x[0])
            parsed.append({
                "dt": dt, "open": float(x[1]), "close": float(x[2]),
                "high": float(x[3]), "low": float(x[4]), "volume": float(x[5])
            })
        except Exception as exc:
            if len(parse_errors) < 3:
                parse_errors.append(f"{repr(x[0])}: {exc}")
    parsed.sort(key=lambda x: x["dt"])
    stock["_fetch_diag"] = {
        "symbol": sym,
        "raw_rows": len(rows),
        "parsed_rows": len(parsed),
        "parse_errors": parse_errors[:3],
        "raw_timestamp_samples": [str(x[0]) for x in rows[:3] if isinstance(x, (list, tuple)) and x],
        "first_parsed_time": parsed[0]["dt"].strftime("%Y-%m-%d %H:%M") if parsed else None,
        "last_parsed_time": parsed[-1]["dt"].strftime("%Y-%m-%d %H:%M") if parsed else None,
        "response_keys": sorted(node.keys()),
    }
    return stock, parsed

def choose_target(results, trade_date):
    target_times = ["14:45", "14:35"] if TARGET_MODE == "auto" else [TARGET_MODE]
    diagnostics = {}
    for t in target_times:
        count = sum(any(b["dt"].strftime("%Y-%m-%d %H:%M") == f"{trade_date} {t}" for b in bars)
                    for _, bars in results)
        diagnostics[t] = count
        if TARGET_MODE != "auto" or count / max(len(results), 1) >= MIN_COVERAGE:
            return t, count, diagnostics
    # Return the better-coverage interval for an explicit incomplete-data report.
    best = max(diagnostics, key=diagnostics.get)
    return best, diagnostics[best], diagnostics

def evaluate(stock, bars, hist, trade_date, target_time):
    if not stock.get("strategy_eligible", True):
        return None, "excluded_st_or_delisting"
    target_stamp = f"{trade_date} {target_time}"
    day_rows = [b for b in bars if b["dt"].strftime("%Y-%m-%d") == trade_date and b["dt"].strftime("%H:%M") <= target_time]
    target_rows = [b for b in day_rows if b["dt"].strftime("%H:%M") == target_time]
    if not target_rows or not day_rows:
        return None, "missing_target_bar"
    if hist is None or len(hist) < 6:
        return None, "insufficient_daily_history"
    hist = hist.sort_values("date").reset_index(drop=True)
    # The daily history must end on the previous trading day, never on today's partial candle.
    prev_date = hist.iloc[-1]["date"].strftime("%Y-%m-%d")
    prior = hist.iloc[-1]
    target = target_rows[-1]
    prev_day_rows = [b for b in bars if b["dt"].strftime("%Y-%m-%d") == prev_date and b["dt"].strftime("%H:%M") <= target_time]
    if not prev_day_rows:
        return None, "missing_previous_session_intraday_volume"
    today_open = day_rows[0]["open"]
    today_high = max(x["high"] for x in day_rows)
    today_low = min(x["low"] for x in day_rows)
    today_close = target["close"]
    today_cum_vol = sum(x["volume"] for x in day_rows)
    prev_cum_vol = sum(x["volume"] for x in prev_day_rows)
    if prev_cum_vol <= 0 or today_high <= today_low:
        return None, "invalid_intraday_volume_or_range"
    # Same-time cumulative volume ratio avoids comparing a partial session to yesterday's full-day volume.
    volume_ratio = today_cum_vol / prev_cum_vol
    hist_before_prev = hist.iloc[:-1]
    if len(hist_before_prev) < 5:
        return None, "insufficient_prior_days"
    prev5_avg = hist["volume"].tail(5).mean()
    prev_rel = float(prior["volume"]) / prev5_avg if prev5_avg > 0 else 999
    ma5 = (hist["close"].tail(4).sum() + today_close) / 5
    dev = (today_close / ma5 - 1) * 100 if ma5 > 0 else 999
    close_pos = (today_close - today_low) / (today_high - today_low)
    upper = (today_high - max(today_open, today_close)) / (today_high - today_low)
    base = (
        today_close > today_open and
        today_close > float(prior["close"]) and
        P["today_volume_ratio_min"] <= volume_ratio <= P["today_volume_ratio_max"] and
        prev_rel <= P["yesterday_volume_ratio_max"] and
        P["ma5_deviation_min"] <= dev <= P["ma5_deviation_max"] and
        upper <= P["upper_shadow_ratio_max"]
    )
    if not base:
        return None, "base_filter_not_met"
    found = []
    ah = hist.tail(8)
    if len(ah) >= 5:
        weak = (ah["close"].iloc[-1] < ah["close"].iloc[0] and
                ah["volume"].tail(3).mean() < ah["volume"].head(3).mean())
        if weak and close_pos >= P["close_position_a_min"]:
            found.append(("A", "近期走弱缩量后探底回升，盘中放量阳线站回MA5"))
    bh = hist.tail(10)
    if len(bh) >= 6:
        rng = (bh["high"].max() - bh["low"].min()) / max(bh["close"].mean(), 0.01) * 100
        contract = bh["volume"].tail(3).mean() < bh["volume"].head(3).mean()
        if rng <= P["b_range_max_pct"] and contract and today_close >= bh["close"].mean() and close_pos >= P["close_position_b_min"]:
            found.append(("B", "区间缩量整理后，盘中温和放量转强"))
    if not found:
        return None, "A_B_pattern_not_met"
    return {
        "code": stock["code"], "name": stock["name"], "types": [x[0] for x in found],
        "pattern": "；".join(x[1] for x in found),
        "bar_time": target_stamp, "open": today_open, "high": today_high, "low": today_low,
        "close": today_close, "volume_ratio_same_time": volume_ratio,
        "prev_volume_vs_prev5_avg": prev_rel, "ma5": ma5, "ma5_deviation_pct": dev,
        "close_position": close_pos, "upper_shadow_ratio": upper,
        "today_cum_volume": today_cum_vol, "prev_same_time_cum_volume": prev_cum_vol,
        "daily_history": hist.tail(10).to_dict("records")
    }, "candidate"

def make_chart(c, trade_date):
    """Render a clean A-share daily candlestick + volume chart."""
    from matplotlib.patches import Rectangle

    hist = c["daily_history"]
    xs = list(range(len(hist) + 1))
    candle_rows = [
        (float(row["open"]), float(row["high"]), float(row["low"]),
         float(row["close"]), float(row["volume"]))
        for row in hist
    ]
    # The final bar is the current session's partial daily candle, through the
    # strategy cutoff. Its volume is explicitly labeled as cumulative-to-cutoff.
    candle_rows.append((
        float(c["open"]), float(c["high"]), float(c["low"]),
        float(c["close"]), float(c.get("today_cum_volume", 0.0))
    ))

    fig, (ax, vax) = plt.subplots(
        2, 1, figsize=(8.6, 5.0), sharex=True,
        gridspec_kw={"height_ratios": [3.2, 1.15], "hspace": 0.04}
    )

    closes = []
    for i, (o, h, low, cl, vol) in enumerate(candle_rows):
        # Mainland China convention: up=red hollow; down=green filled.
        up = cl >= o
        color = "#e60000" if up else "#00a32a"
        ax.vlines(i, low, h, color=color, linewidth=1.0, zorder=2)
        bottom = min(o, cl)
        body_h = max(abs(cl - o), max(abs(h), abs(low), 1.0) * 0.0005)
        ax.add_patch(Rectangle(
            (i - 0.27, bottom), 0.54, body_h,
            facecolor="white" if up else color,
            edgecolor=color, linewidth=1.0, zorder=3
        ))
        vax.bar(
            i, vol, width=0.62,
            facecolor="white" if up else color,
            edgecolor=color, linewidth=1.0, zorder=2
        )
        closes.append(cl)

    # Keep the chart restrained: only one dark MA5 line, no decorative colors.
    ma5_values = []
    prior_closes = [float(row["close"]) for row in hist]
    for i, close in enumerate(prior_closes):
        window = prior_closes[max(0, i - 4):i + 1]
        ma5_values.append(sum(window) / len(window) if len(window) == 5 else float("nan"))
    last_ma5 = (sum(prior_closes[-4:]) + float(c["close"])) / 5 if len(prior_closes) >= 4 else float("nan")
    ma5_values.append(last_ma5)
    ax.plot(xs, ma5_values, color="#333333", linewidth=1.15, label="MA5")

    labels = [pd.Timestamp(row["date"]).strftime("%m-%d") for row in hist] + [trade_date[5:]]
    ax.set_xticks(xs)
    ax.set_xticklabels(labels, rotation=0, ha="center")
    ax.set_xlim(-0.7, len(xs) - 0.3)
    ax.set_title(f'{c["code"]} {c["name"]} | {"/".join(c["types"])} | {c["bar_time"][-5:]}')
    ax.grid(True, alpha=0.18, linewidth=0.6)
    ax.legend(loc="upper left", fontsize=8, frameon=False)
    ax.tick_params(axis="x", labelbottom=False)

    vax.grid(True, axis="y", alpha=0.18, linewidth=0.6)
    vax.set_ylabel("成交量", fontsize=8)
    vax.set_xlabel("交易日（末根为截至筛选时点的当日累计量）", fontsize=8)
    vax.ticklabel_format(axis="y", style="sci", scilimits=(0, 0))
    vax.tick_params(axis="both", labelsize=8)
    vax.margins(x=0.02)

    # A compact legend explains the same red/green convention in both panels.
    from matplotlib.lines import Line2D
    legend_items = [
        Line2D([0], [0], color="#e60000", marker="s", markerfacecolor="white",
               markeredgecolor="#e60000", linewidth=1, label="上涨（日收≥开）"),
        Line2D([0], [0], color="#00a32a", marker="s", markerfacecolor="#00a32a",
               markeredgecolor="#00a32a", linewidth=1, label="下跌（日收<开）")
    ]
    vax.legend(handles=legend_items, loc="upper right", fontsize=7, frameon=False, ncol=2)

    fig.tight_layout()
    path = OUT / f'chart_{c["code"]}.png'
    fig.savefig(path, dpi=160, bbox_inches="tight")
    plt.close(fig)
    return path

def send_email(report, candidates, trade_date, target_time, coverage):
    required = ["SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD", "EMAIL_TO"]
    missing = [x for x in required if not os.getenv(x)]
    if missing:
        return "NOT_SENT_MISSING_SECRETS:" + ",".join(missing)
    host, port = os.environ["SMTP_HOST"], int(os.environ["SMTP_PORT"])
    user, password = os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"]
    recipients = [x.strip() for x in os.environ["EMAIL_TO"].split(",") if x.strip()]
    msg = MIMEMultipart("related")
    msg["Subject"] = f"科创板尾盘形态筛选｜{trade_date}｜{target_time}"
    msg["From"] = user
    msg["To"] = ", ".join(recipients)
    alt = MIMEMultipart("alternative")
    msg.attach(alt)
    plain = [f"科创板尾盘形态筛选报告 {trade_date}", f"目标5分钟K线：{target_time}", f"覆盖率：{coverage:.2%}", f"候选数：{len(candidates)}"]
    html = [f"<h2>科创板尾盘形态筛选｜{trade_date}</h2>",
            f"<p>目标5分钟K线：{target_time}（时间标签为区间结束时间）｜股票池：{report['universe_count']}｜有效K线：{report['valid_target_bars']}｜覆盖率：{coverage:.2%}</p>",
            "<p><b>说明：</b>当日累计成交量与前一交易日同一时刻累计成交量比较，避免用盘中量与昨日全天量直接比较。</p>",
            "<p>本报告为规则初筛，不是买卖指令；参数尚未完成历史回测。</p>"]
    if candidates:
        html.append("<h3>候选股票</h3>")
        for i, c in enumerate(candidates, 1):
            cid = f"chart_{c['code']}"
            html.append(f"<h4>{i}. {c['code']} {c['name']}｜类型 {'/'.join(c['types'])}</h4>")
            html.append(f"<p>收盘价 {c['close']:.2f}｜MA5 {c['ma5']:.2f}｜乖离 {c['ma5_deviation_pct']:.2f}%｜同时间量比 {c['volume_ratio_same_time']:.2f}｜昨量/前5日均量 {c['prev_volume_vs_prev5_avg']:.2f}｜收盘位置 {c['close_position']:.2f}</p>")
            html.append(f"<p>{c['pattern']}</p><img src='cid:{cid}' style='max-width:100%;height:auto'>")
            plain.append(f"{i}. {c['code']} {c['name']} {','.join(c['types'])} close={c['close']:.2f} volume_ratio={c['volume_ratio_same_time']:.2f}")
    else:
        html.append("<h3>今日没有股票满足全部筛选条件</h3>")
        plain.append("今日没有股票满足全部筛选条件。")
    html.append(f"<p>数据状态：{report['status']}；未获取目标K线：{report['missing_target_bars']}。</p>")
    alt.attach(MIMEText("\n".join(plain), "plain", "utf-8"))
    alt.attach(MIMEText("\n".join(html), "html", "utf-8"))
    for c in candidates:
        p = make_chart(c, trade_date)
        image = MIMEImage(p.read_bytes(), _subtype="png")
        image.add_header("Content-ID", f"<chart_{c['code']}>")
        image.add_header("Content-Disposition", "inline", filename=p.name)
        msg.attach(image)
    context = ssl.create_default_context()
    if port == 465:
        with smtplib.SMTP_SSL(host, port, context=context, timeout=20) as server:
            server.login(user, password); server.sendmail(user, recipients, msg.as_string())
    else:
        with smtplib.SMTP(host, port, timeout=20) as server:
            server.ehlo(); server.starttls(context=context); server.login(user, password)
            server.sendmail(user, recipients, msg.as_string())
    return "SENT"

def main():
    wait_until()
    now = datetime.now(BJ)
    trade_date = now.strftime("%Y-%m-%d")
    started = time.monotonic()
    stocks = read_universe()
    daily = read_daily_history()
    print(f"Starting STAR 5m collection: {len(stocks)} stocks; {trade_date} {now.strftime('%H:%M:%S')}", flush=True)
    results = []
    errors = []
    with cf.ThreadPoolExecutor(max_workers=16) as pool:
        future_map = {pool.submit(fetch_bars, s, trade_date): s for s in stocks}
        for i, f in enumerate(cf.as_completed(future_map), 1):
            s = future_map[f]
            try:
                results.append(f.result())
            except Exception as e:
                errors.append({"code": s["code"], "error": repr(e)[:180]})
            if i % 100 == 0 or i == len(future_map):
                print(f"Progress {i}/{len(future_map)}", flush=True)
    target_time, valid_count, interval_counts = choose_target(results, trade_date)
    candidates = []
    reasons = defaultdict(int)
    missing_target_codes = []
    for stock, bars in results:
        hist = daily.get(stock["sec_code"])
        item, reason = evaluate(stock, bars, hist, trade_date, target_time)
        reasons[reason] += 1
        if reason == "missing_target_bar":
            missing_target_codes.append({"code": stock["code"], "name": stock["name"]})
        if item:
            candidates.append(item)
    coverage = valid_count / max(len(stocks), 1)
    fetch_diags = [s.get("_fetch_diag", {}) for s, _ in results]
    raw_rows_total = sum(d.get("raw_rows", 0) for d in fetch_diags)
    parsed_rows_total = sum(d.get("parsed_rows", 0) for d in fetch_diags)
    parse_error_total = sum(len(d.get("parse_errors", [])) for d in fetch_diags)
    empty_response_count = sum(1 for d in fetch_diags if d.get("raw_rows", 0) == 0)
    diagnostic_samples = [d for d in fetch_diags if d.get("raw_rows", 0) > 0][:5]
    candidates.sort(key=lambda x: (0 if "A" in x["types"] else 1, -x["volume_ratio_same_time"]))
    candidates = candidates[:10]
    status = "PASS" if coverage >= MIN_COVERAGE and not errors else "DATA_INCOMPLETE"
    report = {
        "trade_date": trade_date, "target_bar_end_time": target_time,
        "target_interval": f"{(datetime.strptime(target_time,'%H:%M')-timedelta(minutes=5)).strftime('%H:%M')}-{target_time}",
        "started_at_beijing": now.isoformat(), "universe_count": len(stocks),
        "strategy_eligible_count": sum(1 for s in stocks if s.get("strategy_eligible")),
        "valid_target_bars": valid_count, "coverage": round(coverage, 4),
        "raw_5m_rows_total": raw_rows_total, "parsed_5m_rows_total": parsed_rows_total,
        "timestamp_parse_error_sample_count": parse_error_total,
        "empty_5m_response_count": empty_response_count,
        "fetch_diagnostic_samples": diagnostic_samples,
        "missing_target_bars": len(stocks)-valid_count, "request_errors": len(errors),
        "interval_coverage_counts": interval_counts, "status": status,
        "candidate_count": len(candidates) if status == "PASS" else 0,
        "candidate_reason_counts": dict(reasons), "missing_target_codes": missing_target_codes,
        "elapsed_seconds": round(time.monotonic()-started, 2),
        "data_source": "Tencent Finance native 5-minute K-line; universe: BaoStock-validated active STAR list",
        "volume_ratio_definition": "today cumulative 5-minute volume through target bar / previous trading day's cumulative 5-minute volume through same time",
        "strategy_parameters": P, "errors_sample": errors[:30],
        "risk_note": "规则初筛，不构成买卖建议；当前参数尚未完成无未来函数历史回测，需人工复核。"
    }
    if status != "PASS":
        candidates = []
    (OUT / "star_afternoon_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    pd.DataFrame([{k:v for k,v in c.items() if k!="daily_history"} for c in candidates]).to_csv(
        OUT / "star_afternoon_candidates.csv", index=False, encoding="utf-8-sig")
    md = [f"# 科创板尾盘形态筛选报告 {trade_date}", "",
          f"- 目标K线：{report['target_interval']}（标签 {target_time}）",
          f"- 股票池：{len(stocks)}；有效目标K线：{valid_count}；覆盖率：{coverage:.2%}",
          f"- 5分钟原始行数：{raw_rows_total}；解析成功行数：{parsed_rows_total}；空响应股票数：{empty_response_count}",
          f"- 数据状态：{status}；候选数：{len(candidates)}",
          f"- 采集与分析耗时：{report['elapsed_seconds']} 秒",
          "- 量比：当日截至目标K线的累计成交量 / 前一交易日同一时刻累计成交量。",
          "- 策略：沿用 config.json 中 A/B 规则参数；不为了凑数降低条件。",
          "- 风险：规则初筛，不构成买卖建议；参数尚未完成历史回测。", "", "## 候选"]
    for c in candidates:
        md.append(f"- {c['code']} {c['name']}｜{'/'.join(c['types'])}｜收盘 {c['close']:.2f}｜MA5 {c['ma5']:.2f}｜同时间量比 {c['volume_ratio_same_time']:.2f}")
    if not candidates: md.append("- 无符合条件股票，或本次数据覆盖不完整。")
    (OUT / "star_afternoon_report.md").write_text("\n".join(md)+"\n", encoding="utf-8")
    email_enabled = os.getenv("ENABLE_EMAIL", "false").lower() == "true"
    if email_enabled:
        try:
            email_status = send_email(report, candidates, trade_date, target_time, coverage)
        except Exception as exc:
            email_status = "FAILED:" + repr(exc)
    else:
        email_status = "NOT_SENT_EMAIL_DISABLED"
    report["email_status"] = email_status
    (OUT / "star_afternoon_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
    print("EMAIL_STATUS=" + email_status, flush=True)
    if email_enabled and email_status != "SENT":
        raise SystemExit("Email delivery failed or secrets are missing: " + email_status)
    if status != "PASS":
        raise SystemExit("Data coverage incomplete; no recommendations emailed.")
if __name__ == "__main__":
    main()
