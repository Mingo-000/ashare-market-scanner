#!/usr/bin/env python3
"""15:30 close scan: four-board daily storage, main-board A/B AND close-limit-up email."""
import csv, json, os, smtplib, ssl
from datetime import datetime, timedelta, timezone
from email.mime.application import MIMEApplication
from email.mime.image import MIMEImage
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from storage_paths import data_root, universe_path, results_root
from ashare.features.daily_price import candle_metrics, deviation_pct, moving_average_with_signal
from ashare.features.volume import previous_volume_vs_prior3_average as calc_prior3_shrink, volume_ratio as calc_volume_ratio
from ashare.strategies.adapters import evaluate_ab_daily_rows
from matplotlib.patches import Rectangle

ROOT=Path(__file__).resolve().parent
OUT=results_root("four-board-daily-close")
BJ=timezone(timedelta(hours=8))
CFG=json.loads((ROOT/"config.json").read_text(encoding="utf-8"))
P=CFG["params"]
BOARDS={"main_sh":"沪市主板","main_sz":"深市主板","chinext":"创业板","star":"科创板"}
MAIN=("main_sh","main_sz")

def load_board(board):
    base=data_root()/"boards"/board
    u=pd.read_csv(universe_path(board),dtype=str,encoding="utf-8-sig").fillna("")
    u=u[u.board.eq(board)].drop_duplicates("code")
    files=sorted((base/"daily").glob("*.csv"))
    if not files: raise RuntimeError(f"{board}: no daily data")
    d=pd.concat([pd.read_csv(x,dtype={"code":str},encoding="utf-8-sig") for x in files],ignore_index=True)
    d["date"]=pd.to_datetime(d["date"],errors="coerce")
    for c in ("open","high","low","close","volume"): d[c]=pd.to_numeric(d[c],errors="coerce")
    d=d.dropna(subset=["date","open","high","low","close","volume"])
    d=d.sort_values(["code","date"]).drop_duplicates(["code","date"],keep="last")
    return u,{str(k):g.reset_index(drop=True) for k,g in d.groupby("code")}

def evaluate(board,stock,hist,trade_date):
    code=str(stock["code"]); name=str(stock["name"])
    if "ST" in name.upper() or "退" in name: return None,"excluded_st_delisting"
    if hist is None: return None,"missing_daily_history"
    hist=hist[hist.date<=pd.Timestamp(trade_date)].sort_values("date").reset_index(drop=True)
    if len(hist)<7 or hist.iloc[-1].date.strftime("%Y-%m-%d")!=trade_date: return None,"missing_target_daily_bar"
    today=hist.iloc[-1]; prior=hist.iloc[:-1]
    if len(prior)<5: return None,"insufficient_history"
    prev=prior.iloc[-1]
    if min(float(today.low),float(today.high),float(today.open),float(today.close))<=0 or today.high<=today.low or prev.volume<=0:
        return None,"invalid_daily_bar"
    try:
        vol_ratio=calc_volume_ratio(float(today.volume),float(prev.volume))
    except ValueError:
        vol_ratio=float(today.volume)/float(prev.volume)
    prev3=float(prior.volume.iloc[-4:-1].mean())
    if prev3>0:
        try:
            shrink=calc_prior3_shrink(prior.volume.tail(4).tolist())
        except ValueError:
            shrink=float(prev.volume)/prev3
    else:
        shrink=None
    try:
        ma5=moving_average_with_signal(prior.close.tail(4).tolist(),float(today.close),window=5)
        dev=deviation_pct(float(today.close),ma5) if ma5>0 else 999
        candle=candle_metrics(float(today.open),float(today.high),float(today.low),float(today.close))
        close_pos=candle["close_position"]
        upper=candle["upper_shadow_ratio"]
    except ValueError:
        ma5=(float(prior.close.tail(4).sum())+float(today.close))/5
        dev=(float(today.close)/ma5-1)*100 if ma5>0 else 999
        close_pos=(float(today.close)-float(today.low))/(float(today.high)-float(today.low))
        upper=(float(today.high)-max(float(today.open),float(today.close)))/(float(today.high)-float(today.low))
    # Build the next-day auction pool from every main-board closing limit-up,
    # while separately tagging whether the stock also passed A or B.
    limit_price=round(float(prev.close)*1.10+1e-9,2)
    limit_up=abs(float(today.close)-limit_price)<=0.011
    if not limit_up: return None,"not_close_limit_up"
    base=(today.close>today.open and today.close>prev.close and
          P["today_vs_prevday_min"]<=vol_ratio<=P["today_vs_prevday_max"] and
          shrink is not None and shrink<=P["yesterday_volume_ratio_max"] and
          P["ma5_deviation_min"]<=dev<=P["ma5_deviation_max"] and
          upper<=P["upper_shadow_ratio_max"] and today.close>today.low)
    ab=evaluate_ab_daily_rows(
        prior.tail(5).to_dict(orient="records"),
        signal_close=float(today.close),
        close_position=close_pos,
        a_close_position_min=P["close_position_a_min"],
        b_close_position_min=P["close_position_b_min"],
        b_range_max_pct=P["b_range_max_pct"],
    )
    a_pass=bool(base and ab["pattern_a"])
    b_pass=bool(base and ab["pattern_b"])
    types=(["A"] if a_pass else [])+(["B"] if b_pass else [])+["涨停"]
    return ({"signal_date":trade_date,"board":board,"board_name":BOARDS[board],"code":code.split(".")[-1],
      "name":name,"types":types,"pattern_A":a_pass,"pattern_B":b_pass,"limit_up_close":True,
      "open":float(today.open),"high":float(today.high),"low":float(today.low),"close":float(today.close),
      "volume":float(today.volume),"previous_close":float(prev.close),"limit_price":limit_price,
      "volume_ratio":vol_ratio,"yesterday_volume_ratio":shrink,"ma5":ma5,"ma5_deviation_pct":dev,
      "close_position":close_pos,"upper_shadow_ratio":upper,
      "pattern":"；".join((["A：近期走弱缩量后探底回升"] if a_pass else [])+
                         (["B：区间缩量整理后转强"] if b_pass else [])+["收盘涨停"])},
      ("candidate" if (a_pass or b_pass) else "limit_up_only"))

def make_chart(rec,history):
    d=history.tail(60).copy()
    fig,(ax,vax)=plt.subplots(2,1,figsize=(10,5.8),sharex=True,gridspec_kw={"height_ratios":[3,1]})
    xs=list(range(len(d)))
    for i,r in enumerate(d.itertuples(index=False)):
        up=r.close>=r.open; color="#d00" if up else "#159447"
        ax.vlines(i,r.low,r.high,color=color,linewidth=.9)
        ax.add_patch(Rectangle((i-.28,min(r.open,r.close)),.56,max(abs(r.close-r.open),.001),
                               facecolor="white" if up else color,edgecolor=color,linewidth=.9))
        vax.bar(i,r.volume,width=.6,facecolor="white" if up else color,edgecolor=color,linewidth=.8)
    ax.plot(xs,d.close.rolling(5).mean(),label="MA5",linewidth=1)
    ax.set_title(f'{rec["code"]} {rec["name"]}｜{" / ".join(rec["types"])}｜{rec["signal_date"]}')
    ax.legend(loc="upper left"); ax.grid(alpha=.18); vax.grid(axis="y",alpha=.18)
    vax.set_xticks(xs[::max(1,len(xs)//10)])
    vax.set_xticklabels([x.strftime("%m-%d") for x in d.date.iloc[::max(1,len(xs)//10)]])
    fig.tight_layout()
    path=OUT/f'close_{rec["board"]}_{rec["code"]}.png'
    fig.savefig(path,dpi=130); plt.close(fig)
    return path

def save_csv(path,rows):
    fields=[]
    for r in rows:
        for k,v in r.items():
            if k not in fields and not isinstance(v,(list,dict)): fields.append(k)
    if not fields: fields=["message"]
    with path.open("w",newline="",encoding="utf-8-sig") as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction="ignore"); w.writeheader()
        for r in rows: w.writerow({k:"/".join(v) if isinstance(v,list) else v for k,v in r.items()})

def send_email(date,candidates,boards,all_rows,candidate_csv,all_csv):
    required=("SMTP_HOST","SMTP_PORT","SMTP_USER","SMTP_PASSWORD","EMAIL_TO")
    missing=[x for x in required if not os.getenv(x)]
    if missing: return "NOT_SENT_MISSING_SECRETS:"+",".join(missing)
    host=os.environ["SMTP_HOST"]; port=int(os.environ["SMTP_PORT"]); user=os.environ["SMTP_USER"]
    recipients=[x.strip() for x in os.environ["EMAIL_TO"].split(",") if x.strip()]
    msg=MIMEMultipart("mixed"); msg["Subject"]=f"A股收盘筛选｜沪深主板AB形态∩涨停｜{date}"
    msg["From"]=user; msg["To"]=", ".join(recipients)
    related=MIMEMultipart("related"); alt=MIMEMultipart("alternative")
    plain=[f"日期：{date}",f"沪深主板同时符合A/B形态且收盘涨停：{len(candidates)}只",
           "筛选口径为AB形态（A或B）与收盘涨停的交集；非并集。"]
    html=[f"<html><body><h2>A股收盘筛选｜{date}</h2>",
          f"<p>沪深主板同时符合A/B形态（A或B）且收盘涨停：<b>{len(candidates)}只</b>。仅列交集，不列AB或涨停单独命中者。</p>"]
    images=[]
    for board in MAIN:
        group=[x for x in candidates if x["board"]==board]
        html.append(f"<h3>{BOARDS[board]}｜{len(group)}只</h3>")
        for rec in group:
            p=make_chart(rec,boards[board]["history"][rec["full_code"]])
            cid=f'c-{board}-{rec["code"]}'
            html.append(f'<h4>{rec["code"]} {rec["name"]}｜{" / ".join(rec["types"])}</h4>')
            html.append(f'<p>收盘 {rec["close"]:.2f}｜涨停价 {rec["limit_price"]:.2f}｜量比 {rec["volume_ratio"]:.2f}｜MA5乖离 {rec["ma5_deviation_pct"]:.2f}%</p><img src="cid:{cid}" style="max-width:100%;height:auto">')
            im=MIMEImage(p.read_bytes(),_subtype="png"); im.add_header("Content-ID",f"<{cid}>"); im.add_header("Content-Disposition","inline",filename=p.name); images.append(im)
    if not candidates: html.append("<p>今日无股票同时满足交集条件。</p>")
    html.append("<p>附件：沪深主板全市场逐股筛选结果.csv、交集候选股票.csv。</p></body></html>")
    alt.attach(MIMEText("\n".join(plain),"plain","utf-8")); alt.attach(MIMEText("\n".join(html),"html","utf-8"))
    related.attach(alt)
    for im in images: related.attach(im)
    msg.attach(related)
    for p in (all_csv,candidate_csv):
        part=MIMEApplication(p.read_bytes(),_subtype="csv"); part.add_header("Content-Disposition","attachment",filename=p.name); msg.attach(part)
    ctx=ssl.create_default_context()
    if port==465:
        with smtplib.SMTP_SSL(host,port,context=ctx,timeout=25) as s: s.login(user,os.environ["SMTP_PASSWORD"]); s.sendmail(user,recipients,msg.as_string())
    else:
        with smtplib.SMTP(host,port,timeout=25) as s: s.ehlo(); s.starttls(context=ctx); s.login(user,os.environ["SMTP_PASSWORD"]); s.sendmail(user,recipients,msg.as_string())
    return f"SMTP_ACCEPTED_INLINE_CHARTS:{len(images)}"

def main():
    date=os.getenv("TRADE_DATE",datetime.now(BJ).strftime("%Y-%m-%d"))
    all_rows=[]; candidates=[]; limit_up_rows=[]; board_data={}
    for board in BOARDS:
        print("LOAD",board,flush=True)
        try:
            universe,histories=load_board(board)
            board_data[board]={"universe":len(universe),"history":histories,"status":"OK"}
            if board in MAIN:
                for _,s in universe.iterrows():
                    code=str(s["code"]); rec,reason=evaluate(board,s.to_dict(),histories.get(code),date)
                    row={"board":board,"board_name":BOARDS[board],"code":code.split(".")[-1],"name":s["name"],"screening_result":reason}
                    if rec:
                        row.update(rec); rec["full_code"]=code
                        limit_up_rows.append(rec)
                        if rec["pattern_A"] or rec["pattern_B"]: candidates.append(rec)
                    all_rows.append(row)
        except Exception as e:
            board_data[board]={"universe":0,"history":{},"status":"FAILED","error":repr(e)}
            print("BOARD_FAILED",board,repr(e),flush=True)
    # Candidate table is strictly the intersection; no four-board candidates leak into email.
    candidate_csv=OUT/"沪深主板AB与收盘涨停交集.csv"
    all_csv=OUT/"沪深主板全市场逐股筛选结果.csv"
    save_csv(candidate_csv,candidates); save_csv(all_csv,all_rows)
    # Keep the compact candidate file for the next trading day's 09:25 auction workflow.
    save_csv(OUT/"close_candidates.csv",candidates)
    save_csv(OUT/"limit_up_candidates.csv",limit_up_rows)
    report={"trade_date":date,"selection_policy":"沪深主板；(A OR B) AND 收盘涨停；仅交集邮件候选；另存全部收盘涨停股供次日09:25竞价分析；不设置日常覆盖率门槛",
      "candidate_count":len(candidates),"limit_up_pool_count":len(limit_up_rows),"main_board_universe_rows":len(all_rows),
      "board_status":{k:{x:y for x,y in v.items() if x!="history"} for k,v in board_data.items()},
      "email_status":"PENDING","candidates":[{k:v for k,v in c.items() if k!="full_code"} for c in candidates]}
    (OUT/"four_board_daily_close_report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    try: report["email_status"]=send_email(date,candidates,board_data,all_rows,candidate_csv,all_csv)
    except Exception as e: report["email_status"]="ERROR:"+repr(e)
    (OUT/"four_board_daily_close_report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k!="candidates"}|{"candidates":report["candidates"]},ensure_ascii=False,indent=2),flush=True)
    if not report["email_status"].startswith("SMTP_ACCEPTED"): raise SystemExit("Email not accepted: "+report["email_status"])

if __name__=="__main__": main()
