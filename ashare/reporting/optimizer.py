"""Markdown report rendering for dynamic parameter optimization."""

import json


def render_optimizer_markdown(dates, signal_dates, split, worker_count, best):
    report=["# A股动态参数优化 V3","",
      "- 数据窗口：%s 至 %s；信号日 %d 天"%(dates[0],dates[-1],len(signal_dates)),
      "- 参数搜索：每条路径 3,000 组，合计 6,000 组；并行 worker：%d"%worker_count,
      "- 训练集：前 %d 个信号日；样本外测试集：最后 %d 个信号日（不参与参数选择）"%(split,len(signal_dates)-split),
      "- 目标函数同时考虑训练集日均净收益、日胜率、Profit Factor 和最大回撤；另设最少交易数门槛。",
      "- 两条交易路径分别优化，不混合排名。成本按双边佣金、卖出印花税、过户费及每边10bps滑点估算。",
      "- 板块环境使用四板块个股横截面广度、中位涨幅、成交量比、成交额变化和5日中位涨幅趋势；成交额变化不等于资金净流入。",
      "- 当前没有历史行业/概念成分映射和概念指数日线，故未纳入概念级回测。",""]
    for path,cfg in best.items():
        report.extend(["## "+path,"",
          "- 最优训练参数："+json.dumps(cfg,ensure_ascii=False,sort_keys=True),
          "- 样本外：交易日 %s；交易笔数 %s；日胜率 %s%%；日均净收益 %s%%；PF %s；复合收益 %s%%；最大回撤 %s%%"%
          (cfg.get("test_trade_days"),cfg.get("test_trades"),cfg.get("test_daily_win_rate_pct"),
           cfg.get("test_mean_daily_net_pct"),cfg.get("test_profit_factor"),
           cfg.get("test_total_compound_return_pct"),cfg.get("test_max_drawdown_pct")),""])
    report.extend(["## 防止过拟合的说明","",
      "- 最优参数只根据训练集排序，最后%d个信号日作为样本外验证。"%(len(signal_dates)-split),
      "- 6,000组搜索仍可能产生参数选择偏差；不能把样本外一次结果当作稳定收益保证。",
      "- 后续应增加滚动窗口、更多历史市场阶段、行业/概念历史数据和实际成交约束。","",
      "## 文件","",
      "- v3_same_day_close_top_results.csv：收盘买入路径前500组参数及训练/样本外表现",
      "- v3_limit_up_next_open_top_results.csv：涨停次日开盘路径前500组参数及训练/样本外表现",
      "- v3_oos_daily_picks.csv：最优参数在样本外的每日选股",
      "- v3_board_market_context.csv：四板块及全市场环境代理指标",
      "- v3_summary.json：完整参数和结果汇总"])
    return "\n".join(report)+"\n"
