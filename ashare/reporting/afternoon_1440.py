"""14:40 afternoon-scan business report generation and delivery.

The scanner owns data acquisition, analysis and call timing. This module owns
the existing 14:40 report files, email wording, inline chart selection and CSV
attachment contract. It does not recalculate strategy eligibility or scores.
"""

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

