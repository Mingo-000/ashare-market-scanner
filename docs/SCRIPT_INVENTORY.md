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
