# 数据层入口与调用方审计

审计日期：2026-12-05  
审计分支：`refactor/quant-research-architecture`  
范围：重构分支根脚本、ashare模块及相关workflow调用关系。仅静态读取；没有触发任何workflow或数据任务。

> **当前执行状态覆盖（2026-12-07）：** 本文是历史入口审计，所列旧分支checkout和脚本调用关系不代表当前正式运行方式。正式业务代码和工作流唯一来源为main；所有旧分支均不得作为主要业务代码来源。当前workflow实际调用以main/.github/workflows中的文件及主台账最新记录为准。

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

## 7. 旧市场上下文脚本与新模块的初步等价审查

### 已确认保持一致的核心业务规则
- 交易日历由BaoStock提供；旧脚本在main中查询，新编排由`ashare.providers.baostock.get_trade_dates`提供给调用方。
- 四板块股票代码映射、历史股票池按交易日查询、只取正常交易股票、排除ST/退市名称，逻辑一致。
- 个股日线历史请求字段、日频/前复权参数、按股票批量请求、最多3次重试、价格/成交量/交易状态校验、只写完整日期且不覆盖已有日期，迁移到`daily_backfill.py`。
- Eastmoney行业/概念列表、板块日线、vendor资金流和当前成分快照的URL参数、字段顺序、日期过滤和分页逻辑基本保持；新模块将解析步骤显式拆为normalize函数。
- 板块日线、资金流、当前成分仍按日期分文件；已存在文件跳过，不覆盖；当前成分仍明确标记非历史membership。
- PASS判定仍要求个股日线无缺失/错误、板块日线PASS、资金流PASS；不把当前成分快照误当作历史成分。

### 已确认的调用契约差异（阻止直接替换旧入口）
1. **数据根目录**：旧脚本固定写`ROOT/data`与`ROOT/output`；新模块通过`data_root()`、`diagnostics_root()`读取运行环境，支持cloud-first。这是目标架构所需差异，但旧workflow必须先明确`ASHARE_RUNTIME_MODE`和`ASHARE_DATA_ROOT`，否则数据写入位置可能与原workflow的git add路径不同。
2. **报告目录/结构**：旧脚本写一个`output/market_context_history/{date}.json`综合报告；新collector写`diagnostics/market-context-history/{date}.json`，新orchestration另写`diagnostics/historical-backfill/{date}.json`。旧workflow当前只stage旧output目录，直接换入口会漏掉新诊断报告。
3. **报告字段路径**：新编排报告把collector的`report_path`另存为`market_context_report_path`，并额外写自己的`report_path`；需核对下游脚本是否依赖旧报告的精确路径或字段。
4. **执行身份/环境**：旧market-context workflow checkout测试分支并使用GitHub-hosted Runner；新目标是云端运行和云端数据根目录。不能只改Python入口而不处理Runner/环境/持久化边界。
5. **日期默认值**：旧脚本默认END_DATE为2026-12-01；新编排默认同值，但workflow显式传入2026-12-02。正式替换必须保留调用方显式日期优先级，不以模块默认值覆盖workflow输入。

### 尚需补充的验证
- 当前`test_daily_backfill.py`只覆盖板块映射，尚缺完整日期才落盘/已有日期绝不覆盖的针对性固定样本测试。
- 当前`test_market_context.py`覆盖URL、字段标准化、当前成分语义和依赖注入，但未覆盖完整collector的日期文件持久化与已有文件跳过。
- 在补齐必要离线契约测试前，不切换旧入口；不需要为了形式而重测整个历史数据集。

## 8. 历史日线回补关键持久化测试结果
- 新增`tests/unit/test_daily_backfill_persistence.py`，模拟BaoStock返回四板块样本，验证完整日期才写入、缺失板块不写入、已有文件不覆盖。
- PR Run 47495685698通过，132项离线单测全部通过。该测试不触发真实BaoStock或写入真实数据。

## 9. 阶段结论与迁移门禁
- 入口盘点和市场上下文旧新核心逻辑对照已完成；历史日线回补持久化关键边界测试Run 47495685698通过（132项离线单测）。
- 旧市场上下文workflow的Runner、数据根目录、报告目录、持久化路径尚未适配新cloud-first架构，caller暂不切换。
- 当前重构分支中的旧workflow定义含push触发路径；更改root脚本前必须核对main真实workflow触发状态，避免合并后触发旧回补任务。
- 不改旧脚本、不改workflow、不触发真实数据任务，直至上述门禁逐项确认。


## 8. 市场上下文持久化边界离线验证（2026-12-05）
- 新增`tests/unit/test_market_context_persistence.py`，使用模拟Eastmoney响应和临时目录，不访问网络、不读取或写入真实data。
- 覆盖行业/概念master快照、按交易日分文件的板块日线与资金流、当前成分快照、collector报告持久化；并验证已存在master/daily/flow/member文件不会被覆盖。
- 首轮失败来自测试fixture未正确匹配`/fflow/daykline/get`路径；仅修复测试fixture，未改生产采集逻辑。
- 最终PR Run [47495936685](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47495936685)通过：CPython 3.11.18、compileall通过、134项离线单测全部通过。
- 这只验证collector文件持久化契约，不代表旧市场上下文workflow已切换；cloud Runner、data root、diagnostics报告目录及云端写入适配仍未实施。
