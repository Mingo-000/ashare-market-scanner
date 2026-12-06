# 市场板块与概念数据字典

## 数据边界

市场数据采集分为两个独立任务：

1. **板块/概念及成分股基准**：新浪财经分类树和成分股分页接口。首次建立完整基准；当前公开接口未配置经验证的原生成员变更流，因此周度自动增量刷新暂时阻断，不执行全量重扫冒充增量。
2. **板块行情快照**：新浪行业/概念聚合行情接口。只读取最近一份完整成分股基准中的 `index_available=true` 板块，不采集成分股。

不采集板块资金流，不使用THS或东方财富作为当前市场环境采集源。历史目录和Git历史不在本次代码清理范围内，不删除、不迁移、不覆盖。

## 1. 板块行情快照

数据目录：`market_context/sina_sectors/daily/`

文件：
- `YYYY-MM-DD_0926.csv`
- `YYYY-MM-DD_1440.csv`
- `YYYY-MM-DD_1530.csv`

三个版本独立保存，互不覆盖。09:26、14:40由市场指数工作流分别触发；15:30由四板块收盘工作流中的独立市场上下文任务触发。

| 字段 | 含义 |
|---|---|
| trade_date | 行情所属交易日 |
| source | 固定为 `sina` |
| sector_type | `industry` 或 `concept` |
| sector_code / sector_name | 新浪板块代码与名称 |
| index_source | 提供该板块聚合行情的新浪端点 |
| company_count | 板块公司家数 |
| average_price | 板块平均价格 |
| change_amount / change_pct | 涨跌额、涨跌幅 |
| volume / amount | 成交量、成交额 |
| top_stock_* | 领涨股代码、名称、涨幅、价格及涨跌额 |
| turnover_rate | 新浪当前端点未提供，保持空值 |
| open / close / high / low | 当前聚合端点未提供标准OHLC，保持空值 |
| source_timestamp | 当前端点未提供，保持空值 |
| collected_at | 系统采集时间 |
| snapshot_version | `0926`、`1440`或`1530` |

只有预期板块全部返回、关键字段完整、无缺失和重复时才写入快照。否则只保存诊断报告，不发布部分CSV。非交易日不生成行情文件。

## 2. 成分股基准

数据目录：`market_context/sina_sectors/members/snapshots/YYYY-MM-DD_baseline/`

文件：
- `sector_master.csv`
- `members.csv`
- `members_delta.csv`
- `sector_delta.csv`
- `manifest.json`

主表以 `(sector_type, sector_code)` 为键，保留完整分类树及板块是否有新浪聚合行情的标记。成员关系以 `(sector_type, sector_code, stock_code)` 为键。成分股计数必须与新浪独立count接口一致；空板块只有count接口明确返回0才可接受。重复成员去重后若与源端计数不符，基准不发布。

基准采用不可覆盖的目录发布。任何板块失败、成员计数不一致、HTTP熔断或覆盖不足，均不生成新快照，旧完整基准保留。

## 3. 周度更新限制

当前新浪公开分页接口提供的是当前成员列表，不是已验证的变更日志/增量事件流。代码因此将周度任务标记为 `BLOCKED_SOURCE_INCREMENTAL_UNAVAILABLE`，不会重新扫描全部板块，也不会把本地快照diff称为原生增量。

只有找到可验证的新浪原生变更接口，或用户明确调整为允许周度全量快照，才可恢复周度刷新。未经确认不得改变这一门槛。

## 4. 诊断与数据保护

- HTTP 401/403/429立即熔断；其他请求最多重试3次，连续失败达到3次后熔断。
- 记录请求URL、HTTP状态、尝试次数、耗时、错误和状态码汇总；不记录Cookie或认证令牌。
- 只有100%板块及成员计数完整才发布基准/行情快照。
- 数据写入云端data根目录；诊断写入云端diagnostics根目录。
- 本次代码清理不删除旧THS/东方财富历史文件、历史报告或Git提交。
