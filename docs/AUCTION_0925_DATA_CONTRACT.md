# 09:25竞价数据契约

状态：\`CONFIRMED_REQUIREMENT / IMPLEMENTED_IN_COLLECTOR_PENDING_CI\`  
更新：2026-12-05（北京时间）  
适用模块：\`ashare/collectors/auction.py\`

## 1. 已确认的数据使用方案

用户已明确：当前AKShare不提供09:15–09:25逐分钟详细拟撮合价量、未匹配量及方向，因此第一阶段先以**09:26竞价结束后的供应商数据行**作为竞价分析的数据基础。

必须保留三个不同时间概念：

| 字段 | 值/含义 |
|---|---|
| \`business_signal_time\` | \`09:25\`，策略代表的竞价结束业务时点 |
| \`source_timestamp\` | 原样保留供应商时间标签，当前目标行为\`09:26\` |
| \`collected_at\` / \`available_at\` | 运行时实际采集/可用的北京时间，不得伪造为09:25 |

这项选择表示使用AKShare的09:26行作为第一阶段数据基础；不声称它与Meoz的专用09:25最终撮合接口或Level-2完整虚拟撮合字段完全等价。

09:15–09:25其他分钟行可以继续作为原始审计数据保存，但不把它们解释成完整的拟撮合量、未匹配量或未匹配方向。

## 2. 数据采集层完整职责

竞价采集属于\`ashare/collectors/\`，与日线、行业/概念等采集模块同级。竞价采集模块自身负责完整闭环：

1. 获取前一交易日沪深主板收盘涨停股票池。
2. 调用AKShare获取当前日盘前数据。
3. 保留供应商原始字段和原始时间标签。
4. 标准化09:26竞价结果字段。
5. 校验关键字段、价格一致性和数据状态。
6. 保存原始快照、标准化结果、股票池和采集诊断报告。

数据分析层只读取已持久化的标准化数据，不直接调用AKShare。共享路径、存储、schema及诊断能力复用现有基础设施，不另建竞价专用存储系统。

## 3. 标准化结果文件

标准化文件：\`data_root()/auction_daily/YYYY-MM-DD_final.csv\`  
原始快照文件保持：\`data_root()/auction_daily/YYYY-MM-DD.csv\`  
股票池及采集报告继续保持原有命名。

每个股票池成员在标准化文件中保留一条记录，包括缺失、异常和未尝试状态，不能只输出成功股票。

| 字段 | 含义 |
|---|---|
| \`trade_date\`, \`signal_date\` | 竞价日、前一交易日 |
| \`board\`, \`code\`, \`name\` | 股票身份，代码为6位字符串 |
| \`source\` | 数据来源 |
| \`source_timestamp\` | 原始09:26时间标签，不改写 |
| \`business_signal_time\` | 09:25 |
| \`record_type\` | \`auction_final_result_source_0926\` |
| \`auction_price\` | 09:26行价格字段校验通过后采用的竞价价格 |
| \`auction_volume\`, \`auction_volume_unit\` | 09:26行成交量，单位手(lots) |
| \`auction_amount\`, \`auction_amount_unit\` | 09:26行成交额；单位暂标\`UNVERIFIED\` |
| \`previous_close\` | 前一交易日收盘价 |
| \`auction_change_pct\` | \`(auction_price / previous_close - 1) * 100\` |
| \`price_field_check\` | \`收盘\`与\`最新价\`字段一致性检查 |
| \`raw_fields_json\` | 09:26原始字段快照 |
| \`row_status\`, \`error\` | 数据质量状态及原因 |
| \`collected_at\`, \`available_at\` | 实际采集/可用时间 |

## 4. 校验规则和不支持字段

- 只选择原始时间为09:26的行生成标准化结果。
- 09:26行的\`收盘\`和\`最新价\`必须都存在、为正且差值不超过0.001；不一致时标记\`ANOMALOUS_PRICE_FIELD_CONFLICT\`，不静默挑选其中一个。
- 成交量和成交额必须存在且非负；前收盘价必须存在且为正。
- 竞价涨幅按前收盘价计算，保留原始字段及计算结果。
- 成交量单位按AKShare字段说明记录为手；成交额单位在本项目完成核验前保留原值并标记\`UNVERIFIED\`。
- 原始字段完整保留，标准化不得替代或覆盖原始快照。
- 同一股票同一交易日重试时，不允许缺失/异常新记录覆盖已保存的完整标准化记录。

当前数据源不支持或尚未证实的字段必须留空并显式登记：
- \`unmatched_volume\`
- \`unmatched_side\`
- \`virtual_match_price\`
- \`virtual_match_volume\`

严禁用成交量、成交额、价格变化或正负数推算上述字段。

## 5. 数据状态与策略状态分离

采集层状态包括：
- \`COMPLETE\`
- \`MISSING\`
- \`NOT_ATTEMPTED\`
- \`SOURCE_ERROR\`
- \`SOURCE_SCHEMA_ERROR\`
- \`ANOMALOUS_*\`

采集失败、缺失或异常均属于数据状态，不是策略FAIL。分析层对数据不完整的记录应标记\`NOT_EVALUATED\`。

用户已确认的策略入口约束：
- \`auction_change_pct > 3\`：硬门槛排除正文推荐。
- \`auction_change_pct <= 3\`：才进入后续买入条件判断，不代表自动通过。
- 3%是初始基准，后续需历史样本回测校准。
- 两种策略的完整买入/风控公式和独立评分权重仍须从可追溯历史实现或用户确认中恢复，不得自行编造。

## 6. 当前实现边界和验收状态

已在重构分支实现：
- 09:26标准化记录生成。
- 原始时间、业务时点分开保存。
- 价格字段一致性、成交量/金额、前收盘价校验。
- 每个股票池成员均生成标准化状态记录。
- 标准化文件按股票及交易日归档，并保护既有完整记录。
- 采集报告增加标准化覆盖率、缺失数和异常数。

仍待完成：
- 本次新增离线单元测试的CI执行。
- 多个交易日真实源数据的字段语义/成交额单位验证；不得为此擅自触发正式采集。
- 竞价分析、策略、评分、报告和task1编排属于后续模块，不属于本次采集层实现。

## 7. 安全边界

- task1继续保持暂停。
- 独立09:27辅助采集workflow已按用户决定从main删除；不得恢复或重新建立重复采集任务。09:26数据采集能力保留，由未来正式竞价业务链调用。
- 不创建/启用新的定时任务。
- 不调用付费Meoz API，不进行真实行情采集，不发送邮件，不写入data分支或云端正式数据。
- 正式竞价业务链必须在09:26最终数据可用后执行采集/标准化、分析和推送；09:25仅为业务信号时点，不是提前推荐的执行时刻。
- 本文件记录数据契约，不代表策略链或端到端任务已验收。

## 8. 主数据完整性门槛（补充）

- 采集任务的主数据完整性以09:26标准化结果文件为准：股票池每只股票都必须有\`COMPLETE\`记录，缺失、异常、源错误或未尝试均使最终结果采集状态为\`PARTIAL\`。
- 09:15—09:25分钟原始快照属于补充审计数据；即使这些分钟行不完整，只要09:26标准化结果覆盖完整，也不阻断主数据采集成功。
- 原始快照和标准化结果都不得因空响应而清空既有文件。已保存的完整标准化记录不得被缺失/异常重试结果降级覆盖。
- 报告同时输出\`final_result_status\`与\`raw_snapshot_status\`，避免把分钟快照完整性误认为竞价主数据完整性。


## 成交量单位统一补充（2026-12-05）

- AKShare `stock_zh_a_hist_pre_min_em` 的`成交量`单位为手；1手=100股。参考AKShare官方接口文档的盘前数据字段说明：<https://akshare-hh.readthedocs.io/en/latest/data/stock/stock.html>。
- 当前日线来自BaoStock `query_history_k_data_plus`，`volume`单位为股。参考BaoStock API字段说明：<https://github.com/kay-ou/SimTradeData/blob/main/docs/reference/baostock_api/BaoStock_API_Reference.md>。
- 因此竞价量与前一日成交量比较前，必须将AKShare竞价成交量（手）乘100换算为股，再除以BaoStock前一日成交量（股）。
- 标准化结果新增`previous_volume_shares`、`auction_volume_shares`、`auction_volume_to_prevday_pct`；原始`auction_volume`仍保留手数，不覆盖原始值。
- 前一日成交量缺失或非正时，该股标记`ANOMALOUS_PREVIOUS_VOLUME`，不输出伪造量比。
- 成交额单位仍保留`UNVERIFIED`，不凭成交量单位推断成交额单位。
