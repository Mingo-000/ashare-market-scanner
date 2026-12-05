# Python脚本资产清单（第一轮）

盘点日期：2026-12-03（北京时间）
分支：`main`，以当前main树中32个Python文件为范围。
状态：按文件名、README、工作流引用和项目文档做的第一轮功能分类；尚未完成逐行调用关系、重复代码和实际运行入口审查。不得仅凭本表删除脚本。

## 1. 数据采集与存储

| 脚本 | 初步职责 | 处理建议 |
|---|---|---|
| `fetch_board_history.py` | 四板块日线采集、校验和保存；被多个日更/历史回补workflow复用 | 核心保留，后续拆成provider、collector、validator、storage |
| `fetch_intraday_snapshot.py` | 盘中快照采集 | 保留为盘中采集模块来源，核对与14:40原生5分钟采集是否重复 |
| `collect_market_context_history.py` | 个股/行业/概念等市场上下文历史采集 | 保留，拆分个股与板块provider，明确实际采集字段 |
| `initialize_history.py` | 历史初始化入口 | 与fetch_board_history.py比对，确认是否仍被使用；若重复则合并入口 |
| `repair_chinext_history_gaps.py` | 创业板历史日线缺口修复 | 保留为运维工具，改成显式日期参数和只追加/差异修复模式 |
| `diagnose_star_5min_and_collect_baostock.py` | 科创板5分钟数据源对比和归档 | 保留历史验证证据；拆出通用5分钟provider，避免成为正式扫描唯一入口 |

## 2. 策略扫描与报告

| 脚本 | 初步职责 | 处理建议 |
|---|---|---|
| `scan_four_boards_afternoon.py` | 四板块14:40尾盘A/B扫描 | 核心保留；与五阶段调度模块统一后成为唯一尾盘入口 |
| `scan_four_boards_daily_close.py` | 15:30日线收盘筛选、A/B与收盘涨停交集 | 核心保留；拆分策略逻辑和报告逻辑 |
| `scan_star_afternoon.py` | 科创板旧版尾盘扫描 | 对比四板块版，确认历史版本后归档，不直接删除 |
| `scanner.py` | 通用/早期扫描入口 | 逐行检查调用关系；如被其他脚本依赖则迁移后再归档 |

## 3. 回测与策略优化

| 脚本 | 初步职责 | 处理建议 |
|---|---|---|
| `replay_daily_v2.py` | 日线混合策略回放 | 作为旧基线候选，需核对成交假设、数据版本和未来函数 |
| `replay_four_boards_historical.py` | 四板块历史回放 | 与v2/v3比较输出和规则，确认是否合并 |
| `replay_hybrid_55day.py` | 55日混合回测历史版本 | 标记历史实验/已弃用，不作为生产模型 |
| `replay_star_historical.py` | 科创板历史回测 | 作为单板块历史对照，确认是否已被四板块回测替代 |
| `optimize_daily_v3.py` | 动态模型/参数优化 | 保留实验用途；必须固定data commit、配置版本和样本区间 |

## 4. 数据源探测、诊断和验证

以下脚本初步归类为一次性或只读验证工具；应移至`scripts/diagnostics/`或`tests/integration/`，不能在日常生产工作流里重复运行。

- `audit_market_context_sources.py` — 市场上下文数据源可行性审计
- `benchmark_baostock_batch.py` — BaoStock批量性能基准
- `compare_eastmoney_star_endpoints.py` — 东方财富科创板接口对比
- `investigate_blank_volume.py` — 成交量空值调查
- `probe_alternative_sources.py` — 替代数据源探测
- `probe_baostock_1100_1105.py` — BaoStock特定时段探测
- `probe_baostock_5min.py` — BaoStock 5分钟数据探测
- `probe_eastmoney_5min.py` — 东方财富5分钟接口探测
- `probe_eastmoney_star_all_5min.py` — 东方财富科创板全量5分钟探测
- `probe_historical_5m_providers.py` — 历史5分钟数据源对比
- `probe_mairui_5min.py` — 麦蕊5分钟数据源探测
- `probe_mootdx_star_5min.py` — mootdx科创板数据源探测
- `probe_pytdx_star_5min.py` — pytdx科创板数据源探测
- `probe_star_5min_providers.py` — 科创板5分钟数据源综合探测
- `probe_today_quotes.py` — 当日行情接口探测
- `validate_alternative_sources.py` — 替代数据源结果校验
- `validate_daily_chart.py` — 日线图表合成样本验证

## 5. 当前可见的工作流调用关系

以main在项目级暂停前的工作流快照为依据：

- 四个板块日更工作流（沪主、深主、创业、科创）重复调用`fetch_board_history.py`，分别checkout main代码和data数据分支。后续可收敛为一个四板块日更编排器，统一采集、统一验收、单次写入data。
- 四板块15:30工作流同时承担测试、四板块采集、收盘策略、邮件和data持久化，职责偏重；应拆成内部明确阶段，但对外只保留一个生产入口。
- 四个半年回补工作流通过`workflow_run`串行接力，重复调用同一采集脚本；建议改为一个手动历史回补编排器，显式传入板块顺序和日期范围。
- 14:40主工作流checkout的是`test/star-60session-100pct`，并不checkout`dev/phase-gated-afternoon-1440`。因此五阶段改造分支目前不是生产工作流实际使用版本，禁止误认为已经切换。
- `hybrid-daily-v3-optimization.yml`依赖市场上下文历史回补workflow完成，并组合调用v2回放、历史竞价采集和v3优化；应将研究回测改为显式固定数据版本的手动任务，不与日常采集自动串接。
- THS AKShare-only与Source Failover属于数据源研究/历史采集任务，应该归入手动数据源验证，不应成为日常生产链。

## 6. 下一轮必须完成的源代码审查

1. 读取每个脚本的imports、函数入口、配置读取和文件读写路径。
2. 建立模块调用图，确认`scanner.py`、`scan_star_afternoon.py`、`scan_four_boards_afternoon.py`是否有重复或依赖。
3. 比对所有回测版本的A/B规则、买入/卖出假设、成本、T+1、样本区间和结果字段。
4. 核对所有脚本写入的data/output路径，确保生产数据只写data分支，实验输出不污染数据仓库。
5. 逐个workflow列出触发、checkout ref、数据输入ref、写入ref、脚本、依赖、SMTP和产物。
6. 每个迁移项先补回归测试，再改入口；保留旧脚本和旧报告直到新旧结果完成对照。

**本清单不授权删除、重命名或移动任何脚本，也不代表脚本已被实际执行或通过测试。**


## 7. 已完成的关键脚本静态抽查

已读取以下核心脚本的imports、函数定义、入口和路径引用（没有执行）：

- `fetch_board_history.py`（328行）：BaoStock日线采集、报告和main入口；目前多个workflow重复调用。
- `initialize_history.py`（136行）：另一套requests数据源/初始化流程，与BaoStock采集脚本并存；需比较字段、股票池和历史数据格式，确认是否是独立遗留路径。
- `scan_four_boards_afternoon.py`（363行）：单文件内同时负责股票池/日线读取、5分钟请求、A/B evaluate、候选图、CSV、邮件和报告，职责过于集中。
- `scan_star_afternoon.py`（455行）：科创板独立尾盘实现，包含另一套目标bar选择、策略、图表和邮件逻辑；应与四板块版逐项比对后统一provider和策略接口。
- `scan_four_boards_daily_close.py`（192行）：同时负责日线读取、策略判断、图表、CSV和邮件，报告层与策略层耦合。
- `scanner.py`（172行）：早期独立扫描实现；需要核对是否仍被任何正式workflow或其他脚本调用。
- `replay_daily_v2.py`（334行）与`optimize_daily_v3.py`（398行）：都实现涨停判定/收益处理等逻辑；应抽取共享的市场规则和成交模型，但先做结果等价回归。
- 14:40五阶段重构分支新增`pipeline_stages.py`，但main的14:40 workflow在暂停前实际checkout `test/star-60session-100pct`；五阶段模块目前没有进入正式工作流调用链。

### 初步重构优先级

1. **先抽共享基础设施**：数据源provider、字段schema、股票池、交易日历、时间戳解析、成交量单位转换、覆盖率与异常校验。
2. **再拆尾盘扫描**：统一四板块/科创板重复的5分钟采集和A/B策略实现；策略判断不直接发送邮件。
3. **再拆收盘扫描**：将A/B与收盘涨停交集作为纯策略函数；报告、CSV和邮件独立。
4. **再统一回测规则**：共享涨跌停幅度、交易费用、滑点、T+1和可成交性模型；旧v2/v3输出做逐样本对照。
5. **最后清理旧入口**：`scanner.py`、`initialize_history.py`、`scan_star_afternoon.py`等只有在调用关系和结果对照完成后，才能迁移或归档。

以上是静态代码结构发现，不代表已经确认所有脚本的真实依赖关系或运行正确性。


## 8. 第二轮源代码与工作流依赖审计（静态，不执行）

### 8.1 主要调用关系

- `fetch_board_history.py`：四个单板块日更workflow、四个半年回补workflow、15:30四板块workflow都调用；一个入口承担BaoStock采集、行级数据校验、CSV写入和报告生成。
- `scan_four_boards_afternoon.py`：14:40 workflow直接调用；`replay_four_boards_historical.py`、`replay_hybrid_55day.py`和开发分支`pipeline_stages.py`依赖它；`probe_historical_5m_providers.py`也导入它。它同时包含Tencent 5m请求、日线读取、A/B判断、评分、图表、CSV和SMTP。
- `scan_star_afternoon.py`：`replay_star_historical.py`和`validate_daily_chart.py`依赖它；自身也包含Tencent 5m请求、策略、图表、CSV和邮件。
- `scan_four_boards_daily_close.py`：15:30 workflow调用；脚本内同时读取数据、执行收盘策略、生成图表/CSV并发邮件。
- `replay_star_historical.py`：导入`scan_star_afternoon.py`及`fetch_board_history.fetch_stock_rows`；回测脚本仍含SMTP邮件能力，研究运行不应默认发邮件。
- `replay_daily_v2.py`与`optimize_daily_v3.py`：独立实现历史筛选/收益/涨跌停规则；存在规则重复，必须抽取共享交易规则并做逐样本回归，不能直接合并后宣称等价。
- `pipeline_stages.py`：仅在`dev/phase-gated-afternoon-1440`；实现五阶段编排，但仍依赖包含采集和邮件能力的`scan_four_boards_afternoon.py`，且未被main生产workflow调用。
- `validate_daily_chart.py`：通过import scan_star复用图表逻辑；说明图表组件应先从策略扫描器抽离，才能独立测试。
- `collect_market_context_history.py`：一个脚本内同时引入BaoStock、requests、行业/概念/股票相关采集路径；应拆成不同dataset collector，共享provider和storage接口。
- `diagnose_star_5min_and_collect_baostock.py`：采集科创板5分钟数据并比较来源/生成诊断产物；当前workflow还在脚本外发送邮件和写main，不符合单一职责。
- `fetch_intraday_snapshot.py`：Eastmoney全市场时点快照，不是原生5分钟K线；目前没有main workflow直接调用。
- `repair_chinext_history_gaps.py`：有独立历史修复workflow，属于运维修复工具，应保留，但目标应改为隔离修复结果并申请写入data。
- `collect_historical_auction.py`：只在dev/test分支存在，v3研究workflow调用；不是main已发布模块。

### 8.2 按后续处置分类

**核心功能保留并迁移到模块：**
- 日线采集：`fetch_board_history.py`（拆出纯collector与独立validator）；`repair_chinext_history_gaps.py`（保留为运维修复入口）。
- 5分钟采集：从`scan_four_boards_afternoon.py`抽取Tencent provider/collector；`diagnose_star_5min_and_collect_baostock.py`保留为来源审计证据，待新collector替代后退役。
- 市场上下文：`collect_market_context_history.py`拆分成行业、概念、成分、资金流等独立dataset collector；未验证的dataset不进入生产。
- 策略：将四板块和科创板策略规则抽成纯函数；收盘交集逻辑独立；不在策略模块里请求网络或发邮件。
- 回测/优化：保留`replay_daily_v2.py`与`optimize_daily_v3.py`作为对照基准，完成共享成交模型和参数候选验证后再替换；三套历史replay入口先归入研究工具，后续统一。
- 竞价：保留dev/test分支的`collect_historical_auction.py`作为Meoz数据格式参考；需独立采集/校验模块后才能发布。

**高优先级退役/归档候选（main没有workflow直接调用，静态扫描也未发现其他Python模块导入）：**
- `scanner.py`：早期独立扫描器；当前无workflow直接调用、无已检查Python模块import它，优先级最高的退役候选。
- 供应商探测脚本：`probe_alternative_sources.py`、`probe_baostock_1100_1105.py`、`probe_baostock_5min.py`、`probe_eastmoney_5min.py`、`probe_eastmoney_star_all_5min.py`、`probe_mairui_5min.py`、`probe_mootdx_star_5min.py`、`probe_pytdx_star_5min.py`、`probe_star_5min_providers.py`、`probe_today_quotes.py`。
- 一次性研究/验证：`benchmark_baostock_batch.py`、`compare_eastmoney_star_endpoints.py`、`investigate_blank_volume.py`、`validate_alternative_sources.py`。
- `probe_historical_5m_providers.py`虽然没有workflow直接调用，但import了scan_four_boards_afternoon；迁移provider接口后与其他探测脚本一起归档。
- 这些脚本的结果/报告若有长期参考价值，应保留报告或将结论写入数据源登记表；不应继续作为日常项目根目录入口。

**必须先迁移依赖再退役：**
- `scan_star_afternoon.py`：被历史回放和图表验证导入。
- `scan_four_boards_afternoon.py`：被14:40、历史回放、五阶段编排和provider探测导入。
- `scan_four_boards_daily_close.py`：15:30 workflow直接调用。
- `initialize_history.py`：没有main workflow直接调用，但可能是历史初始化/不同数据源唯一路径；先比较字段和历史数据来源。
- `replay_four_boards_historical.py`、`replay_hybrid_55day.py`、`replay_star_historical.py`：保留历史实验结果，待新backtest统一后再退役。
- `validate_daily_chart.py`和`audit_market_context_sources.py`：当前分别被chart-validation和source-audit workflow调用；可迁移到tests/tools后再移除旧根目录入口。

### 8.3 代码质量/安全边界发现

1. 采集脚本`fetch_board_history.py`目前同时完成请求、校验、持久化、报告；建议拆成`BaoStockDailyProvider`、`DailyCollector`、`DailyValidator`、`DataWriter`。
2. 当前扫描脚本的SMTP函数和策略/数据获取在同一模块，测试调用错误入口就可能触发正式邮件。新架构应让report生成与email发送成为两个明确入口；测试依赖中不得注入SMTP secrets。
3. `replay_star_historical.py`、`replay_four_boards_historical.py`具有发邮件路径；所有backtest默认必须无网络、无SMTP。
4. main分支当前没有`tests/`目录；单测存在于dev/test分支，正式发布不能仅凭workflow在其他branch运行过测试就放行。
5. `config/market_context_schema.json`是设计中的Eastmoney schema，与data分支现有THS七列CSV不匹配；必须分开命名/版本。
6. main当前32个Python文件并非都属于生产功能；根目录应只保留少量命令入口，诊断/实验应移至tools或归档后删除。

### 8.4 删除前置检查

上述“退役/归档候选”不是已删除清单。正式删除前还要检查文档命令、跨分支workflow、GitHub Actions旧版本依赖和输出证据，并先将可复用结论归档。当前没有删除任何脚本。


## 9. 最新生产范围与分析职责修订（2026-12-05）

本节覆盖前文中把科创板全日5分钟采集列为生产迁移目标的旧建议；此前内容保留作历史审计记录，不再表示该功能仍属正式范围。

- 科创板全日5分钟采集及Tencent时间戳对照已弃用，仅作为历史测试代码保留待归档；不扩展、不接入日常任务、不纳入生产验收。此规则不影响定时任务2正式使用的14:35—14:40目标bar。
- 四板块历史日线回补是用户主动触发的维护任务；定时任务3统一负责四板块日常日线采集。
- 当前重构分支已迁移部分采集模块，但尚无 ashare/features/ 与 ashare/strategies/。旧扫描/回测/优化程序中存在指标公式、策略硬条件、评分、图表、CSV和SMTP混合实现。
- 具体映射与分析边界以 docs/ANALYSIS_MODULE_AUDIT.md 为准。该文件是静态审计，不是代码迁移授权或策略验收。
- 旧脚本继续保留；未经全仓调用审计和用户授权，不删除、不重命名、不切换生产入口。
