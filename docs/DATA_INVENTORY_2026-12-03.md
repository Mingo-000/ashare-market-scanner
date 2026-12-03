# 数据仓库现状盘点

盘点日期：2026-12-03（北京时间）  
仓库：Mingo-000/ashare-market-scanner  
盘点方式：GitHub各分支递归文件树、数据报告JSON、工作流YAML及Actions运行记录交叉核对。  
重要边界：本次只读盘点；未移动、删除、覆盖或重新采集任何数据。

## 1. 结论摘要

1. 四板块半年个股日线已经完整存在于 `test/star-60session-100pct` 和 `test/ths-source-failover` 两个分支，日期为2026-06-01至2026-12-02，共126个交易日。
2. `test/ths-source-failover` 还保存了465个同花顺行业/概念板块的半年日线行情：90个行业、375个概念，报告记录58,590/58,590条，覆盖率100%。
3. 板块成分关系数据并未全部完成：当前仅发现216份成分关系JSON（90个行业、126个概念），占465个板块的46.45%；这些文件带有成分生效/退出日期字段，但不能据此宣称已经获得465个板块逐日完整成分快照。
4. 板块资金流数据未采集完成；AKShare验收报告明确标记为NOT_COLLECTED。
5. 当前`main`没有半年原始数据CSV；四板块日更工作流仍checkout并push到`main`。因此历史基线与日更写入目标目前分离，尚未形成统一权威数据分支。
6. 当前不存在名为`data`的分支。本次没有擅自创建或迁移分支，避免在未确认数据写入和回滚方案前改变现有工作流。

## 2. 分支文件盘点

下表为各分支Git树快照统计。文件数仅统计该分支当前树，不代表Git历史对象总大小。

| 分支 | data文件 | 每日CSV | 四板块日线分布（沪主/深主/创业/科创） | data目录文件字节数 | 说明 |
|---|---:|---:|---|---:|---|
| `main` | 8 | 0 | 0/0/0/0 | 0 | 只有目录占位文件，无原始日线CSV |
| `test/star-60session-100pct` | 516 | 504 | 126/126/126/126 | 57,523,669 | 四板块半年个股日线完整，无市场上下文数据 |
| `test/ths-source-failover` | 1,197 | 969 | 126/126/126/126 | 83,062,433 | 四板块半年个股日线 + 465份板块日线 + 216份成分关系JSON |
| `run/2026-12-02-four-board-1445` | 245 | 240 | 60/60/60/60 | 30,486,301 | 约60日快照，不作为半年基线 |
| `fix/chinext-collect-first-audit-last` | 195 | 190 | 60/60/10/60 | 24,286,787 | 不完整历史分支 |
| `fix/daily-coverage-99pct-and-chinext-backfill` | 195 | 190 | 60/60/10/60 | 24,286,787 | 不完整历史分支 |
| `fix/no-audit-immediate-persist` | 196 | 191 | 60/60/11/60 | 24,410,856 | 不完整历史分支 |

推荐作为数据迁移源的候选分支是`test/ths-source-failover`，因为它同时含有完整四板块半年个股日线和已验收的THS板块日线。迁移前仍须执行文件hash/行数/日期范围复核。

盘点时关键分支提交：
- `main`: `056455110bf4f449d81c88cfcef3c9764e4e2cda`
- `test/star-60session-100pct`: `2691173911a9c76ab7739f00ad7d15a06aee6d79`
- `test/ths-source-failover`: `50d8b5ca3d77de4767194f6feb822f7af152ef82`

## 3. 四板块半年个股日线验收

区间：2026-06-01至2026-12-02。  
交易日：126。  
股票池：2026-12-02基准股票池，排除ST及退市标记股票。上市日前使用-1占位；上市日及之后要求真实行情。

| 板块 | 股票数 | 应有股票-交易日记录 | 真实行情记录 | 上市前-1占位 | 覆盖率 | 缺失/无效/API错误/重复 | 验收 |
|---|---:|---:|---:|---:|---:|---:|---|
| 科创板 | 608 | 76,608 | 75,914 | 694 | 100% | 0/0/0/0 | PASS |
| 沪市主板 | 1,634 | 205,884 | 205,626 | 258 | 100% | 0/0/0/0 | PASS |
| 深市主板 | 1,420 | 178,920 | 178,646 | 274 | 100% | 0/0/0/0 | PASS |
| 创业板 | 1,370 | 172,620 | 171,675 | 945 | 100% | 0/0/0/0 | PASS |
| **合计** | **5,032** | **634,032** | **631,861** | **2,171** | **100%** | **全部为0** | **PASS** |

四份验收报告均位于`test/ths-source-failover`的`output/*_baostock_report.json`，报告verdict均为`PASS_100_PERCENT_COVERAGE`，并且报告记录了126个交易日、无缺失、无重复、无无效行、无API/处理错误。

对应Actions运行：
- 科创板：Run [46993241754](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/46993241754)，success。
- 沪市主板：Run [46995210416](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/46995210416)，success。
- 深市主板：Run [47006629129](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47006629129)，success。
- 创业板：Run [47015745035](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47015745035)，success。

## 4. 行业/概念板块半年日线验收

数据位置：`test/ths-source-failover/data/market_context/ths_source_failover/akshare_ths/daily/`

- 板块总数：465。
- 行业：90。
- 概念：375。
- 区间：2026-06-01至2026-12-02。
- 交易日：126。
- 应有记录：465 × 126 = 58,590。
- 报告接收记录：58,590。
- 报告覆盖率：100%。
- 成功板块：465；失败板块：0；未处理板块：0。
- AKShare-only最终报告时间：2026-12-03 13:47（北京时间）。
- 对应Actions：[Run 47045074494](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47045074494)，success。

注意：这批是同花顺行业/概念板块日线行情，通过AKShare THS接口采集；不是东方财富板块历史行情。AKShare报告中461个板块为恢复已有完整文件、4个为本次补齐，最终465个全部完整。

## 5. 成分、资金流和数据源限制

### 成分关系
`zzshare/membership/`当前可见216份JSON：
- 行业成分关系：90份。
- 概念成分关系：126份。
- 总板块数：465。
- 当前文件数占比：46.45%。

这些JSON的查询日期为2026-12-02，部分字段含`time_in`和`time_out`。它们不是126个交易日逐日保存的成分快照。剩余249个概念板块尚无对应成分JSON；该批数据也没有完整、独立的最终验收报告。此前Source Failover工作流Run 47038120660和47038076612均被取消，虽然保存步骤成功，但不能把取消的工作流视为完整验收。

### 资金流
AKShare-only最终报告的`capital_flow_status`为`NOT_COLLECTED`。不能将成交额或成交量当作主力资金净流入替代。

### 东方财富数据
当前分支树中未发现已验收的`data/market_context/eastmoney_sectors`半年数据。main上的`Incremental Stock and Eastmoney Sector History Backfill`相关Run 47027201577、47027862430均为cancelled。故当前已验收的465板块行情应标注为THS来源，不应误称东方财富数据。

## 6. 每日更新工作流现状

main中的四板块日更工作流：
- `.github/workflows/main_sh-daily-update.yml`
- `.github/workflows/main_sz-daily-update.yml`
- `.github/workflows/chinext-daily-update.yml`
- `.github/workflows/star-daily-update.yml`

这些工作流目前均checkout `main`，并将`data/boards/${BOARD}/`提交回`main`。例如沪市主板工作流使用北京时间15:30对应的cron（UTC 07:30），更新后写入main。

但盘点时main分支`data/boards/*/daily/`均没有交易日CSV，只有.gitkeep占位文件。因此当前日更配置没有写入包含半年基线的测试分支，也没有独立data分支作为统一权威目标。

THS板块日线目前只有历史回补结果；尚未确认有与其匹配、持续追加到权威数据仓库的正式日更工作流。

## 7. 建议的迁移方案（本次未执行）

1. 新建`data`分支，以`test/ths-source-failover`为数据源，保留四板块半年日线、四份验收报告、465份THS板块日线、216份成分关系JSON及其数据说明。
2. 数据分支只保留权威数据、manifest和审计报告；不把策略实验输出、临时图表和无关代码作为数据资产。
3. 在新分支建立后先做只读核验：逐文件路径、大小、SHA、CSV行数、日期范围、JSON数量；核验通过再将其标记为权威数据基线。
4. 修改日更工作流前，先设计“main提供采集代码、data提供历史基线、日更只向data追加”的读写机制。避免checkout main后在空目录直接运行造成数据断层。
5. 对四板块日更、THS行业/概念日更分别做单日测试，确认数据追加到data分支且不改动历史日期；验证回滚后再切换正式调度。
6. `test/star-60session-100pct`、`test/ths-source-failover`等历史分支先保留，不删除。待data分支通过验收并稳定运行后，再讨论是否冻结或清理旧分支。

本次盘点没有创建data分支、没有迁移文件、没有修改日更工作流，也没有重新采集半年数据。
