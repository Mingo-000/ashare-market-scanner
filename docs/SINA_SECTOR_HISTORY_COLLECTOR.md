# Sina行业/概念板块历史日线采集器

## 范围

本功能仅新增新浪行业、概念板块历史日线采集能力。它与既有09:26/14:40/15:30实时聚合快照分离，也不触发成分股更新、资金流采集或个股日线采集。

## 接口方案与验证限制

- 请求端点：CN_MarketData.getKLineData。
- 周期参数：scale=240（日线）；使用新浪分类树/聚合列表中的板块代码原样作为symbol，例如行业new_*、概念gn_*/chgn_*。
- 返回日期字段兼容day/date/trade_date；OHLCV必填，amount若源端返回则保留，否则为空，不用成交额推算。
- 公开文档明确该历史K线端点/页面用于指数日线，但没有证明所有新浪行业/概念虚拟板块代码均受支持。因此本实现将其作为待真实接口验证的实验性协议；离线测试通过不代表新浪端点对全部板块有效。不得在未完成真实接口覆盖测试前运行半年全量回补或将数据标为正式验收。
- 成交量单位在该板块接口下尚未验证，manifest明确标记SOURCE_NATIVE_UNVERIFIED，不做手/股换算。

## 调用方式

    from ashare.collectors.sina_sector_history import SinaSectorHistoryCollector
    result = SinaSectorHistoryCollector().collect_range(
        start_date="2026-06-01", end_date="2026-12-04",
    )

该方法只执行被调用时指定的历史区间，不自动启动。当前不增加工作流或定时任务。

## 数据和失败策略

- 只读最近一份已发布的Sina成分基准中的index_available=true板块主表；不会刷新成分股。
- 输出到云端data/market_context/sina_sectors/history/daily/{start}_{end}/，每板块一个CSV，另有manifest。
- 每个板块文件记录source、类型、代码、名称、OHLCV、可得时的amount、单位状态和采集时间。
- 同一区间输出目录已存在时拒绝覆盖。
- 任一板块失败、熔断或各板块交易日期集合不一致时，不发布任何部分数据，只保存诊断报告。
- 不写GitHub data分支，不改变既有实时快照文件或个股日线数据。
