"""15:30 close-scan business report and chart generation.

The scanner owns data loading, strategy evaluation and the report call timing.
This module preserves the legacy close-report CSV, chart, MIME and email
contracts. Candidate eligibility remains owned by the scanner.
"""
import os
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from ashare.reporting.mime import build_related_message
from ashare.reporting.smtp import send_mime_message
from ashare.reporting.files import write_csv_rows
from ashare.reporting.charts import draw_candlesticks_and_volume


def make_chart(rec, history, out_dir):
    d=history.tail(60).copy()
    fig,(ax,vax)=plt.subplots(2,1,figsize=(10,5.8),sharex=True,gridspec_kw={"height_ratios":[3,1]})
    xs=draw_candlesticks_and_volume(
        ax,vax,d.itertuples(index=False),
        up_color="#d00",down_color="#159447",
        candle_width=0.56,volume_width=0.6,
        wick_linewidth=0.9,body_linewidth=0.9,volume_linewidth=0.8,
    )
    ax.plot(xs,d.close.rolling(5).mean(),label="MA5",linewidth=1)
    ax.set_title(f'{rec["code"]} {rec["name"]}｜{" / ".join(rec["types"])}｜{rec["signal_date"]}')
    ax.legend(loc="upper left"); ax.grid(alpha=.18); vax.grid(axis="y",alpha=.18)
    vax.set_xticks(xs[::max(1,len(xs)//10)])
    vax.set_xticklabels([x.strftime("%m-%d") for x in d.date.iloc[::max(1,len(xs)//10)]])
    fig.tight_layout()
    path=out_dir/f'close_{rec["board"]}_{rec["code"]}.png'
    fig.savefig(path,dpi=130); plt.close(fig)
    return path

def save_csv(path,rows):
    write_csv_rows(
        path, rows, exclude_nested=True, list_delimiter="/",
        empty_fields=["message"],
    )

def send_email(date, candidates, boards, all_rows, candidate_csv, all_csv, board_names, main_boards, out_dir, market_context=None):
    required=("SMTP_HOST","SMTP_PORT","SMTP_USER","SMTP_PASSWORD","EMAIL_TO")
    missing=[x for x in required if not os.getenv(x)]
    if missing: return "NOT_SENT_MISSING_SECRETS:"+",".join(missing)
    host=os.environ["SMTP_HOST"]; port=int(os.environ["SMTP_PORT"]); user=os.environ["SMTP_USER"]
    recipients=[x.strip() for x in os.environ["EMAIL_TO"].split(",") if x.strip()]
    market_context = market_context or {}
    market_summary = market_context.get("summary", {})
    industry_context = market_summary.get("industry", {})
    concept_context = market_summary.get("concept", {})
    context_text = (
        f"市场环境数据：{market_context.get('status','MISSING')}；"
        f"行业涨幅均值 {industry_context.get('average_change_pct')}%、上涨比例 {industry_context.get('positive_change_ratio')}、"
        f"量能变化 {industry_context.get('average_volume_change_pct')}%、正流入比例 {industry_context.get('positive_main_flow_ratio')}；"
        f"概念涨幅均值 {concept_context.get('average_change_pct')}%、上涨比例 {concept_context.get('positive_change_ratio')}、"
        f"量能变化 {concept_context.get('average_volume_change_pct')}%、正流入比例 {concept_context.get('positive_main_flow_ratio')}。"
    )
    plain=[f"日期：{date}",f"沪深主板同时符合A/B形态且收盘涨停：{len(candidates)}只",
           "筛选口径为AB形态（A或B）与收盘涨停的交集；非并集。",context_text]
    html=[f"<html><body><h2>A股收盘筛选｜{date}</h2>",
          f"<p>沪深主板同时符合A/B形态（A或B）且收盘涨停：<b>{len(candidates)}只</b>。仅列交集，不列AB或涨停单独命中者。</p>",
          f"<p>{context_text}</p>"]
    inline_images=[]
    for board in main_boards:
        group=[x for x in candidates if x["board"]==board]
        html.append(f"<h3>{board_names[board]}｜{len(group)}只</h3>")
        for rec in group:
            p=make_chart(rec, boards[board]["history"][rec["full_code"]], out_dir)
            cid=f'c-{board}-{rec["code"]}'
            html.append(f'<h4>{rec["code"]} {rec["name"]}｜{" / ".join(rec["types"])}</h4>')
            html.append(f'<p>收盘 {rec["close"]:.2f}｜涨停价 {rec["limit_price"]:.2f}｜量比 {rec["volume_ratio"]:.2f}｜MA5乖离 {rec["ma5_deviation_pct"]:.2f}%</p><img src="cid:{cid}" style="max-width:100%;height:auto">')
            inline_images.append((cid, p.name, p.read_bytes(), "png"))
    if not candidates: html.append("<p>今日无股票同时满足交集条件。</p>")
    html.append("<p>附件：沪深主板全市场逐股筛选结果.csv、交集候选股票.csv。</p></body></html>")
    attachments=[(p.name, p.read_bytes(), "csv") for p in (all_csv,candidate_csv)]
    msg=build_related_message(
        subject=f"A股收盘筛选｜沪深主板AB形态∩涨停｜{date}",
        sender=user,
        recipients=recipients,
        plain_text="\n".join(plain),
        html_text="\n".join(html),
        inline_images=inline_images,
        attachments=attachments,
    )
    send_mime_message(
        msg,
        host=host,
        port=port,
        username=user,
        password=os.environ["SMTP_PASSWORD"],
        recipients=recipients,
        timeout=25,
    )
    return f"SMTP_ACCEPTED_INLINE_CHARTS:{len(inline_images)}"


