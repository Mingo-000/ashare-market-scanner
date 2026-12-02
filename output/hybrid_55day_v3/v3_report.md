# A股动态参数优化 V3

- 数据窗口：2026-09-01 至 2026-12-01；信号日 55 天
- 参数搜索：每条路径 3,000 组，合计 6,000 组；并行 worker：2
- 训练集：前 35 个信号日；样本外测试集：最后 20 个信号日（不参与参数选择）
- 目标函数同时考虑训练集日均净收益、日胜率、Profit Factor 和最大回撤；另设最少交易数门槛。
- 两条交易路径分别优化，不混合排名。成本按双边佣金、卖出印花税、过户费及每边10bps滑点估算。
- 板块环境使用四板块个股横截面广度、中位涨幅、成交量比、成交额变化和5日中位涨幅趋势；成交额变化不等于资金净流入。
- 当前没有历史行业/概念成分映射和概念指数日线，故未纳入概念级回测。

## same_day_close

- 最优训练参数：{"board_amount_min": -10, "board_median_min": 0.5, "board_min": 0, "board_trend_min": -2, "close_min": 0.55, "dev_max": 6, "gap_max": null, "gap_min": null, "market_min": 55, "path": "same_day_close", "pattern": "B", "profile": "gap_select", "ret_min": 0.25, "shrink_max": 0.8, "test_avg_picks_per_trade_day": 8.571, "test_daily_win_rate_pct": 71.43, "test_max_drawdown_pct": -0.816, "test_mean_daily_net_pct": 1.1489, "test_profit_factor": 8.6334, "test_total_compound_return_pct": 8.241, "test_trade_days": 7, "test_trades": 60, "top_n": 10, "train_avg_picks_per_trade_day": 9.3, "train_daily_win_rate_pct": 60.0, "train_max_drawdown_pct": -1.635, "train_mean_daily_net_pct": 0.5336, "train_objective": 0.978, "train_profit_factor": 2.5738, "train_total_compound_return_pct": 5.325, "train_trade_days": 10, "train_trades": 93, "upper_max": 0.35, "vol_max": 5.5, "vol_min": 1.0}
- 样本外：交易日 7；交易笔数 60；日胜率 71.43%；日均净收益 1.1489%；PF 8.6334；复合收益 8.241%；最大回撤 -0.816%

## limit_up_next_open

- 最优训练参数：{"board_amount_min": 0, "board_median_min": 0, "board_min": 40, "board_trend_min": -2, "close_min": 0.55, "dev_max": 8, "gap_max": 10, "gap_min": 1, "market_min": 25, "path": "limit_up_next_open", "pattern": "either", "profile": "board_follow", "ret_min": -1.0, "shrink_max": 1.0, "test_avg_picks_per_trade_day": 4.25, "test_daily_win_rate_pct": 50.0, "test_max_drawdown_pct": -3.73, "test_mean_daily_net_pct": 0.0018, "test_profit_factor": 1.0017, "test_total_compound_return_pct": -0.118, "test_trade_days": 4, "test_trades": 17, "top_n": 5, "train_avg_picks_per_trade_day": 3.5, "train_daily_win_rate_pct": 58.33, "train_max_drawdown_pct": -10.691, "train_mean_daily_net_pct": 0.5735, "train_objective": 0.42105, "train_profit_factor": 1.3399, "train_total_compound_return_pct": 5.492, "train_trade_days": 12, "train_trades": 42, "upper_max": 0.65, "vol_max": 5.5, "vol_min": 1.3}
- 样本外：交易日 4；交易笔数 17；日胜率 50.0%；日均净收益 0.0018%；PF 1.0017；复合收益 -0.118%；最大回撤 -3.73%

## 防止过拟合的说明

- 最优参数只根据训练集排序，最后20个信号日作为样本外验证。
- 6,000组搜索仍可能产生参数选择偏差；不能把样本外一次结果当作稳定收益保证。
- 后续应增加滚动窗口、更多历史市场阶段、行业/概念历史数据和实际成交约束。

## 文件

- v3_same_day_close_top_results.csv：收盘买入路径前500组参数及训练/样本外表现
- v3_limit_up_next_open_top_results.csv：涨停次日开盘路径前500组参数及训练/样本外表现
- v3_oos_daily_picks.csv：最优参数在样本外的每日选股
- v3_board_market_context.csv：四板块及全市场环境代理指标
- v3_summary.json：完整参数和结果汇总
