# 数据层入口与调用方审计

审计日期：2026-12-05  
审计分支：`refactor/quant-research-architecture`  
范围：重构分支根脚本、ashare模块及相关workflow调用关系。仅静态读取；没有触发任何workflow或数据任务。

## 1. 已成为兼容入口的脚本

| 根入口 | 当前实现 | 已知调用方 | 当前边界 |
|---|---|---|---|
| `fetch_board_history.py` | `ashare.collectors.daily` | `_cloud-runner-bootstrap.yml`；15:30四板块收盘workflow；半年板块回补workflow | 保留CLI；调用方仍需逐个核对checkout分支、数据路径、完整性门禁及写入目标 |
| `collect_daily_auction.py` | `ashare.collectors.auction` | `daily-main-board-auction.yml` | 当前日09:15–09:25快照采集，09:26后取数；仅采集和质量诊断，不包含task1策略/评分/报告 |
| `refresh_four_board_universe.py` | `ashare.universe.refresh` | `universe-refresh-daily.yml`、`universe-initialize-cloud.yml` | 股票池刷新；两workflow均调用兼容CLI |
| `fetch_intraday_snapshot.py` | `ashare.collectors.intraday_snapshot` | 本轮已审阅workflow中未找到直接调用 | 保留独立CLI；不擅自创建定时任务或接入task2 |

## 2. 新模块已建立但旧调用链尚未切换

| 新模块 | 旧入口/调用链 | 现状与下一步 |
|---|---|---|
| `ashare.collectors.market_context` | `collect_market_context_history.py`；`market-context-history-backfill.yml`；`hybrid-daily-v3-optimization.yml` | 新模块实现行业/概念、板块日线、vendor资金流、当前成分快照；旧根脚本仍是独立混合实现，工作流仍执行旧脚本。需先逐字段/路径/日期门禁对照，再设计替换，不可直接改成wrapper |
| `ashare.orchestration.historical_backfill` | 旧`collect_market_context_history.py`工作流 | 新编排按交易日历→个股日线回补→市场上下文采集；目前未接入workflow。需核对旧脚本是否还包含额外数据集、报告、异常/断点行为及写入路径 |
| `ashare.collectors.daily_backfill` | 旧混合历史回补流程 | 由新历史回补编排调用；未发现已接入生产workflow。只补缺失日期，不覆盖现有文件 |
| `ashare.providers.baostock` | 旧脚本内交易日历代码 | 已被新历史回补编排调用；仍需对照旧交易日历查询边界 |

## 3. 需要保留的旧入口/特殊资产

- `initialize_history.py`：一次性早期初始化程序，仍直接写旧`data/daily`目录；当前审阅的workflow中未发现直接调用。先作为历史工具保留，不与每日四板块采集混为一谈。
- `collect_market_context_history.py`：仍是workflow调用的旧混合实现；不是兼容wrapper，不能在未完成等价核对前删除或覆盖。
- `collect_historical_auction.py`：当前重构分支根目录不存在；旧v3 workflow在`test/star-60session-100pct` checkout中引用它。它是历史竞价回补脚本，不等于当前日竞价快照采集，也不等于09:25策略任务。
- `scan_four_boards_afternoon.py`：重构分支保留的旧14:45版本；14:40 workflow通过`_cloud-code-bootstrap.yml`指定`task/afternoon-1440-strategy`代码分支。新14:40扫描模块尚未接入正式workflow。
- `fetch_intraday_snapshot.py`：新模块入口存在，但当前已审阅workflow未发现调用；不能推断其属于task2目标bar采集。

## 4. 关键workflow调用链观察

- 四个单板块日更workflow通过`_cloud-runner-bootstrap.yml`复用同一个云端更新job，传入board配置，最终执行`fetch_board_history.py`兼容入口。
- 15:30收盘workflow先做四板块日线采集，再调用`scan_four_boards_daily_close.py`；日线采集与分析调用关系尚未改为新编排模块。
- 14:40 workflow通过独立bootstrap指定权威分支`task/afternoon-1440-strategy`，执行该分支旧扫描入口；不能因重构分支新模块已通过测试就认定生产已切换。
- 股票池日更/初始化workflow调用`refresh_four_board_universe.py`兼容入口。
- 当前日竞价数据workflow调用`collect_daily_auction.py`兼容入口，保存到data分支；这只是快照采集，不生成推荐邮件。
- 市场上下文回补workflow仍调用旧`collect_market_context_history.py`，checkout目标为`test/star-60session-100pct`；新模块尚未成为该workflow的实际执行路径。
- 历史回补新编排目前没有正式workflow调用。
- v3旧优化workflow还会串联历史回放、旧历史竞价回补和优化程序；其研究结果/竞价数据写入目标需单独治理，不能视为新架构正式编排。

## 5. 迁移次序与安全门禁

1. 先比较旧`collect_market_context_history.py`与新market-context collector/历史编排：数据集、字段、来源、日期范围、缺失处理、完整性门禁、报告、断点、目录和持久化逐项核对。
2. 明确旧脚本独有功能后，决定迁入新模块或保留旧工具；不得为追求wrapper形式而丢失功能。
3. 核对每个workflow checkout的代码分支、云端code SHA、data root、results root、写入分支和触发器状态。
4. 只有调用方迁移和离线/固定样本验证通过后，才考虑替换workflow调用。
5. 旧脚本先保留；legacy独立仓库复制和验证完成后，才进入退役审查。

## 6. 安全声明

本审计未修改任何workflow、任务时间/状态、main、data分支、历史CSV、云端数据、Runner或SMTP配置；未触发采集、回补、扫描、邮件或研究任务。PR #16保持Draft。
