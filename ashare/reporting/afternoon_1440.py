"""14:40 report artifact generation; strategy and delivery are separate layers."""

from ashare.reporting.files import write_csv_rows, write_json_report
from ashare.reporting.templates.afternoon_1440 import render_email as render_afternoon_email
from ashare.reporting.lifecycle import save_email_draft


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



# Chart rendering belongs to reporting, never orchestration or analysis.
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib import font_manager
from ashare.reporting.charts import draw_candlesticks_and_volume


def _configure_cjk_font():
    available={item.name for item in font_manager.fontManager.ttflist}
    for family in ("Noto Sans CJK SC","Noto Sans CJK TC","Noto Sans CJK JP","WenQuanYi Zen Hei","Microsoft YaHei","SimHei"):
        if family in available:
            plt.rcParams["font.sans-serif"]=[family,"DejaVu Sans"]
            break
    plt.rcParams["axes.unicode_minus"]=False


def save_candidate_chart(stock, rec, trade_date, history, out_dir):
    _configure_cjk_font()
    if history is None or history.empty:
        raise RuntimeError("No persisted daily history available for candidate chart")
    d=history.copy()
    d["date"]=pd.to_datetime(d["date"],errors="coerce")
    d=d[d["date"] < pd.Timestamp(trade_date)].copy()
    cutoff=pd.Timestamp(trade_date)-pd.DateOffset(months=3)
    d=d[d["date"] >= cutoff].copy()
    current=pd.DataFrame([{
        "date":pd.Timestamp(trade_date),"open":rec["session_open"],
        "high":rec["session_high"],"low":rec["session_low"],
        "close":rec["session_close"],"volume":rec["today_cum_volume_to_1440"],
    }])
    d=pd.concat([d[["date","open","high","low","close","volume"]],current],ignore_index=True)
    d=d.sort_values("date").drop_duplicates("date",keep="last").reset_index(drop=True)
    if len(d)<30:
        raise RuntimeError(f"Only {len(d)} persisted daily bars in three-month chart window")
    for window in (5,10,20,60):
        d[f"ma{window}"]=d["close"].rolling(window,min_periods=window).mean()
    folder=out_dir/"charts"; folder.mkdir(parents=True,exist_ok=True)
    filename=f'{stock["board"]}_{stock["code"]}_daily_3m.png'; path=folder/filename
    fig,(ax,volax)=plt.subplots(2,1,figsize=(13,8),sharex=True,gridspec_kw={"height_ratios":[3,1]})
    xs=draw_candlesticks_and_volume(
        ax,volax,d.itertuples(index=False),
        up_color="#e60000",down_color="#00a32a",
        candle_width=0.64,volume_width=0.64,
        wick_linewidth=0.9,body_linewidth=0.9,volume_linewidth=0.9,
    )
    for n in (5,10,20,60):
        ax.plot(xs,d[f"ma{n}"],linewidth=0.9,label=f"MA{n}")
    ax.axvline(len(d)-1,color="#555555",linestyle="--",linewidth=0.9,label="选股日")
    ax.set_title(f'{stock["code"]} {stock["name"]}｜近3个月日线｜选股日 {trade_date}｜形态 {"/".join(rec["types"])}')
    ax.set_ylabel("价格"); ax.grid(True,alpha=.18); ax.legend(loc="upper left",ncol=5,fontsize=8)
    volax.set_ylabel("成交量"); step=max(1,len(d)//9)
    volax.set_xticks(xs[::step]); volax.set_xticklabels([x.strftime("%m-%d") for x in d["date"].iloc[::step]],rotation=0)
    volax.grid(True,axis="y",alpha=.18)
    fig.tight_layout(); fig.savefig(path,dpi=145); plt.close(fig)
    return f"charts/{filename}"


def build_email_draft(report, csv_paths, out_dir):
    return save_email_draft(render_afternoon_email(report, out_dir, csv_paths), out_dir)
