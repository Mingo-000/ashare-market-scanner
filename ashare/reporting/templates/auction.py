"""09:26 auction email template; presentation only, no strategy rules."""
from html import escape
from typing import Any, Mapping, Sequence
from ashare.reporting.templates.common import render_email_document

def _market_context_line(market_context:Mapping[str,Any])->str:
    s=market_context.get("summary",{}); i=s.get("industry",{}); c=s.get("concept",{})
    return ("市场环境：{st}；行业涨幅均值 {ia}%，上涨比例 {ip}，量能变化 {iv}%；概念涨幅均值 {ca}%，上涨比例 {cp}，量能变化 {cv}。").format(st=escape(str(market_context.get("collection_status",market_context.get("status","MISSING")))),ia=escape(str(i.get("average_change_pct","NA"))),ip=escape(str(i.get("positive_change_ratio","NA"))),iv=escape(str(i.get("average_volume_change_pct","NA"))),ca=escape(str(c.get("average_change_pct","NA"))),cp=escape(str(c.get("positive_change_ratio","NA"))),cv=escape(str(c.get("average_volume_change_pct","NA"))))

def render_auction_html(trade_date:str,recommendations:Sequence[Mapping[str,Any]],market_context:Mapping[str,Any],strategy_rules_status:str,pool_count:int)->str:
    market_status=str(market_context.get("collection_status",market_context.get("status","MISSING")))
    if recommendations:
        rows="".join(f"<tr><td>{escape(str(r.get('code','')))} {escape(str(r.get('name','')))}</td><td>{escape(str(r.get('auction_change_pct','NA')))}%</td><td>{escape(str(r.get('auction_score','NA')))}</td></tr>" for r in recommendations)
        strategy=f"<p>策略输出的可执行买入信号：<b>{len(recommendations)}只</b></p><table style='width:100%;border-collapse:collapse;font-size:12px'><tr><th align='left'>股票</th><th align='left'>竞价涨幅</th><th align='left'>评分</th></tr>{rows}</table>"
    elif strategy_rules_status=="NOT_CONFIGURED": strategy="<p>本次未生成可执行买入推荐。</p><p>竞价策略的专属买入条件、风险条件和评分规则尚未配置并验收。竞价涨幅作为连续特征保留，不设置固定涨幅门槛；报告不会自行推导买入信号。</p>"
    else: strategy="<p>本次没有符合已配置策略条件的买入信号。</p>"
    failures=[{"type":x.get("type","市场数据"),"status":x.get("status","UNKNOWN"),"detail":f"行业覆盖 {x.get('industry_sector_daily_coverage','—')}；概念覆盖 {x.get('concept_sector_daily_coverage','—')}；成分覆盖 {x.get('membership_sector_coverage','—')}；缺失 {x.get('missing_sources',x.get('missing_files','—'))}"} for x in market_context.get("failure_types",[]) or []]
    return render_email_document(title="09:26 竞价分析",trade_date=str(trade_date),status=market_status,data_quality=str(market_context.get("data_quality_status","UNASSESSED")),overview_rows=[("分析股票池",f"{int(pool_count)}只"),("策略规则状态",strategy_rules_status),("买入推荐",f"{len(recommendations)}只"),("市场环境",market_status)],sections=[("市场行情",f"<p>{_market_context_line(market_context)}</p>"),("策略结果",strategy)],failures=failures,footer="全池股票、数据状态、策略状态及未通过原因均保留在附件CSV。")
