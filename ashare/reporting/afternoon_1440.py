"""14:40 afternoon-scan business report generation and delivery.

The scanner owns data acquisition, analysis and call timing. This module owns
the existing 14:40 report files, email wording, inline chart selection and CSV
attachment contract. It does not recalculate strategy eligibility or scores.
"""
import os

from ashare.reporting.mime import build_related_message
from ashare.reporting.smtp import send_mime_message
from ashare.reporting.files import write_csv_rows, write_json_report


def save_screening_csvs(report, out_dir):
    all_path=out_dir/"全市场逐股筛选结果.csv"
    candidate_path=out_dir/"候选股票明细.csv"
    all_rows=[r for b in report["boards"] for r in b.get("all_stock_rows",[])]
    candidate_rows=[c for b in report["boards"] for c in b.get("candidates",[]) if c.get("final_candidate")]
    write_csv_rows(
        all_path, all_rows, exclude_nested=True, list_delimiter=";",
        empty_rows=[{"message":"No screening rows"}],
    )
    write_csv_rows(
        candidate_path, candidate_rows, exclude_nested=True, list_delimiter=";",
        empty_rows=[{"message":"No screening rows"}],
    )
    report["csv_attachments"]={"all_market":{"file":all_path.name,"rows":len(all_rows)},
                               "candidates":{"file":candidate_path.name,"rows":len(candidate_rows)}}
    return [all_path,candidate_path]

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

def write_reports(report, out_dir):
    clean={k:v for k,v in report.items()}
    for b in clean["boards"]: b.pop("validation_rows",None)
    write_json_report(out_dir/"four_board_afternoon_report.json",clean)
    md=[f"# A股四大板块尾盘筛选 {report['trade_date']}","",f"- 候选总数：{report['candidate_total']}",f"- 总体状态：{report['overall_status']}",f"- 邮件状态：{report.get('email_status','PENDING')}",""]
    for b in report["boards"]:
        md += [f"## {b['board_name']}","|过滤步骤|通过|本步淘汰|","|---|---:|---:|"]
        md += [f"|{x['filter']}|{x['passed']}|{x['eliminated']}|" for x in b["filter_stages"]]
        md += [f"- 覆盖率：{b['coverage']:.2%}；状态：{b['status']}；候选：{b['candidate_count']}",""]
        for c in b.get("candidates",[]):
            md += [f"### {c['code']} {c['name']}（{'/'.join(c['types'])}）",
              f"- 14:40价格：{c['session_close']:.2f}；MA5：{c['ma5']:.2f}；乖离率：{c['ma5_deviation_pct']:.2f}%",
              f"- 当日截至14:40累计量/昨全天：{c['today_vs_previous_day_volume_multiple'] if c['today_vs_previous_day_volume_multiple'] is not None else 'NA'}；昨量/此前3日均量：{c['yesterday_vs_previous_3day_avg_multiple'] if c['yesterday_vs_previous_3day_avg_multiple'] is not None else 'NA'}",
              f"- 下影线：{c['lower_shadow_ratio']:.1%}；上影线：{c['upper_shadow_ratio']:.1%}；收盘位置：{c['close_position']:.1%}",
              f"- 初始评分：{c.get('score_total','NA')}/100（形态{c.get('score_shape','NA')}、成交量{c.get('score_volume','NA')}、MA5{c.get('score_ma5','NA')}、K线{c.get('score_candle','NA')}、价格{c.get('score_price','NA')}）",
              f"- 形态解读：{c['pattern']}",
              (f"![{c['code']} {c['name']} 11/26 intraday chart]({c['chart_file']})" if c.get('chart_file') else "- 分时图未生成"),""]
    md += ["## 选股口径","- 仅A/B形态通过者进入候选；14:40涨停只作为附加标签，不单独纳入候选。","- 初始100分排序：形态30、成交量25、MA5位置20、K线质量15、价格位置10；不改变A/B硬条件。","- 覆盖率和个别缺失股票仅作运行诊断，不作为选股门槛；缺失股票保留在全量CSV。","- 当日截至14:40累计成交量/前一交易日全天成交量：1.1–3.5倍","- 昨日成交量/此前3个交易日全天均量：≤0.85","- MA5乖离率：0%–6%","- 下影线比例不设比例门槛，仅要求14:40价格高于当日最低价","- 上影线比例：≤45%","- CSV：四板块逐股14:40 OHLCV及衍生指标。"]
    (out_dir/"four_board_afternoon_report.md").write_text("\n".join(md)+"\n",encoding="utf-8")

