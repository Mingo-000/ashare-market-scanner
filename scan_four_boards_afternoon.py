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
TIMEOUT=(5,12); MIN_COVERAGE=0.98; TARGET_TIME=os.getenv("TARGET_TIME","14:45")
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
    return stock,bars,{"raw":len(raw),"parsed":len(bars),"bad":bad}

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


def save_candidate_chart(stock,bars,rec,trade_date):
    day=sorted([b for b in bars if b["dt"].strftime("%Y-%m-%d")==trade_date and b["dt"].strftime("%H:%M")<=TARGET_TIME],key=lambda x:x["dt"])
    if not day:return ""
    folder=OUT/"charts"; folder.mkdir(parents=True,exist_ok=True)
    filename=f'{stock["board"]}_{stock["code"]}.png'; path=folder/filename
    fig,(ax,volax)=plt.subplots(2,1,figsize=(12,7),sharex=True,gridspec_kw={"height_ratios":[3,1]})
    xs=list(range(len(day)))
    for i,b in enumerate(day):
        up=b["close"]>=b["open"]
        ax.vlines(i,b["low"],b["high"],linewidth=1)
        bottom=min(b["open"],b["close"]); height=max(abs(b["close"]-b["open"]),0.001)
        ax.add_patch(Rectangle((i-0.28,bottom),0.56,height,fill=False,linewidth=1.1))
        factor=1 if stock["board"]=="star" else 100
        volax.bar(i,b["volume"]*factor,width=0.56)
    ax.axhline(rec["ma5"],linestyle="--",linewidth=1,label=f'MA5 {rec["ma5"]:.2f}')
    ax.set_title(f'{rec["code"]} {rec["name"]} | {trade_date} 09:30–14:45 | {"/".join(rec["types"])}')
    ax.set_ylabel("Price"); ax.grid(True,alpha=.25); ax.legend(loc="best")
    volax.set_ylabel("Volume (shares)"); volax.set_xticks(xs[::max(1,len(xs)//8)])
    volax.set_xticklabels([day[i]["dt"].strftime("%H:%M") for i in xs[::max(1,len(xs)//8)]],rotation=0)
    volax.grid(True,axis="y",alpha=.25)
    note=(f'14:45价 {rec["session_close"]:.2f} | MA5乖离 {rec["ma5_deviation_pct"]:.2f}% | '
          f'累计量/昨全天 {rec["today_vs_previous_day_volume_multiple"]:.2f}x | '
          f'昨量/前3日均量 {rec["yesterday_vs_previous_3day_avg_multiple"]:.2f}x | '
          f'下影 {rec["lower_shadow_ratio"]:.1%} | 上影 {rec["upper_shadow_ratio"]:.1%} | '
          f'收盘位置 {rec["close_position"]:.1%}')
    fig.text(.08,.015,note,fontsize=9)
    fig.tight_layout(rect=[0,.05,1,1]); fig.savefig(path,dpi=140); plt.close(fig)
    return f'charts/{filename}'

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
    rows=[]; candidates=[]; raw=sum(d["raw"] for _,_,d in results); parsed=sum(d["parsed"] for _,_,d in results); bad=sum(d["bad"] for _,_,d in results)
    stage_names=["目标K线有效","阳线","收盘高于昨收","当日截至采集时间累计成交量/前一交易日全天成交量1.1–3.5倍","昨日成交量/此前3个交易日全天均量≤0.85","MA5乖离率0%–6%","上影线≤45%","收盘价高于当日最低价","A/B形态通过"]
    counts={k:0 for k in stage_names}; counts["股票池总数"]=len(stocks)
    reasons=defaultdict(int)
    for s,bars,_ in results:
        rec,reason=evaluate(s,bars,daily.get(s["sec_code"]),trade_date)
        reasons[reason]+=1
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
                rec["chart_file"]=save_candidate_chart(s,bars,rec,trade_date)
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
      "elapsed_seconds":round(time.monotonic()-start,1),"candidates":candidates[:50],"validation_rows":rows}

def save_validation_csv(report):
    path=OUT/"four_board_1445_validation_data.csv"
    fields=DIAG_FIELDS
    with path.open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction="ignore"); w.writeheader()
        for b in report["boards"]:
            for r in b.get("validation_rows",[]):
                row=dict(r); row["board_name"]=b["board_name"]
                w.writerow(row)
    report["validation_csv"]={"file":path.name,"rows":sum(len(b.get("validation_rows",[])) for b in report["boards"]),
      "purpose":"temporary validation only; contains per-stock target 5m OHLCV and derived metrics"}
    return path

def send_email(report,csv_path):
    required=["SMTP_HOST","SMTP_PORT","SMTP_USER","SMTP_PASSWORD","EMAIL_TO"]
    missing=[x for x in required if not os.getenv(x)]
    if missing:return "NOT_SENT_MISSING_SECRETS:"+",".join(missing)
    from email.mime.image import MIMEImage
    host=os.environ["SMTP_HOST"]; port=int(os.environ["SMTP_PORT"]); user=os.environ["SMTP_USER"]
    recipients=[x.strip() for x in os.environ["EMAIL_TO"].split(",") if x.strip()]
    d=report["trade_date"]
    msg=MIMEMultipart("mixed")
    msg["Subject"]=f"A股四大板块尾盘筛选｜逐层过滤+候选股图表｜{d}"
    msg["From"]=user; msg["To"]=", ".join(recipients)
    related=MIMEMultipart("related")
    alt=MIMEMultipart("alternative")
    plain=[f"A股四大板块筛选 {d}｜目标5分钟K线14:40-14:45",
      "本邮件正文包含候选明细及个股K线图，图表以内嵌图片方式显示，手机邮件可直接查看。",
      "成交量口径：使用5分钟K线原始volume求和；当日截至采集时间累计成交量/前一交易日全天成交量为1.1–3.5倍；昨日全天成交量/此前3个交易日全天均量≤0.85。"]
    html=[f"<html><body style='font-family:-apple-system,BlinkMacSystemFont,Arial,sans-serif;font-size:14px;line-height:1.55'>",
      f"<h2>A股四大板块筛选 {d}｜14:40–14:45</h2>",
      "<p><b>阅读提示：</b>本邮件直接展示候选股明细和对应K线图，无需下载压缩包。图表以邮件内嵌图片形式发送。</p>",
      "<p><b>成交量口径：</b>使用5分钟K线原始volume求和，不使用行情软件的“量比”指标；当日开盘至采集时间累计成交量÷前一交易日全天成交量，范围1.1–3.5倍。</p>",
      "<h3>一、各板块逐层过滤统计</h3>"]
    for b in report["boards"]:
        html.append(f"<h4>{b['board_name']}｜{b['status']}｜覆盖率{b['coverage']:.2%}</h4>")
        html.append("<table border='1' cellpadding='5' cellspacing='0' style='border-collapse:collapse;width:100%'><tr><th>过滤步骤</th><th>通过数量</th><th>本步淘汰</th></tr>")
        for x in b["filter_stages"]:
            html.append(f"<tr><td>{x['filter']}</td><td>{x['passed']}</td><td>{x['eliminated']}</td></tr>")
        html.append("</table>")
        plain.append(f"{b['board_name']} {b['status']} 覆盖率{b['coverage']:.2%}: "+"；".join(f"{x['filter']} {x['passed']}" for x in b["filter_stages"]))
    html.append("<h3>二、候选股明细及K线图</h3>")
    total=0
    inline_images=[]
    for b in report["boards"]:
        total+=b["candidate_count"]
        html.append(f"<h4>{b['board_name']}（{b['candidate_count']}只）</h4>")
        if not b["candidates"]:
            html.append("<p>无满足全部条件的候选，或板块数据不完整。</p>")
            continue
        html.append("<table border='1' cellpadding='5' cellspacing='0' style='border-collapse:collapse;width:100%'><tr><th>代码/名称</th><th>形态</th><th>14:45收盘</th><th>MA5</th><th>乖离率</th><th>当日/前日成交量</th><th>昨量/此前3日均量</th><th>下影线</th></tr>")
        for c in b["candidates"]:
            html.append(f"<tr><td>{c['code']} {c['name']}</td><td>{'/'.join(c['types'])}</td><td>{c['session_close']:.2f}</td><td>{c['ma5']:.2f}</td><td>{c['ma5_deviation_pct']:.2f}%</td><td>{c['today_vs_previous_day_volume_multiple']:.2f}倍</td><td>{c['yesterday_vs_previous_3day_avg_multiple']:.2f}</td><td>{c['lower_shadow_ratio']:.2%}</td></tr>")
        html.append("</table>")
        for c in b["candidates"]:
            chart=c.get("chart_file")
            chart_path=(OUT/chart) if chart else None
            if chart_path and chart_path.is_file():
                cid=f"chart-{b['board']}-{c['code']}"
                html.append(f"<div style='margin:18px 0;padding:10px 0;border-bottom:1px solid #ddd'><h4>{c['code']} {c['name']}｜形态{'/'.join(c['types'])}</h4><img src='cid:{cid}' alt='{c['code']} {c['name']} K线图' style='display:block;width:100%;max-width:760px;height:auto;border:0'></div>")
                with chart_path.open("rb") as image_file:
                    image_part=MIMEImage(image_file.read())
                image_part.add_header("Content-ID",f"<{cid}>")
                image_part.add_header("Content-Disposition","inline",filename=chart_path.name)
                inline_images.append(image_part)
            else:
                html.append(f"<p>{c['code']} {c['name']}：图表文件未生成。</p>")
    html.append(f"<p><b>总候选：{total}只。</b> 逐层过滤统计按顺序执行；同一只股票在第一项未通过后不再进入后续策略条件判断。</p>")
    html.append("<h3>三、验证数据与风险说明</h3>")
    html.append(f"<p>CSV验证数据共{report['validation_csv']['rows']}行，作为附件保留，便于后续复核。14:45目标K线为14:40–14:45区间；14:45价格不是全天收盘价。MA5按最近4个已完成交易日收盘价+当前14:45价格计算。规则尚未完成无未来函数历史回测，不代表买入信号。昨日缩量比值=昨日全天成交量/昨日之前3个交易日全天均量，阈值≤0.85。下影线不设比例门槛，仅要求14:45价格高于当日最低价。</p>")
    html.append("</body></html>")
    alt.attach(MIMEText("\n".join(plain),"plain","utf-8"))
    alt.attach(MIMEText("\n".join(html),"html","utf-8"))
    related.attach(alt)
    for image_part in inline_images:
        related.attach(image_part)
    msg.attach(related)
    with csv_path.open("rb") as f:
        part=MIMEApplication(f.read(),_subtype="csv")
    part.add_header("Content-Disposition","attachment",filename=csv_path.name)
    msg.attach(part)
    ctx=ssl.create_default_context()
    if port==465:
        with smtplib.SMTP_SSL(host,port,context=ctx,timeout=25) as s:s.login(user,os.environ["SMTP_PASSWORD"]);s.sendmail(user,recipients,msg.as_string())
    else:
        with smtplib.SMTP(host,port,timeout=25) as s:s.ehlo();s.starttls(context=ctx);s.login(user,os.environ["SMTP_PASSWORD"]);s.sendmail(user,recipients,msg.as_string())
    return f"SMTP_ACCEPTED_INLINE_IMAGES:{len(inline_images)}"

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
    csv_path=save_validation_csv(report)
    report["email_status"]="PENDING"; write_reports(report)
    try: report["email_status"]=send_email(report,csv_path)
    except Exception as e: report["email_status"]="ERROR: "+repr(e)
    write_reports(report)
    print(json.dumps({k:v for k,v in report.items() if k!="boards"} | {"boards":[{k:v for k,v in b.items() if k!="validation_rows"} for b in report["boards"]]},ensure_ascii=False,indent=2),flush=True)
    print("CONSOLIDATED_EMAIL_STATUS="+report["email_status"],flush=True)
    if not report["email_status"].startswith("SMTP_ACCEPTED"): raise SystemExit("Scan report saved, but consolidated email was not accepted by SMTP")

if __name__=="__main__": main()
