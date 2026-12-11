"""09:26 auction email template; presentation only, no strategy rules."""
from html import escape
from typing import Any, Mapping, Sequence
from ashare.reporting.templates.common import render_email_document

def _market_context_line(market_context:Mapping[str,Any])->str:
    s=market_context.get("summary",{}); i=s.get("industry",{}); c=s.get("concept",{})
    return ("市场环境：{st}；行业涨幅均值 {ia}%，上涨比例 {ip}，量能变化 {iv}%；概念涨幅均值 {ca}%，上涨比例 {cp}，量能变化 {cv}。").format(st=escape(str(market_context.get("collection_status",market_context.get("status","MISSING")))),ia=escape(str(i.get("average_change_pct","NA"))),ip=escape(str(i.get("positive_change_ratio","NA"))),iv=escape(str(i.get("average_volume_change_pct","NA"))),ca=escape(str(c.get("average_change_pct","NA"))),cp=escape(str(c.get("positive_change_ratio","NA"))),cv=escape(str(c.get("average_volume_change_pct","NA"))))

def render_auction_html(trade_date:str,recommendations:Sequence[Mapping[str,Any]],market_context:Mapping[str,Any],strategy_rules_status:str,pool_count:int)->str:
    market_enabled=bool(market_context.get("collection_selection",{}).get("collect_market",False))
    market_status=str(market_context.get("collection_status",market_context.get("status","MISSING")))
    if recommendations:
        board_order=("main_sh","main_sz","chinext","star")
        board_labels={"main_sh":"沪市主板","main_sz":"深市主板","chinext":"创业板","star":"科创板"}
        grouped={b:[] for b in board_order}
        board_aliases={"SH":"main_sh","SZ":"main_sz","CY":"chinext","STAR":"star","沪市主板":"main_sh","深市主板":"main_sz","创业板":"chinext","科创板":"star"}
        for rec in recommendations:
            raw_board=str(rec.get("board","main_sh"))
            board=board_aliases.get(raw_board,raw_board)
            grouped.setdefault(board,[]).append(rec)
        header="".join(f"<th colspan='2' style='padding:6px;background:#294766;color:#fff;text-align:center'>{board_labels.get(b,b)}</th>" for b in board_order)
        subheader="".join("<th style='padding:5px;background:#eaf0f6;text-align:left'>股票名称</th><th style='padding:5px;background:#eaf0f6;text-align:right'>评分</th>" for _ in board_order)
        height=max((len(grouped.get(b,[])) for b in board_order),default=0)
        body_rows=[]
        for idx in range(height):
            cells=[]
            for board in board_order:
                group=grouped.get(board,[])
                rec=group[idx] if idx<len(group) else None
                cells.extend([
                    f"<td style='padding:5px;border-bottom:1px solid #e5ebf2;white-space:nowrap'>{escape(str(rec.get('name','')))}</td>" if rec else "<td></td>",
                    f"<td style='padding:5px;border-bottom:1px solid #e5ebf2;text-align:right'>{escape(str(rec.get('auction_score','—')))}</td>" if rec else "<td></td>",
                ])
            body_rows.append("<tr>"+"".join(cells)+"</tr>")
        matrix=f"<table style='width:100%;border-collapse:collapse;font-size:11px;line-height:1.3'><thead><tr>{header}</tr><tr>{subheader}</tr></thead><tbody>{''.join(body_rows)}</tbody></table>"
        strategy=f"<p>策略输出的可执行买入信号：<b>{len(recommendations)}只</b></p>{matrix}"
    elif strategy_rules_status=="NOT_CONFIGURED": strategy="<p>本次未生成可执行买入推荐。</p><p>竞价策略的专属买入条件、风险条件和评分规则尚未配置并验收。竞价涨幅作为连续特征保留，不设置固定涨幅门槛；报告不会自行推导买入信号。</p>"
    else: strategy="<p>本次没有符合已配置策略条件的买入信号。</p>"
    failures=[{"type":x.get("type","采集异常"),"status":x.get("status","UNKNOWN"),"detail":str(x.get("detail",x.get("missing_sources",x.get("missing_files","—"))))} for x in market_context.get("failure_types",[]) or []] if market_enabled else []
    return render_email_document(title="09:26 竞价分析",trade_date=str(trade_date),status=market_status if market_enabled else strategy_rules_status,data_quality=str(market_context.get("data_quality_status","UNASSESSED")),overview_rows=[("分析股票池",f"{int(pool_count)}只"),("策略规则状态",strategy_rules_status),("买入推荐",f"{len(recommendations)}只")],sections=([("市场行情",f"<p>{_market_context_line(market_context)}</p>")] if market_enabled else [])+[("策略结果",strategy)],failures=failures,footer="全池股票、数据状态、策略状态及未通过原因均保留在附件CSV。")
