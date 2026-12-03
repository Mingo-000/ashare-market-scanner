#!/usr/bin/env python3
"""Four-board A/B strategy scan with staged diagnostics and temporary validation CSV."""
import concurrent.futures as cf
import csv, json, os, smtplib, ssl, time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
import requests
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

ROOT=Path(__file__).resolve().parent
OUT=ROOT/"output"; OUT.mkdir(exist_ok=True)
BJ=timezone(timedelta(hours=8))
CFG=json.loads((ROOT/"config.json").read_text(encoding="utf-8"))
P=CFG["params"]
BOARDS={"main_sh":"沪市主板","main_sz":"深市主板","chinext":"创业板","star":"科创板"}
URL="https://ifzq.gtimg.cn/appstock/app/kline/mkline"
HEADERS={"User-Agent":"Mozilla/5.0","Referer":"https://gu.qq.com/","Accept":"application/json,text/plain,*/*"}
TIMEOUT=(5,12); MIN_COVERAGE=1.0; TARGET_TIME=os.getenv("TARGET_TIME","14:45")
DIAG_FIELDS=["board_name","code","name","bar_time","bar_open","bar_high","bar_low","bar_close","bar_volume",
 "session_open","session_high","session_low","session_close","today_cum_volume_to_1445","today_cum_volume_raw","intraday_volume_factor",
 "previous_day_full_volume","today_vs_previous_day_volume_multiple","previous_3day_avg_volume","yesterday_vs_previous_3day_avg_multiple","ma5","ma5_deviation_pct",
 "lower_shadow_ratio","upper_shadow_ratio","close_position","base_pass","pattern_A_pass","pattern_B_pass","final_candidate","first_failed_filter"]

def load_universe(board):
    f=ROOT/f"data/boards/{board}/universe.csv"
    d=pd.read_csv(f,dtype=str,encoding="utf-8-sig").fillna("")
    d=d[d["board"].eq(board)].drop_duplicates("code")
    rows=[]
    for _,r in d.iterrows():
        sec=str(r["code"]).strip(); code=sec.split(".")[-1]
        if code and code.isdigit(): rows.append({"code":code,"name":str(r["name"]).strip(),"sec_code":sec,"board":board})
    if len(rows)<100: raise RuntimeError(f"{board}: universe unexpectedly small ({len(rows)})")
    return sorted(rows,key=lambda x:x["code"])

def load_history(board):
    files=sorted((ROOT/f"data/boards/{board}/daily").glob("*.csv"))
    if not files: raise RuntimeError(f"{board}: no daily history CSV files")
    d=pd.concat([pd.read_csv(f,dtype={"code":str},encoding="utf-8-sig") for f in files],ignore_index=True)
    d["date"]=pd.to_datetime(d["date"],errors="coerce")
    for c in ("open","high","low","close","volume"): d[c]=pd.to_numeric(d[c],errors="coerce")
    d=d.dropna(subset=["date","open","high","low","close","volume"])
    d=d.sort_values(["code","date"]).drop_duplicates(["code","date"],keep="last")
    return {str(k):g.reset_index(drop=True) for k,g in d.groupby("code")}

def parse_time(v):
    s=str(v).strip()
    for fmt in ("%Y%m%d%H%M","%Y%m%d %H:%M","%Y-%m-%d %H:%M:%S","%Y-%m-%d %H:%M"):
        try:return datetime.strptime(s,fmt)
        except ValueError:pass
    raise ValueError(f"unsupported timestamp {s!r}")

def fetch(stock,trade_date):
    sym=("sh" if stock["sec_code"].startswith("sh.") else "sz")+stock["code"]
    last_error=None
    for attempt in range(4):
        try:
            r=requests.get(URL,params={"param":f"{sym},m5,,,640"},headers=HEADERS,timeout=TIMEOUT)
            r.raise_for_status(); node=(r.json().get("data",{}).get(sym,{}) or {})
            raw=node.get("m5",[]) or []; bars=[]; bad=0
            for x in raw:
                try:
                    if not isinstance(x,(list,tuple)) or len(x)<6: raise ValueError("short row")
                    bars.append({"dt":parse_time(x[0]),"open":float(x[1]),"close":float(x[2]),
                                 "high":float(x[3]),"low":float(x[4]),"volume":float(x[5])})
                except Exception: bad+=1
            bars.sort(key=lambda z:z["dt"])
            target_ok=any(b["dt"].strftime("%Y-%m-%d")==trade_date and
                          b["dt"].strftime("%H:%M")==TARGET_TIME for b in bars)
            if not target_ok:
                raise RuntimeError(f"target {TARGET_TIME} bar not available for {trade_date}")
            return stock,bars,{"raw":len(raw),"parsed":len(bars),"bad":bad,"attempts":attempt+1}
        except Exception as exc:
            last_error=repr(exc)
            if attempt<3:
                time.sleep(0.6*(attempt+1))
    raise RuntimeError(f"{stock['code']} failed after 4 attempts (3 retries): {last_error}")

def evaluate(stock,bars,hist,trade_date):
    day=[b for b in bars if b["dt"].strftime("%Y-%m-%d")==trade_date and b["dt"].strftime("%H:%M")<=TARGET_TIME]
    target=[b for b in day if b["dt"].strftime("%H:%M")==TARGET_TIME]
    if not target:return None,"missing_target_bar"
    if hist is None:return None,"insufficient_daily_history"
    # Historical replay must never use daily bars from the target date or later.
    hist=hist[pd.to_datetime(hist["date"],errors="coerce") < pd.Timestamp(trade_date)].copy()
    if len(hist)<5:return None,"insufficient_daily_history"
    hist=hist.sort_values("date").reset_index(drop=True)
    prev=hist.iloc[-1]; prev_date=prev["date"].strftime("%Y-%m-%d")
    t=target[-1]; op=day[0]["open"]; hi=max(x["high"] for x in day); lo=min(x["low"] for x in day); cl=t["close"]
    today_vol_raw=sum(x["volume"] for x in day)
    # BaoStock daily volume is shares. Tencent 5m volume is lots for non-STAR A shares,
    # while STAR 688/689 minute volume is already shares; normalize to shares before ratios.
    volume_factor=1 if stock["board"]=="star" else 100
    today_vol=today_vol_raw*volume_factor
    if hi<=lo:return None,"invalid_intraday_range"
    previous_day_volume=float(prev["volume"])
    yesterday_prev3=float(hist["volume"].iloc[:-1].tail(3).mean())
    if previous_day_volume<=0 or yesterday_prev3<=0 or today_vol<=0:return None,"invalid_intraday_or_history_volume"
    vol_multiple=today_vol/previous_day_volume
    prev_shrink=previous_day_volume/yesterday_prev3
    ma5=(float(hist["close"].tail(4).sum())+cl)/5
    dev=(cl/ma5-1)*100 if ma5>0 else 999
    rng=hi-lo; pos=(cl-lo)/rng
    lower=(min(op,cl)-lo)/rng
    upper=(hi-max(op,cl))/rng
    tests=[
      ("阳线（截至14:45收盘>当日开盘）",cl>op),
      ("收盘高于昨收",cl>float(prev["close"])),
      ("当日截至采集时间累计成交量/前一交易日全天成交量1.1–3.5倍",P["today_vs_prevday_min"]<=vol_multiple<=P["today_vs_prevday_max"]),
      ("昨日成交量/此前3个交易日全天均量≤0.85",prev_shrink<=P["yesterday_volume_ratio_max"]),
      ("MA5乖离率0%–6%",P["ma5_deviation_min"]<=dev<=P["ma5_deviation_max"]),
      ("上影线比例≤45%",upper<=P["upper_shadow_ratio_max"]),
      ("收盘价高于当日最低价",cl>lo),
    ]
    first_failed=next((name for name,ok in tests if not ok),"")
    base=not first_failed
    ah=hist.tail(5); bh=hist.tail(5)
    weak=(len(ah)==5 and ah["close"].iloc[-1]<ah["close"].iloc[0] and ah["volume"].tail(2).mean()<ah["volume"].head(3).mean())
    a_pass=bool(base and weak and pos>=P["close_position_a_min"])
    brange=(bh["high"].max()-bh["low"].min())/max(bh["close"].mean(),0.01)*100 if len(bh)==5 else 999
    contract=(len(bh)==5 and bh["volume"].tail(2).mean()<bh["volume"].head(3).mean())
    b_pass=bool(base and brange<=P["b_range_max_pct"] and contract and cl>=bh["close"].mean() and pos>=P["close_position_b_min"])
    types=(["A"] if a_pass else [])+(["B"] if b_pass else [])
    if base and not types:first_failed="A/B形态条件未通过"
    rec={"board":stock["board"],"board_name":BOARDS[stock["board"]],"code":stock["code"],"name":stock["name"],
      "bar_time":trade_date+" "+TARGET_TIME,"bar_open":t["open"],"bar_high":t["high"],"bar_low":t["low"],
      "bar_close":t["close"],"bar_volume":t["volume"]*volume_factor,"bar_volume_raw":t["volume"],"intraday_volume_factor":volume_factor,"session_open":op,"session_high":hi,"session_low":lo,
      "session_close":cl,"today_cum_volume_to_1445":today_vol,"today_cum_volume_raw":today_vol_raw,"intraday_volume_factor":volume_factor,"today_vs_previous_day_volume_multiple":vol_multiple,"previous_day_full_volume":previous_day_volume,"yesterday_close":float(prev["close"]),
      "previous_3day_avg_volume":yesterday_prev3,"yesterday_vs_previous_3day_avg_multiple":prev_shrink,
      "ma5":ma5,"ma5_deviation_pct":dev,"lower_shadow_ratio":lower,"upper_shadow_ratio":upper,
      "close_position":pos,"base_pass":base,"pattern_A_pass":a_pass,"pattern_B_pass":b_pass,
      "final_candidate":bool(types),"first_failed_filter":first_failed,
      "types":types,"pattern":"；".join((["A类：近期走弱缩量后探底回升"] if a_pass else [])+(["B类：区间缩量整理后转强"] if b_pass else []))}
    return rec,("candidate" if types else (first_failed or "base_filter_not_met"))


def fetch_daily_chart_history(stock, trade_date):
    """Fetch ~3 calendar months of daily OHLCV, ending no later than the scan date."""
    sym=("sh" if stock["sec_code"].startswith("sh.") else "sz")+stock["code"]
    url="https://web.ifzq.gtimg.cn/appstock/app/fqkline/get"
    r=requests.get(url,params={"param":f"{sym},day,,,120,qfq"},headers=HEADERS,timeout=(8,20))
    r.raise_for_status()
    node=(r.json().get("data",{}).get(sym,{}) or {})
    raw=node.get("qfqday") or node.get("day") or []
    rows=[]
    cutoff=pd.Timestamp(trade_date)
    for x in raw:
        try:
            dt=pd.to_datetime(x[0],errors="raise")
            if dt>cutoff: continue
            rows.append({"date":dt,"open":float(x[1]),"close":float(x[2]),
                         "high":float(x[3]),"low":float(x[4]),"volume":float(x[5])})
        except Exception:
            continue
    d=pd.DataFrame(rows).drop_duplicates("date").sort_values("date")
    if d.empty: raise RuntimeError(f"No daily chart bars for {sym} through {trade_date}")
    d=d[d["date"]>=cutoff-pd.DateOffset(months=3)].copy()
    if len(d)<30: raise RuntimeError(f"Only {len(d)} daily bars in three-month chart window for {sym}")
    for n in (5,10,20,60): d[f"ma{n}"]=d["close"].rolling(n,min_periods=n).mean()
    return d

def save_candidate_chart(stock, rec, trade_date):
    d=fetch_daily_chart_history(stock,trade_date)
    folder=OUT/"charts"; folder.mkdir(parents=True,exist_ok=True)
    filename=f'{stock["board"]}_{stock["code"]}_daily_3m.png'; path=folder/filename
    fig,(ax,volax)=plt.subplots(2,1,figsize=(13,8),sharex=True,gridspec_kw={"height_ratios":[3,1]})
    xs=list(range(len(d)))
    for i,row in enumerate(d.itertuples(index=False)):
        up=row.close>=row.open
        color="#e60000" if up else "#00a32a"
        ax.vlines(i,row.low,row.high,color=color,linewidth=0.9)
        bottom=min(row.open,row.close); height=max(abs(row.close-row.open),0.001)
        ax.add_patch(Rectangle((i-0.32,bottom),0.64,height,
                               facecolor="white" if up else color,
                               edgecolor=color,linewidth=0.9))
        volax.bar(i,row.volume,width=0.64,
                  facecolor="white" if up else color,
                  edgecolor=color,linewidth=0.9)
    for n in (5,10,20,60):
        ax.plot(xs,d[f"ma{n}"],linewidth=0.9,label=f"MA{n}")
    ax.axvline(len(d)-1,color="#555555",linestyle="--",linewidth=0.9,label="选股日")
    ax.set_title(f'{rec["code"]} {rec["name"]}｜近3个月日线｜选股日 {trade_date}｜形态 {"/".join(rec["types"])}')
    ax.set_ylabel("价格"); ax.grid(True,alpha=.18); ax.legend(loc="upper left",ncol=5,fontsize=8)
    volax.set_ylabel("成交量"); step=max(1,len(d)//9)
    volax.set_xticks(xs[::step]); volax.set_xticklabels([x.strftime("%m-%d") for x in d["date"].iloc[::step]],rotation=0)
    volax.grid(True,axis="y",alpha=.18)
    fig.tight_layout(); fig.savefig(path,dpi=145); plt.close(fig)
    return f"charts/{filename}"

def scan_board(board,trade_date):
    start=time.monotonic(); stocks=load_universe(board); daily=load_history(board)
    results=[]; errors=[]
    with cf.ThreadPoolExecutor(max_workers=12) as pool:
        fm={pool.submit(fetch,s,trade_date):s for s in stocks}
        for f in cf.as_completed(fm):
            s=fm[f]
            try:results.append(f.result())
            except Exception as e:errors.append({"code":s["code"],"error":repr(e)[:160]})
    valid=sum(any(b["dt"].strftime("%Y-%m-%d %H:%M")==f"{trade_date} {TARGET_TIME}" for b in bars) for _,bars,_ in results)
    rows=[]; candidates=[]; all_stock_rows=[]; raw=sum(d["raw"] for _,_,d in results); parsed=sum(d["parsed"] for _,_,d in results); bad=sum(d["bad"] for _,_,d in results)
    stage_names=["目标K线有效","阳线","收盘高于昨收","当日截至采集时间累计成交量/前一交易日全天成交量1.1–3.5倍","昨日成交量/此前3个交易日全天均量≤0.85","MA5乖离率0%–6%","上影线≤45%","收盘价高于当日最低价","A/B形态通过"]
    counts={k:0 for k in stage_names}; counts["股票池总数"]=len(stocks)
    reasons=defaultdict(int)
    for s,bars,_ in results:
        rec,reason=evaluate(s,bars,daily.get(s["sec_code"]),trade_date)
        reasons[reason]+=1
        if rec:
            all_stock_rows.append({**rec,"screening_result":reason})
        else:
            all_stock_rows.append({"board":board,"board_name":BOARDS[board],"code":s["code"],"name":s["name"],"bar_time":trade_date+" "+TARGET_TIME,"final_candidate":False,"screening_result":reason,"first_failed_filter":reason})
        if rec:
            rows.append(rec)
            checks=[
              ("阳线",rec["session_close"]>rec["session_open"]),
              ("收盘高于昨收",rec["session_close"]>rec["yesterday_close"]),
              ("当日截至采集时间累计成交量/前一交易日全天成交量1.1–3.5倍",P["today_vs_prevday_min"]<=rec["today_vs_previous_day_volume_multiple"]<=P["today_vs_prevday_max"]),
              ("昨日成交量/此前3个交易日全天均量≤0.85",rec["yesterday_vs_previous_3day_avg_multiple"]<=P["yesterday_volume_ratio_max"]),
              ("MA5乖离率0%–6%",P["ma5_deviation_min"]<=rec["ma5_deviation_pct"]<=P["ma5_deviation_max"]),
              ("上影线≤45%",rec["upper_shadow_ratio"]<=P["upper_shadow_ratio_max"]),
              ("收盘价高于当日最低价",rec["session_close"]>rec["session_low"]),
              ("A/B形态通过",rec["final_candidate"])]
            alive=True
            for name,ok in checks:
                if alive and ok: counts[name]+=1
                else: alive=False
            if rec["final_candidate"]:
                try:
                    rec["chart_file"]=save_candidate_chart(s,rec,trade_date)
                except Exception as chart_error:
                    rec["chart_error"]=repr(chart_error)
                    rec["chart_file"]=""
                candidates.append(rec)
    coverage=valid/max(len(stocks),1); status="PASS" if coverage>=MIN_COVERAGE and not errors else "DATA_INCOMPLETE"
    if status!="PASS":candidates=[]
    candidates.sort(key=lambda x:(0 if "A" in x["types"] else 1,-x["today_vs_previous_day_volume_multiple"]))
    ordered=[("股票池总数",len(stocks)),("目标K线有效",valid)]
    for k in stage_names[1:]:ordered.append((k,counts[k]))
    return {"board":board,"board_name":BOARDS[board],"universe_count":len(stocks),"valid_target_bars":valid,
      "coverage":round(coverage,4),"raw_5m_rows":raw,"parsed_5m_rows":parsed,"timestamp_parse_errors":bad,
      "request_errors":len(errors),"errors_sample":errors[:10],"status":status,"candidate_count":len(candidates),
      "reason_counts":dict(reasons),"filter_stages":[{"filter":k,"passed":v,"eliminated":(ordered[i-1][1]-v if i>1 else len(stocks)-v)} for i,(k,v) in enumerate(ordered)],
      "elapsed_seconds":round(time.monotonic()-start,1),"candidates":candidates,"validation_rows":rows,"all_stock_rows":all_stock_rows}

def save_screening_csvs(report):
    all_path=OUT/"全市场逐股筛选结果.csv"
    candidate_path=OUT/"候选股票明细.csv"
    all_rows=[r for b in report["boards"] for r in b.get("all_stock_rows",[])]
    candidate_rows=[c for b in report["boards"] for c in b.get("candidates",[])]
    def write(path, rows):
        if not rows:
            rows=[{"message":"No screening rows"}]
        fields=[]
        for row in rows:
            for key in row:
                if key not in fields and not isinstance(row[key],(dict,list)):
                    fields.append(key)
        with path.open("w",encoding="utf-8-sig",newline="") as f:
            w=csv.DictWriter(f,fieldnames=fields,extrasaction="ignore"); w.writeheader()
            for row in rows:
                w.writerow({k:(";".join(map(str,v)) if isinstance(v,list) else v) for k,v in row.items() if k in fields})
    write(all_path,all_rows)
    write(candidate_path,candidate_rows)
    report["csv_attachments"]={"all_market":{"file":all_path.name,"rows":len(all_rows)},
                               "candidates":{"file":candidate_path.name,"rows":len(candidate_rows)}}
    return [all_path,candidate_path]

def send_email(report,csv_paths):
    required=["SMTP_HOST","SMTP_PORT","SMTP_USER","SMTP_PASSWORD","EMAIL_TO"]
    missing=[x for x in required if not os.getenv(x)]
    if missing:return "NOT_SENT_MISSING_SECRETS:"+",".join(missing)
    from email.mime.image import MIMEImage
    host=os.environ["SMTP_HOST"]; port=int(os.environ["SMTP_PORT"]); user=os.environ["SMTP_USER"]
    recipients=[x.strip() for x in os.environ["EMAIL_TO"].split(",") if x.strip()]
    d=report["trade_date"]
    msg=MIMEMultipart("mixed")
    msg["Subject"]=f"A股尾盘筛选｜三个月日线图｜{d}"
    msg["From"]=user; msg["To"]=", ".join(recipients)
    related=MIMEMultipart("related"); alt=MIMEMultipart("alternative")
    total=report["candidate_total"]
    plain=[f"A股尾盘筛选日期：{d}",f"全市场候选：{total}只。",
           "邮件正文仅展示候选股近三个月日线图；全市场逐股筛选结果和候选股明细请查看两个CSV附件。",
           "日线图截至选股日，包含OHLC、成交量及MA5/MA10/MA20/MA60。"]
    html=["<html><body style='font-family:-apple-system,BlinkMacSystemFont,Arial,sans-serif;font-size:14px;line-height:1.5'>",
          f"<h2>A股尾盘筛选｜{d}</h2>",
          f"<p>全市场候选：<b>{total}只</b>。邮件正文仅展示候选股近三个月日线图；全市场逐股筛选结果和候选股明细已分别作为CSV附件。</p>",
          "<p>图表为日K线（OHLC），含成交量、MA5/MA10/MA20/MA60；最右侧虚线为选股日，图表不包含选股日之后的数据。</p>"]
    images=[]
    for b in report["boards"]:
        html.append(f"<h3>{b['board_name']}｜{b['candidate_count']}只</h3>")
        if not b["candidates"]:
            html.append("<p>无候选股。</p>"); continue
        for c in b["candidates"]:
            chart=c.get("chart_file"); chart_path=(OUT/chart) if chart else None
            html.append(f"<h4>{c['code']} {c['name']}｜{'/'.join(c['types'])}</h4>")
            if chart_path and chart_path.is_file():
                cid=f"daily-{b['board']}-{c['code']}"
                html.append(f"<img src='cid:{cid}' alt='{c['code']} {c['name']} 三个月日线图' style='display:block;width:100%;max-width:820px;height:auto;margin:8px 0 22px'>")
                with chart_path.open("rb") as image_file: image_part=MIMEImage(image_file.read())
                image_part.add_header("Content-ID",f"<{cid}>")
                image_part.add_header("Content-Disposition","inline",filename=chart_path.name)
                images.append(image_part)
            else:
                html.append(f"<p>日线图生成失败：{c.get('chart_error','未生成图表')}</p>")
    html.append("<p>CSV附件：全市场逐股筛选结果.csv；候选股票明细.csv。</p></body></html>")
    alt.attach(MIMEText("\\n".join(plain),"plain","utf-8"))
    alt.attach(MIMEText("\\n".join(html),"html","utf-8"))
    related.attach(alt)
    for image_part in images: related.attach(image_part)
    msg.attach(related)
    for csv_path in csv_paths:
        with csv_path.open("rb") as f: part=MIMEApplication(f.read(),_subtype="csv")
        part.add_header("Content-Disposition","attachment",filename=csv_path.name)
        msg.attach(part)
    ctx=ssl.create_default_context()
    if port==465:
        with smtplib.SMTP_SSL(host,port,context=ctx,timeout=25) as smtp:
            smtp.login(user,os.environ["SMTP_PASSWORD"]); smtp.sendmail(user,recipients,msg.as_string())
    else:
        with smtplib.SMTP(host,port,timeout=25) as smtp:
            smtp.ehlo(); smtp.starttls(context=ctx); smtp.login(user,os.environ["SMTP_PASSWORD"])
            smtp.sendmail(user,recipients,msg.as_string())
    return f"SMTP_ACCEPTED_INLINE_DAILY_CHARTS:{len(images)}"

def write_reports(report):
    clean={k:v for k,v in report.items()}
    for b in clean["boards"]: b.pop("validation_rows",None)
    (OUT/"four_board_afternoon_report.json").write_text(json.dumps(clean,ensure_ascii=False,indent=2),encoding="utf-8")
    md=[f"# A股四大板块尾盘筛选 {report['trade_date']}","",f"- 候选总数：{report['candidate_total']}",f"- 总体状态：{report['overall_status']}",f"- 邮件状态：{report.get('email_status','PENDING')}",""]
    for b in report["boards"]:
        md += [f"## {b['board_name']}","|过滤步骤|通过|本步淘汰|","|---|---:|---:|"]
        md += [f"|{x['filter']}|{x['passed']}|{x['eliminated']}|" for x in b["filter_stages"]]
        md += [f"- 覆盖率：{b['coverage']:.2%}；状态：{b['status']}；候选：{b['candidate_count']}",""]
        for c in b.get("candidates",[]):
            md += [f"### {c['code']} {c['name']}（{'/'.join(c['types'])}）",
              f"- 14:45价格：{c['session_close']:.2f}；MA5：{c['ma5']:.2f}；乖离率：{c['ma5_deviation_pct']:.2f}%",
              f"- 当日截至14:45累计量/昨全天：{c['today_vs_previous_day_volume_multiple']:.2f}倍；昨量/此前3日均量：{c['yesterday_vs_previous_3day_avg_multiple']:.2f}倍",
              f"- 下影线：{c['lower_shadow_ratio']:.1%}；上影线：{c['upper_shadow_ratio']:.1%}；收盘位置：{c['close_position']:.1%}",
              f"- 形态解读：{c['pattern']}",
              (f"![{c['code']} {c['name']} 11/26 intraday chart]({c['chart_file']})" if c.get('chart_file') else "- 分时图未生成"),""]
    md += ["## 参数","- 当日截至采集时间累计成交量/前一交易日全天成交量：1.1–3.5倍","- 昨日成交量/此前3个交易日全天均量：≤0.85","- MA5乖离率：0%–6%","- 下影线比例不设比例门槛，仅要求14:45价格高于当日最低价","- 上影线比例：≤45%","- 验证CSV：四板块逐股14:45 OHLCV及衍生指标，临时附件。"]
    (OUT/"four_board_afternoon_report.md").write_text("\n".join(md)+"\n",encoding="utf-8")

def main():
    now=datetime.now(BJ); trade_date=os.getenv("TRADE_DATE",now.strftime("%Y-%m-%d"))
    report={"trade_date":trade_date,"target_interval":"14:40-14:45","target_bar_end_time":TARGET_TIME,
      "data_source":"Tencent Finance native 5-minute K-line; daily history/universe from repository",
      "strategy_parameters":P,"boards":[]}
    for board in BOARDS:
        print(f"START {board}",flush=True)
        try: result=scan_board(board,trade_date)
        except Exception as e:
            result={"board":board,"board_name":BOARDS[board],"status":"FAILED","error":repr(e),
              "universe_count":0,"valid_target_bars":0,"coverage":0.0,"raw_5m_rows":0,"parsed_5m_rows":0,
              "timestamp_parse_errors":0,"request_errors":0,"candidate_count":0,"reason_counts":{},
              "filter_stages":[],"elapsed_seconds":0,"candidates":[],"validation_rows":[]}
        report["boards"].append(result)
        print(f"DONE {board}: status={result['status']} coverage={result['coverage']:.2%} candidates={result['candidate_count']}",flush=True)
    report["candidate_total"]=sum(x["candidate_count"] for x in report["boards"])
    report["overall_status"]="PASS" if all(x["status"]=="PASS" for x in report["boards"]) else "PARTIAL_OR_FAILED"
    if report["overall_status"] != "PASS":
        for board_result in report["boards"]:
            board_result["candidate_count_before_global_gate"] = board_result.get("candidate_count", 0)
            board_result["candidates_suppressed_by_global_gate"] = board_result.get("candidate_count", 0)
            board_result["candidate_count"] = 0
            board_result["candidates"] = []
        report["candidate_total"] = 0
        report["global_gate_reason"] = "At least one board failed strict 100% target-bar coverage; suppress all candidate recommendations."
    csv_paths=save_screening_csvs(report)
    report["email_status"]="PENDING"; write_reports(report)
    try: report["email_status"]=send_email(report,csv_paths)
    except Exception as e: report["email_status"]="ERROR: "+repr(e)
    write_reports(report)
    print(json.dumps({k:v for k,v in report.items() if k!="boards"} | {"boards":[{k:v for k,v in b.items() if k!="validation_rows"} for b in report["boards"]]},ensure_ascii=False,indent=2),flush=True)
    print("CONSOLIDATED_EMAIL_STATUS="+report["email_status"],flush=True)
    if not report["email_status"].startswith("SMTP_ACCEPTED"): raise SystemExit("Scan report saved, but consolidated email was not accepted by SMTP")

if __name__=="__main__": main()
