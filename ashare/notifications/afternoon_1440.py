"""14:40 report notification dispatch; formatting is preserved from the existing contract."""
import os
from ashare.notifications.mime import build_related_message
from ashare.notifications.smtp import send_mime_message

def send_email(report, csv_paths, out_dir):
    required=["SMTP_HOST","SMTP_PORT","SMTP_USER","SMTP_PASSWORD","EMAIL_TO"]
    missing=[x for x in required if not os.getenv(x)]
    if missing:return "NOT_SENT_MISSING_SECRETS:"+",".join(missing)
    host=os.environ["SMTP_HOST"]; port=int(os.environ["SMTP_PORT"]); user=os.environ["SMTP_USER"]
    recipients=[x.strip() for x in os.environ["EMAIL_TO"].split(",") if x.strip()]
    d=report["trade_date"]
    total=report["candidate_total"]
    ab_total=report.get("ab_candidate_total",0); limit_total=report.get("limit_up_total",0)
    overlap=report.get("overlap_total",0)
    market_context = report.get("market_context", {})
    market_summary = market_context.get("summary", {})
    industry_context = market_summary.get("industry", {})
    concept_context = market_summary.get("concept", {})
    plain=[f"A股尾盘筛选日期：{d}",f"AB形态候选：{total}只；其中14:40涨停：{limit_total}只。",
           f"市场环境数据：{market_context.get('status','MISSING')}；行业涨幅均值 {industry_context.get('average_change_pct')}%；上涨比例 {industry_context.get('positive_change_ratio')}；量能变化 {industry_context.get('average_volume_change_pct')}%；正流入比例 {industry_context.get('positive_main_flow_ratio')}；概念涨幅均值 {concept_context.get('average_change_pct')}%；上涨比例 {concept_context.get('positive_change_ratio')}；量能变化 {concept_context.get('average_volume_change_pct')}%；正流入比例 {concept_context.get('positive_main_flow_ratio')}。",
           "候选仅限A/B形态通过的股票；涨停只作为附加标签，不单独纳入候选。",
           "初始100分评分仅用于候选排序，不代表成功概率；权重：形态30、成交量25、MA5位置20、K线质量15、价格位置10。",
           "邮件正文只列通过A/B的推荐股；全市场逐股结果（含未通过和数据异常）在CSV附件。",
           "日线图截至选股日，包含OHLC、成交量及MA5/MA10/MA20/MA60。"]
    for b in report["boards"]:
        for c in b.get("candidates",[]):
            plain.append(f'{b["board_name"]} {c["code"]} {c["name"]}｜{"/".join(c["types"])}｜评分 {c.get("score_total","NA")}/100｜形态{c.get("score_shape","NA")} 成交量{c.get("score_volume","NA")} MA5{c.get("score_ma5","NA")} K线{c.get("score_candle","NA")} 价格{c.get("score_price","NA")}')
    html=["<html><body style='font-family:-apple-system,BlinkMacSystemFont,Arial,sans-serif;font-size:14px;line-height:1.5'>",
          f"<h2>A股尾盘筛选｜{d}</h2>",
          f"<p>AB形态候选：<b>{total}只</b>；其中14:40涨停：{limit_total}只。候选仅限A/B形态通过的股票；涨停只作为附加标签，不单独纳入候选。</p>",
          f"<p>市场环境：{market_context.get('status','MISSING')}；行业涨幅均值 {industry_context.get('average_change_pct')}%、上涨比例 {industry_context.get('positive_change_ratio')}、量能变化 {industry_context.get('average_volume_change_pct')}%、正流入比例 {industry_context.get('positive_main_flow_ratio')}；概念涨幅均值 {concept_context.get('average_change_pct')}%、上涨比例 {concept_context.get('positive_change_ratio')}、量能变化 {concept_context.get('average_volume_change_pct')}%、正流入比例 {concept_context.get('positive_main_flow_ratio')}。</p>",
          "<p>邮件正文仅展示候选股近三个月日线图；全市场逐股筛选结果和候选股明细已分别作为CSV附件。</p>",
          "<p>图表为日K线（OHLC），含成交量、MA5/MA10/MA20/MA60；最右侧虚线为选股日，图表不包含选股日之后的数据。</p>"]
    inline_images=[]
    for b in report["boards"]:
        html.append(f"<h3>{b['board_name']}｜合并{b['candidate_count']}只（AB {b.get('ab_candidate_count',0)}；涨停 {b.get('limit_up_count',0)}）</h3>")
        if not b["candidates"]:
            html.append("<p>无候选股。</p>"); continue
        for c in b["candidates"]:
            chart=c.get("chart_file"); chart_path=(out_dir/chart) if chart else None
            html.append(f"<h4>{c['code']} {c['name']}｜{'/'.join(c['types'])}｜评分 {c.get('score_total','NA')}/100</h4>")
            html.append(f"<p>形态 {c.get('score_shape','NA')}/30｜成交量 {c.get('score_volume','NA')}/25｜MA5位置 {c.get('score_ma5','NA')}/20｜K线质量 {c.get('score_candle','NA')}/15｜价格位置 {c.get('score_price','NA')}/10</p>")
            if chart_path and chart_path.is_file():
                cid=f"daily-{b['board']}-{c['code']}"
                html.append(f"<img src='cid:{cid}' alt='{c['code']} {c['name']} 三个月日线图' style='display:block;width:100%;max-width:820px;height:auto;margin:8px 0 22px'>")
                with chart_path.open("rb") as image_file:
                    inline_images.append((cid, chart_path.name, image_file.read(), None))
            else:
                html.append(f"<p>日线图生成失败：{c.get('chart_error','未生成图表')}</p>")
    html.append("<p>CSV附件：全市场逐股筛选结果.csv；候选股票明细.csv。</p></body></html>")
    attachments=[(csv_path.name, csv_path.read_bytes(), "csv") for csv_path in csv_paths]
    msg=build_related_message(
        subject=f"A股尾盘筛选｜三个月日线图｜{d}",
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
    return f"SMTP_ACCEPTED_INLINE_DAILY_CHARTS:{len(inline_images)}"


__all__ = ["send_email"]
