"""Markdown report rendering for the daily historical replay."""

def render_replay_markdown(dates, signal_dates, total, close_n, obs_n, buy_n, summary):
    lines=["# A股日线第二轮回测 v2","",
           "- 数据窗口：%s 至 %s，共60个共同交易日文件"%(dates[0],dates[-1]),
           "- 选股日：%d天（前5个交易日仅作形态预热；末端不足的未来收益按缺失处理，不补造数据）"%len(signal_dates),
           "- 候选事件：%d；当日收盘参考可买：%d；涨停次日观察：%d；次日开盘假设可买：%d"%(total,close_n,obs_n,buy_n),
           "- A/B为可重叠标签，不作为两套互斥策略。",
           "- 非涨停候选以选股日收盘价为买入参考；收盘涨停候选不计入当日买入，转入次日观察池，次日高开且非一字涨停时按开盘价假设成交。",
           "- 收益按买入后第1/2/3/5个完整交易日收盘计算，遵守T+1。",
           "- 默认成本：买卖双边佣金各0.03%、卖出印花税0.05%、双边过户费各0.001%；滑点敏感性为每边0/5/10/20bps。",
           "- 日线无法证明开盘后承接、排队成交、尾盘集合竞价真实成交；一字涨停次日按不可成交处理。",
           "- 未计最低5元佣金、整手约束、账户规模冲击成本；历史退市股仅覆盖历史接口可返回部分。",
           "- 日线全天量比不等价于14:45累计量比；本轮是日线代理模型，不声称复现14:45信号。",
           "- Top3/5/10资金曲线为每日收盘买入、下一交易日收盘退出的一日非重叠组合；其他持有期为事件/选股日等权统计。",
           "","## 默认10bps/每边成本下的路径统计","","|交易路径|持有期|事件数|事件胜率|事件平均净收益|选股日胜率|选股日平均净收益|","|---|---:|---:|---:|---:|---:|---:|"]
    for item in summary:
        e=item["event_weighted"]; d=item["signal_day_equal_weighted"]
        lines.append("|%s|%d|%s|%s|%s|%s|%s|"%(item["trade_path"],item["holding_sessions_after_entry"],
          e["n"],e["win_rate_pct"],e["mean_net_pct"],d["win_rate_pct"],d["mean_net_pct"]))
    lines.extend(["","## 输出文件","",
      "- hybrid_daily_v2_candidates.csv：候选及交易路径明细",
      "- hybrid_daily_v2_daily_summary.csv：逐日候选与可买数量",
      "- hybrid_daily_v2_nextday_gap_bins.csv：涨停次日高开幅度分箱",
      "- hybrid_daily_v2_topn_portfolio.csv：Top3/5/10每日一日组合净值与回撤",
      "- hybrid_daily_v2_cost_sensitivity.csv：滑点敏感性",
      "- hybrid_daily_v2_tuowei_20261126_case.csv：拓维信息11月26日案例核验",
      "- hybrid_daily_v2_summary.json：结构化汇总及数据质量报告"])
    return "\n".join(lines)+"\n"
