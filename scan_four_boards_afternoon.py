#!/usr/bin/env python3
"""Run the existing STAR A/B intraday strategy independently on all four A-share boards and send one consolidated email."""
import concurrent.futures as cf
import csv, json, os, re, smtplib, ssl, time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
import requests
import pandas as pd

ROOT=Path(__file__).resolve().parent
OUT=ROOT/"output"; OUT.mkdir(exist_ok=True)
BJ=timezone(timedelta(hours=8))
CFG=json.loads((ROOT/"config.json").read_text(encoding="utf-8"))
P=CFG["params"]
BOARDS={
 "main_sh":"沪市主板",
 "main_sz":"深市主板",
 "chinext":"创业板",
 "star":"科创板",
}
URL="https://ifzq.gtimg.cn/appstock/app/kline/mkline"
HEADERS={"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
 "Referer":"https://gu.qq.com/","Accept":"application/json,text/plain,*/*"}
TIMEOUT=(5,12); MIN_COVERAGE=0.98; TARGET_TIME=os.getenv("TARGET_TIME","14:45")

def load_universe(board):
    f=ROOT/f"data/boards/{board}/universe.csv"
    d=pd.read_csv(f,dtype=str,encoding="utf-8-sig").fillna("")
    d=d[d["board"].eq(board)].drop_duplicates("code")
    rows=[]
    for _,r in d.iterrows():
        sec=str(r["code"]).strip()
        code=sec.split(".")[-1]
        if not code or not code.isdigit(): continue
        rows.append({"code":code,"name":str(r["name"]).strip(),"sec_code":sec,"board":board})
    if len(rows)<100: raise RuntimeError(f"{board}: universe unexpectedly small ({len(rows)})")
    return sorted(rows,key=lambda x:x["code"])

def load_history(board):
    folder=ROOT/f"data/boards/{board}/daily"
    files=sorted(folder.glob("*.csv"))
    if not files: raise RuntimeError(f"{board}: no daily history CSV files")
    frames=[pd.read_csv(f,dtype={"code":str},encoding="utf-8-sig") for f in files]
    d=pd.concat(frames,ignore_index=True)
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
    code=stock["code"]; sym=("sh" if stock["sec_code"].startswith("sh.") else "sz")+code
    r=requests.get(URL,params={"param":f"{sym},m5,,,640"},headers=HEADERS,timeout=TIMEOUT)
    r.raise_for_status(); obj=r.json(); node=(obj.get("data",{}).get(sym,{}) or {})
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
    if hist is None or len(hist)<6:return None,"insufficient_daily_history"
    hist=hist.sort_values("date").reset_index(drop=True)
    prev=hist.iloc[-1]; prev_date=prev["date"].strftime("%Y-%m-%d")
    prevbars=[b for b in bars if b["dt"].strftime("%Y-%m-%d")==prev_date and b["dt"].strftime("%H:%M")<=TARGET_TIME]
    if not prevbars:return None,"missing_previous_session_intraday_volume"
    t=target[-1]; op=day[0]["open"]; hi=max(x["high"] for x in day); lo=min(x["low"] for x in day); cl=t["close"]
    tv=sum(x["volume"] for x in day); pv=sum(x["volume"] for x in prevbars)
    if pv<=0 or hi<=lo:return None,"invalid_intraday_volume_or_range"
    vr=tv/pv
    prev5=hist["volume"].tail(5).mean(); prevrel=float(prev["volume"])/prev5 if prev5>0 else 999
    ma5=(hist["close"].tail(4).sum()+cl)/5
    dev=(cl/ma5-1)*100 if ma5>0 else 999
    pos=(cl-lo)/(hi-lo); upper=(hi-max(op,cl))/(hi-lo)
    base=(cl>op and cl>float(prev["close"]) and P["today_volume_ratio_min"]<=vr<=P["today_volume_ratio_max"]
          and prevrel<=P["yesterday_volume_ratio_max"] and P["ma5_deviation_min"]<=dev<=P["ma5_deviation_max"]
          and upper<=P["upper_shadow_ratio_max"])
    if not base:return None,"base_filter_not_met"
    found=[]; ah=hist.tail(8)
    if len(ah)>=5:
        weak=(ah["close"].iloc[-1]<ah["close"].iloc[0] and ah["volume"].tail(3).mean()<ah["volume"].head(3).mean())
        if weak and pos>=P["close_position_a_min"]:found.append(("A","近期走弱缩量后探底回升，盘中放量阳线站回MA5"))
    bh=hist.tail(10)
    if len(bh)>=6:
        rng=(bh["high"].max()-bh["low"].min())/max(bh["close"].mean(),0.01)*100
        contract=bh["volume"].tail(3).mean()<bh["volume"].head(3).mean()
        if rng<=P["b_range_max_pct"] and contract and cl>=bh["close"].mean() and pos>=P["close_position_b_min"]:
            found.append(("B","区间缩量整理后，盘中温和放量转强"))
    if not found:return None,"A_B_pattern_not_met"
    return {"board":stock["board"],"code":stock["code"],"name":stock["name"],"types":[x[0] for x in found],
      "pattern":"；".join(x[1] for x in found),"bar_time":trade_date+" "+TARGET_TIME,
      "open":op,"high":hi,"low":lo,"close":cl,"volume_ratio_same_time":vr,
      "prev_volume_vs_prev5_avg":prevrel,"ma5":ma5,"ma5_deviation_pct":dev,
      "close_position":pos,"upper_shadow_ratio":upper}, "candidate"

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
    candidates=[]; reasons=defaultdict(int); raw=sum(d["raw"] for _,_,d in results); parsed=sum(d["parsed"] for _,_,d in results); bad=sum(d["bad"] for _,_,d in results)
    for s,bars,diag in results:
        item,reason=evaluate(s,bars,daily.get(s["sec_code"]),trade_date); reasons[reason]+=1
        if item:candidates.append(item)
    coverage=valid/max(len(stocks),1); status="PASS" if coverage>=MIN_COVERAGE and not errors else "DATA_INCOMPLETE"
    candidates.sort(key=lambda x:(0 if "A" in x["types"] else 1,-x["volume_ratio_same_time"]))
    if status!="PASS":candidates=[]
    return {"board":board,"board_name":BOARDS[board],"universe_count":len(stocks),"valid_target_bars":valid,
      "coverage":round(coverage,4),"raw_5m_rows":raw,"parsed_5m_rows":parsed,"timestamp_parse_errors":bad,
      "request_errors":len(errors),"errors_sample":errors[:10],"status":status,"candidate_count":len(candidates),
      "reason_counts":dict(reasons),"elapsed_seconds":round(time.monotonic()-start,1),"candidates":candidates[:20]}

def send_email(report):
    required=["SMTP_HOST","SMTP_PORT","SMTP_USER","SMTP_PASSWORD","EMAIL_TO"]
    missing=[x for x in required if not os.getenv(x)]
    if missing:return "NOT_SENT_MISSING_SECRETS:"+",".join(missing)
    host=os.environ["SMTP_HOST"]; port=int(os.environ["SMTP_PORT"]); user=os.environ["SMTP_USER"]
    recipients=[x.strip() for x in os.environ["EMAIL_TO"].split(",") if x.strip()]
    d=report["trade_date"]; msg=MIMEMultipart("alternative")
    msg["Subject"]=f"A股四大板块尾盘形态筛选汇总｜{d}｜14:45"
    msg["From"]=user; msg["To"]=", ".join(recipients)
    lines=[f"<h2>A股四大板块尾盘形态筛选汇总｜{d}</h2>",
      f"<p>目标K线：14:40–14:45（14:45为区间结束标签）。共扫描四个板块。规则沿用科创板既有A/B策略及同一组config参数，未放宽条件。</p>",
      "<h3>一、板块数据质量与扫描结果</h3>",
      "<table border='1' cellpadding='6' cellspacing='0'><tr><th>板块</th><th>股票池</th><th>有效K线</th><th>覆盖率</th><th>状态</th><th>候选数</th><th>请求错误</th><th>耗时(s)</th></tr>"]
    plain=[f"A股四大板块尾盘筛选汇总 {d}｜14:40-14:45"]
    for b in report["boards"]:
        lines.append(f"<tr><td>{b['board_name']}</td><td>{b['universe_count']}</td><td>{b['valid_target_bars']}</td><td>{b['coverage']:.2%}</td><td>{b['status']}</td><td>{b['candidate_count']}</td><td>{b['request_errors']}</td><td>{b['elapsed_seconds']}</td></tr>")
        plain.append(f"{b['board_name']}: coverage={b['coverage']:.2%}, status={b['status']}, candidates={b['candidate_count']}, errors={b['request_errors']}")
    lines.append("</table><h3>二、筛选结果</h3>")
    total=0
    for b in report["boards"]:
        lines.append(f"<h4>{b['board_name']}（{b['candidate_count']}只）</h4>")
        if not b["candidates"]:
            lines.append("<p>本板块没有满足全部条件的股票，或数据覆盖未达标准。</p>")
            continue
        total+=len(b["candidates"]); lines.append("<table border='1' cellpadding='5' cellspacing='0'><tr><th>代码/名称</th><th>类型</th><th>收盘</th><th>MA5</th><th>乖离</th><th>同时间量比</th><th>昨量/前5日均量</th><th>收盘位置</th><th>形态</th></tr>")
        for c in b["candidates"]:
            lines.append(f"<tr><td>{c['code']} {c['name']}</td><td>{'/'.join(c['types'])}</td><td>{c['close']:.2f}</td><td>{c['ma5']:.2f}</td><td>{c['ma5_deviation_pct']:.2f}%</td><td>{c['volume_ratio_same_time']:.2f}</td><td>{c['prev_volume_vs_prev5_avg']:.2f}</td><td>{c['close_position']:.2f}</td><td>{c['pattern']}</td></tr>")
        lines.append("</table>")
    lines.append(f"<h3>三、汇总</h3><p>四板块合计候选 {total} 只。A/B为形态标签，不代表买入评级。</p>")
    lines.append("<p><b>策略参数：</b>"+", ".join(f"{k}={v}" for k,v in P.items())+"</p>")
    lines.append("<p><b>风险说明：</b>这是规则初筛，不构成买卖建议；策略参数尚未完成无未来函数历史回测。数据覆盖低于98%或存在请求错误的板块标记为DATA_INCOMPLETE，该板块不输出候选。量比采用当日截至14:45累计成交量/前一交易日同一时刻累计成交量。</p>")
    plain.append(f"合计候选 {total} 只。规则初筛，不构成买卖建议，参数尚未完成无未来函数历史回测。")
    msg.attach(MIMEText("\\n".join(plain),"plain","utf-8"))
    msg.attach(MIMEText("\\n".join(lines),"html","utf-8"))
    ctx=ssl.create_default_context()
    if port==465:
        with smtplib.SMTP_SSL(host,port,context=ctx,timeout=25) as s:s.login(user,os.environ["SMTP_PASSWORD"]);s.sendmail(user,recipients,msg.as_string())
    else:
        with smtplib.SMTP(host,port,timeout=25) as s:s.ehlo();s.starttls(context=ctx);s.login(user,os.environ["SMTP_PASSWORD"]);s.sendmail(user,recipients,msg.as_string())
    return "SMTP_ACCEPTED"

def write_reports(report):
    (OUT/"four_board_afternoon_report.json").write_text(
        json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    md=[f"# A股四大板块尾盘筛选汇总 {report['trade_date']}","",
        "- 目标K线：14:40–14:45",
        "- 总候选数："+str(report["candidate_total"]),
        f"- 总体状态：{report['overall_status']}",
        f"- 邮件状态：{report.get('email_status','PENDING')}",""]
    for b in report["boards"]:
        md += [f"## {b['board_name']}",
          f"- 数据状态：{b['status']}；覆盖率：{b['coverage']:.2%}；有效K线：{b['valid_target_bars']}/{b['universe_count']}；请求错误：{b['request_errors']}；候选：{b['candidate_count']}"]
        if b.get("error"): md.append("- 错误："+b["error"])
        for c in b["candidates"]:
            md.append(f"- {c['code']} {c['name']}｜{'/'.join(c['types'])}｜收盘 {c['close']:.2f}｜MA5 {c['ma5']:.2f}｜同时间量比 {c['volume_ratio_same_time']:.2f}")
        if not b["candidates"]: md.append("- 无合格候选，或数据不完整。")
        md.append("")
    md += ["## 风险说明","规则初筛，不构成买卖建议；参数尚未完成无未来函数历史回测。"]
    (OUT/"four_board_afternoon_report.md").write_text("\\n".join(md)+"\\n",encoding="utf-8")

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
              "universe_count":0,"valid_target_bars":0,"coverage":0.0,"raw_5m_rows":0,
              "parsed_5m_rows":0,"timestamp_parse_errors":0,"request_errors":0,
              "candidate_count":0,"reason_counts":{},"elapsed_seconds":0,"candidates":[]}
        report["boards"].append(result)
        print(f"DONE {board}: status={result['status']} coverage={result['coverage']:.2%} candidates={result['candidate_count']}",flush=True)
    report["candidate_total"]=sum(x["candidate_count"] for x in report["boards"])
    report["overall_status"]="PASS" if all(x["status"]=="PASS" for x in report["boards"]) else "PARTIAL_OR_FAILED"
    report["email_status"]="PENDING"
    write_reports(report)
    try:
        report["email_status"]=send_email(report)
    except Exception as e:
        report["email_status"]="ERROR: "+repr(e)
    write_reports(report)
    print(json.dumps(report,ensure_ascii=False,indent=2),flush=True)
    print("CONSOLIDATED_EMAIL_STATUS="+report["email_status"],flush=True)
    if report["email_status"]!="SMTP_ACCEPTED":
        raise SystemExit("Scan report saved, but consolidated email was not accepted by SMTP")

if __name__=="__main__": main()
