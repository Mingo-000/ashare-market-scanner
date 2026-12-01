#!/usr/bin/env python3
# Replay validation revision: scanner parameter mapping fixed in scan_star_afternoon.py.
"""Historical, point-in-time replay of the STAR afternoon 5-minute strategy."""
import concurrent.futures as cf
import csv, json, os, smtplib, ssl, time
from collections import defaultdict
from email.mime.application import MIMEApplication
from email.mime.image import MIMEImage
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
import pandas as pd
os.environ.setdefault("BOARD", "star")
import baostock as bs
from fetch_board_history import fetch_stock_rows
import scan_star_afternoon as base

DATES = [x.strip() for x in os.getenv("HISTORICAL_DATES", "2026-11-20,2026-11-23,2026-11-24,2026-11-25").split(",") if x.strip()]
BASE_OUT = base.OUT
base.SKIP_WAIT = True
base.TARGET_MODE = os.getenv("TARGET_MODE", "14:45")
MIN_COVERAGE = 0.98

def perf_metrics(code, entry, all_daily, trade_date):
    g = all_daily.get(code)
    result = {"next_1d_pct": None, "next_3d_pct": None, "next_5d_pct": None,
              "next5_max_gain_pct": None, "next5_max_drawdown_pct": None,
              "forward_sessions_available": 0}
    if g is None:
        return result
    future = g[g["date"] > pd.Timestamp(trade_date)].sort_values("date").head(5)
    result["forward_sessions_available"] = len(future)
    for n in (1, 3, 5):
        if len(future) >= n:
            result[f"next_{n}d_pct"] = round((float(future.iloc[n-1]["close"]) / entry - 1) * 100, 3)
    if len(future):
        result["next5_max_gain_pct"] = round((float(future["high"].max()) / entry - 1) * 100, 3)
        result["next5_max_drawdown_pct"] = round((float(future["low"].min()) / entry - 1) * 100, 3)
    return result

def stats_for(candidates, key):
    vals = [c[key] for c in candidates if c.get(key) is not None]
    return {"n": len(vals), "positive_rate_pct": round(sum(v > 0 for v in vals) / len(vals) * 100, 2) if vals else None,
            "mean_return_pct": round(sum(vals) / len(vals), 3) if vals else None}

def send_report(report, candidates, screen_df, trade_date, outdir):
    required = ["SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD", "EMAIL_TO"]
    missing = [k for k in required if not os.getenv(k)]
    if missing:
        return "NOT_SENT_MISSING_SECRETS:" + ",".join(missing)
    recipients = [x.strip() for x in os.environ["EMAIL_TO"].split(",") if x.strip()]
    msg = MIMEMultipart("related")
    msg["Subject"] = f"科创板尾盘策略历史回放｜{trade_date}｜{report['status']}"
    msg["From"] = os.environ["SMTP_USER"]
    msg["To"] = ", ".join(recipients)
    alt = MIMEMultipart("alternative"); msg.attach(alt)
    lines = [
        f"<h2>科创板尾盘策略历史回放｜{trade_date}</h2>",
        f"<p>目标5分钟K线：14:40–14:45；股票池 {report['universe_count']}；有效目标K线 {report['valid_target_bars']}；覆盖率 {report['coverage']:.2%}；状态 <b>{report['status']}</b>。</p>",
        f"<p>候选数：{len(candidates)}。筛选使用截至当日14:45的数据；后续日线仅用于结果评估，不参与选股。</p>",
        "<h3>后续表现统计</h3><table border='1' cellpadding='5'><tr><th>类别</th><th>指标</th><th>样本数</th><th>正收益率</th><th>平均收益</th></tr>"
    ]
    for typ in ("ALL", "A", "B"):
        subset = candidates if typ == "ALL" else [c for c in candidates if typ in c["types"]]
        for key, label in (("next_1d_pct","次日收盘"),("next_3d_pct","3日收盘"),("next_5d_pct","5日收盘")):
            st = stats_for(subset, key)
            lines.append(f"<tr><td>{typ}</td><td>{label}</td><td>{st['n']}</td><td>{st['positive_rate_pct'] if st['positive_rate_pct'] is not None else 'N/A'}%</td><td>{st['mean_return_pct'] if st['mean_return_pct'] is not None else 'N/A'}%</td></tr>")
    lines.append("</table><p>最大涨幅/回撤按信号价至随后最多5个交易日的最高/最低价计算；若未来数据不足5日，会标明实际可用交易日数。</p>")
    if candidates:
        lines.append("<h3>候选及日K图</h3>")
        for i,c in enumerate(candidates,1):
            cid=f"chart_{trade_date}_{c['code']}"
            lines.append(f"<h4>{i}. {c['code']} {c['name']}｜{'/'.join(c['types'])}</h4>")
            lines.append(f"<p>信号价 {c['close']:.2f}｜MA5 {c['ma5']:.2f}｜同时间量比 {c['volume_ratio_same_time']:.2f}｜次日 {c.get('next_1d_pct')}%｜3日 {c.get('next_3d_pct')}%｜5日 {c.get('next_5d_pct')}%｜未来可用 {c['forward_sessions_available']}日</p>")
            lines.append(f"<img src='cid:{cid}' style='max-width:100%;height:auto'>")
    else:
        lines.append("<p>本次没有符合规则的候选股。</p>")
    lines.append("<p><b>风险提示：</b>这是历史规则筛选结果，不代表未来收益；未计入交易成本、滑点、涨跌停不可成交等因素，不构成买卖建议。</p>")
    alt.attach(MIMEText("历史回放报告，详情请查看HTML邮件及CSV附件。", "plain", "utf-8"))
    alt.attach(MIMEText("".join(lines), "html", "utf-8"))
    for c in candidates:
        p=base.make_chart(c, trade_date)
        im=MIMEImage(p.read_bytes(), _subtype="png")
        im.add_header("Content-ID", f"<chart_{trade_date}_{c['code']}>")
        im.add_header("Content-Disposition", "inline", filename=p.name)
        msg.attach(im)
    for filename in (f"star_screening_{trade_date}.csv", f"star_candidates_{trade_date}.csv"):
        part=MIMEApplication((outdir/filename).read_bytes(), _subtype="csv")
        part.add_header("Content-Disposition","attachment",filename=filename)
        msg.attach(part)
    host,port=os.environ["SMTP_HOST"],int(os.environ["SMTP_PORT"])
    ctx=ssl.create_default_context()
    if port==465:
        with smtplib.SMTP_SSL(host,port,context=ctx,timeout=30) as server:
            server.login(os.environ["SMTP_USER"],os.environ["SMTP_PASSWORD"]); server.sendmail(os.environ["SMTP_USER"],recipients,msg.as_string())
    else:
        with smtplib.SMTP(host,port,timeout=30) as server:
            server.ehlo(); server.starttls(context=ctx); server.login(os.environ["SMTP_USER"],os.environ["SMTP_PASSWORD"])
            server.sendmail(os.environ["SMTP_USER"],recipients,msg.as_string())
    return "SENT"

def run_one(trade_date, stocks, all_daily):
    outdir=BASE_OUT/"historical"/trade_date
    outdir.mkdir(parents=True,exist_ok=True)
    base.OUT=outdir
    started=time.monotonic()
    results=[]; errors=[]
    with cf.ThreadPoolExecutor(max_workers=16) as pool:
        fmap={pool.submit(base.fetch_bars,s,trade_date):s for s in stocks}
        for i,f in enumerate(cf.as_completed(fmap),1):
            stock=fmap[f]
            try: results.append(f.result())
            except Exception as exc: errors.append({"code":stock["code"],"error":repr(exc)[:200]})
            if i%100==0 or i==len(fmap): print(f"{trade_date}: fetched {i}/{len(fmap)}",flush=True)
    target,valid,intervals=base.choose_target(results,trade_date)
    candidates=[]; screening=[]; reasons=defaultdict(int)
    for stock,bars in results:
        full_hist=all_daily.get(stock["sec_code"])
        past=full_hist[full_hist["date"]<pd.Timestamp(trade_date)].copy() if full_hist is not None else None
        item,reason=base.evaluate(stock,bars,past,trade_date,target)
        reasons[reason]+=1
        screening.append({"trade_date":trade_date,"code":stock["code"],"name":stock["name"],"target_time":target,
                          "result":reason,"has_target_bar":reason!="missing_target_bar"})
        if item:
            item.update(perf_metrics(stock["sec_code"],item["close"],all_daily,trade_date))
            candidates.append(item)
    coverage=valid/max(len(stocks),1)
    status="PASS" if coverage>=MIN_COVERAGE and not errors else "DATA_INCOMPLETE"
    candidates.sort(key=lambda x:(0 if "A" in x["types"] else 1,-x["volume_ratio_same_time"]))
    if status!="PASS": candidates=[]
    cand_rows=[]
    for c in candidates:
        cand_rows.append({k:v for k,v in c.items() if k!="daily_history"})
    screen_df=pd.DataFrame(screening)
    screen_path=outdir/f"star_screening_{trade_date}.csv"
    cand_path=outdir/f"star_candidates_{trade_date}.csv"
    screen_df.to_csv(screen_path,index=False,encoding="utf-8-sig")
    pd.DataFrame(cand_rows).to_csv(cand_path,index=False,encoding="utf-8-sig")
    report={"trade_date":trade_date,"target_interval":"14:40-14:45","target_bar_end_time":target,
            "universe_count":len(stocks),"valid_target_bars":valid,"coverage":round(coverage,4),
            "request_errors":len(errors),"errors_sample":errors[:30],"status":status,"candidate_count":len(candidates),
            "reason_counts":dict(reasons),"elapsed_seconds":round(time.monotonic()-started,2),
            "data_source":"Tencent native m5 history (max 640 bars per symbol); BaoStock-validated STAR universe and daily history",
            "no_lookahead":"Selection daily history truncated strictly before trade_date; 5m bars restricted to trade_date through target time. Forward daily data used only for evaluation.",
            "performance":{"ALL":{k:stats_for(candidates,k) for k in ("next_1d_pct","next_3d_pct","next_5d_pct")},
                           "A":{k:stats_for([c for c in candidates if "A" in c["types"]],k) for k in ("next_1d_pct","next_3d_pct","next_5d_pct")},
                           "B":{k:stats_for([c for c in candidates if "B" in c["types"]],k) for k in ("next_1d_pct","next_3d_pct","next_5d_pct")}}}
    (outdir/f"star_historical_report_{trade_date}.json").write_text(json.dumps(report,ensure_ascii=False,indent=2,default=str),encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False),flush=True)
    mail=send_report(report,candidates,screen_df,trade_date,outdir)
    report["email_status"]=mail
    (outdir/f"star_historical_report_{trade_date}.json").write_text(json.dumps(report,ensure_ascii=False,indent=2,default=str),encoding="utf-8")
    print(f"{trade_date} EMAIL_STATUS={mail}",flush=True)
    if mail.startswith("FAILED"): raise RuntimeError(mail)

def load_extended_daily(stocks):
    """Load pre-window daily history from BaoStock; same unadjusted basis as repository data."""
    login=bs.login()
    if login.error_code!="0":
        raise RuntimeError("BaoStock login failed: "+login.error_msg)
    rows=[]; errors=[]
    try:
        for i,stock in enumerate(stocks,1):
            data,error,_=fetch_stock_rows(stock["sec_code"],"2026-10-01","2026-11-19")
            # Extra isolated retries: a single transient BaoStock socket reset
            # should not invalidate an otherwise complete 607-stock history load.
            for retry in range(1,4):
                if not error:
                    break
                print(f"Retry BaoStock daily {stock['sec_code']} attempt {retry}/3: {error}",flush=True)
                try:
                    bs.logout()
                except Exception:
                    pass
                time.sleep(retry * 2)
                login=bs.login()
                if login.error_code!="0":
                    error="re-login failed: "+login.error_msg
                    continue
                data,error,_=fetch_stock_rows(stock["sec_code"],"2026-10-01","2026-11-19")
            if error:
                errors.append({"code":stock["sec_code"],"error":error})
            else:
                for r in data or []:
                    try:
                        rows.append({"date":r["date"],"code":stock["sec_code"],"open":float(r["open"]),
                                     "high":float(r["high"]),"low":float(r["low"]),"close":float(r["close"]),
                                     "volume":float(r["volume"])})
                    except (ValueError,KeyError):
                        continue
            if i%100==0 or i==len(stocks):
                print(f"BaoStock daily history {i}/{len(stocks)}; rows={len(rows)} errors={len(errors)}",flush=True)
    finally:
        bs.logout()
    if errors:
        raise RuntimeError(f"BaoStock historical daily retrieval failed for {len(errors)} stocks; sample={errors[:10]}")
    old=pd.DataFrame(rows)
    old["date"]=pd.to_datetime(old["date"],errors="coerce")
    return old.dropna(subset=["date"])

def main():
    pending_dates=[]
    for date in DATES:
        prior=BASE_OUT/"historical"/date/f"star_historical_report_{date}.json"
        if prior.exists():
            try:
                saved=json.loads(prior.read_text(encoding="utf-8"))
                if saved.get("email_status")=="SENT":
                    print(f"{date}: already completed and emailed; skipping duplicate send",flush=True)
                    continue
            except Exception:
                pass
        pending_dates.append(date)
    if not pending_dates:
        print("All requested historical reports are already complete and emailed.",flush=True)
        return
    stocks=base.read_universe()
    print(f"Loading extended pre-signal daily history for {len(stocks)} STAR stocks",flush=True)
    old=load_extended_daily(stocks)
    current=base.read_daily_history()
    current_df=pd.concat([g.assign(code=code) for code,g in current.items()],ignore_index=True)
    all_df=pd.concat([old,current_df],ignore_index=True)
    all_df["date"]=pd.to_datetime(all_df["date"],errors="coerce")
    all_df=all_df.sort_values(["code","date"]).drop_duplicates(["code","date"],keep="last")
    all_daily={code:g.reset_index(drop=True) for code,g in all_df.groupby("code")}
    for date in pending_dates:
        run_one(date,stocks,all_daily)

if __name__=="__main__": main()
