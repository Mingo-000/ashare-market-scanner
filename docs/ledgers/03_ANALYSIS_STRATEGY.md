# 03｜分析与评分策略｜领域台账

更新日期：2026-12-12（北京时间）

## 1. 职责范围
指标与特征、市场环境、分析流程、策略硬条件、候选筛选、评分和排序。

## 2. 当前有效规则
- 分析层只消费A层已采集并保存的数据，不承担外部行情采集。
- Features只计算可复用的数据事实；Strategies负责硬条件、候选资格、评分和排序。
- 硬条件优先于评分；评分不得放宽候选资格。
- 同名特征只有输入、窗口、单位、截止时点和缺失处理一致时才能共用；历史路径差异不得静默统一。
- 不读取信号时点之后的数据；策略和参数版本必须可追溯。

## 3. 已完成的重要修复

- **09:26分析编排结果契约修复（已合并）**：PR [#59](https://github.com/Mingo-000/ashare-market-scanner/pull/59)，Merge SHA `64c1b2dbbc5d0a627665a76c315b654d0258c59f`。分析结果显式返回 `data_quality_status`；当正式Workflow关闭市场行情采集（`COLLECT_MARKET=false`）时，编排测试按 `NOT_REQUESTED` 验证市场上下文，不将其误判为个股竞价数据质量失败。未改变策略硬条件或评分规则。

## 3. 当前重要事项
市场行业/概念数据源仍在开发和验证阶段；在数据源完成前，不恢复依赖该数据的市场行情开关。

## 4. 技术索引
- 分析输入契约：`analysis/INPUT_CONTRACTS.md`
- 当前分析与策略分层：`STRATEGY_LAYER_REFACTOR.md`
- 09:26竞价策略规则及待确认边界：`AUCTION_0925_STRATEGY_CONTRACT.md`
- 具体实现以main中的`ashare/analysis/`、`ashare/features/`和`ashare/strategies/`为准。
