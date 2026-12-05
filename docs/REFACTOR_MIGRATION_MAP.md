# 项目重构迁移地图（审计后版本）

更新时间：2026-12-03（北京时间）
状态：迁移设计已形成；当前只读审计和文档阶段。所有工作流继续暂停。本文件不代表代码/工作流已迁移，也不授权恢复生产。

## 1. 目标结构：按职责拆分

建议最终结构：

```text
src/ashare/
  providers/
    baostock.py
    tencent_m5.py
    eastmoney_snapshot.py
    akshare_ths.py
    meoz_auction.py
  collectors/
    daily.py
    intraday_5m.py
    auction.py
    ths_sector_daily.py
    sector_membership.py
    capital_flow.py
  schemas/
    daily.py
    intraday_5m.py
    auction.py
    ths_sector.py
    membership.py
    manifest.py
  validation/
    daily.py
    intraday_5m.py
    auction.py
    market_context.py
    coverage.py
  storage/
    data_reader.py
    data_writer.py
    manifest.py
    artifacts.py
  features/
    technical.py
    sector_strength.py
    market_regime.py
  strategies/
    tailend_ab.py
    close_limitup.py
    nextday_auction.py
    scoring.py
  backtest/
    engine.py
    execution_model.py
    costs.py
    metrics.py
    walk_forward.py
  optimization/
    parameter_search.py
    objectives.py
    candidate_registry.py
  reporting/
    csv_reports.py
    charts.py
    email_templates.py
    production_email.py
scripts/
  collect_daily.py
  collect_intraday_5m.py
  collect_auction.py
  analyze_tailend.py
  analyze_close.py
  analyze_auction.py
  backtest.py
  optimize.py
  validate_data.py
configs/
  data_sources/
  datasets/
  strategies/
  optimization/
tests/
  unit/
  integration/
  fixtures/
docs/
artifacts/                 # 运行时目录，不提交main/data
  test/<run_id>/
  research/<experiment_id>/
  release/<version>/
```

约束：
- `providers`只封装接口和原始响应解析，不决定策略。
- `collectors`只采集、规范化并写入指定暂存位置，不做策略评分。
- `validation`只校验数据并返回结构化质量报告/门禁结果。
- `features`只对已验收输入计算特征，不请求外部行情。
- `strategies`只做硬条件、评分和排序，不采集、不回测、不发邮件。
- `backtest`只读取固定数据、策略和参数版本，按成交模型模拟交易。
- `optimization`只输出候选参数，不修改正式参数。
- `reporting`只把既有结果转换成CSV/图表/邮件内容；SMTP发送是单独的生产动作。
- workflow只负责顺序和依赖，不重复实现业务逻辑。

## 2. 旧脚本 → 新模块迁移

| 旧脚本 | 目标模块/入口 | 迁移处理 |
|---|---|---|
| `fetch_board_history.py` | providers/baostock + collectors/daily + validation/daily | 拆开采集、质量校验、存储和报告；保留旧脚本作为回归对照，验收后退役 |
| `initialize_history.py` | providers/legacy 或 scripts/archive | 先比较数据源、字段、股票池和历史输出；确认无独有功能后退役 |
| `fetch_intraday_snapshot.py` | providers/eastmoney_snapshot + collectors/snapshot | 明确它是时点报价快照，不是5分钟K线；按需保留 |
| `scan_four_boards_afternoon.py` | providers/tencent_m5 + collectors/intraday_5m + strategies/tailend_ab + reporting | 按函数迁移；不允许保留单文件跨层调用 |
| `scan_star_afternoon.py` | 同上 | 科创板单位差异作为provider/schema规则，不保留第二套独立扫描器 |
| `pipeline_stages.py` | workflows/reusable + orchestration | 保留五阶段顺序思想；将业务代码移出扫描器；补全run_id隔离 |
| `scan_four_boards_daily_close.py` | strategies/close_limitup + reporting | 纯策略交集与报告拆开；邮件发送移出 |
| `scanner.py` | 无；归档后移除 | 早期入口，无workflow调用、当前已检查脚本未发现import；删除前完成全仓文档/命令引用确认 |
| `replay_daily_v2.py` | backtest/engine + execution_model | 作为旧基准保留，逐样本对照后迁移 |
| `replay_four_boards_historical.py` | backtest/walk_forward | 移除邮件路径，固定data/strategy/config版本 |
| `replay_hybrid_55day.py` | backtest/walk_forward | 合并到统一回测引擎，保留历史结果作对照 |
| `replay_star_historical.py` | backtest/walk_forward | 移除邮件路径；依赖新策略接口后退役 |
| `optimize_daily_v3.py` | optimization/parameter_search | 只输出候选参数及实验manifest；候选参数交给独立backtest |
| `collect_market_context_history.py` | collectors/ths_sector_daily、sector_membership、capital_flow等 | 按数据集拆分；未采集/未验收的数据不接入策略 |
| `collect_historical_auction.py`（仅dev/test） | collectors/auction + providers/meoz | 迁移到独立竞价采集；逐分钟快照与09:25最终值分schema |
| `repair_chinext_history_gaps.py` | scripts/ops/repair_daily_gaps.py | 保留运维修复功能；输出隔离修复包，验收后才允许写data |
| `diagnose_star_5min_and_collect_baostock.py` | collectors/intraday_5m + diagnostics/source_compare | 采集和来源比较拆开；新collector替代后退役旧入口 |
| `audit_market_context_sources.py` | tools/diagnostics/market_context_sources.py | 保留只读数据源审计 |
| `validate_daily_chart.py` | tests/integration/test_charts.py | 将图表函数从scan_star抽出后迁移为合成样本测试 |
| `benchmark_baostock_batch.py` | tools/diagnostics/benchmark_collectors.py | 保存基准结果后可移除根目录旧脚本 |
| `probe_*.py`、`compare_eastmoney_star_endpoints.py`、`investigate_blank_volume.py`、`validate_alternative_sources.py` | tools/diagnostics或归档 | 一次性来源实验；结论进入provider登记表，脚本不留在生产根目录 |

### 删除/归档候选

优先考虑从生产根目录移除：
- `scanner.py`
- `probe_alternative_sources.py`
- `probe_baostock_1100_1105.py`
- `probe_baostock_5min.py`
- `probe_eastmoney_5min.py`
- `probe_eastmoney_star_all_5min.py`
- `probe_historical_5m_providers.py`
- `probe_mairui_5min.py`
- `probe_mootdx_star_5min.py`
- `probe_pytdx_star_5min.py`
- `probe_star_5min_providers.py`
- `probe_today_quotes.py`
- `benchmark_baostock_batch.py`
- `compare_eastmoney_star_endpoints.py`
- `investigate_blank_volume.py`
- `validate_alternative_sources.py`

这些是“优先归档/删除候选”，不是已删除清单。最终删除前还要检查README/文档命令、跨分支workflow、脚本调用、历史证据是否需要保留。Git历史分支会保留旧版本；必要的源测试结论应整理进provider登记表。

不得先删除：
- `scan_four_boards_afternoon.py`、`scan_star_afternoon.py`、`scan_four_boards_daily_close.py`：仍是策略/图表/回测依赖来源。
- `fetch_board_history.py`、`initialize_history.py`、`repair_chinext_history_gaps.py`：仍涉及历史数据可复现和修复。
- `replay_*.py`、`optimize_daily_v3.py`：需先保留为基准并做结果对照。
- `audit_market_context_sources.py`、`validate_daily_chart.py`：当前workflow直接调用，迁移后再退役。

## 3. 旧工作流 → 新工作流

| 旧workflow | 新workflow/处理 |
|---|---|
| 四个`*-daily-update.yml` | 合并为`collect-daily-data.yml`：四板块可并行采集，单一writer校验后追加data |
| 四个`half-year-*.yml` | 合并为手动`historical-backfill.yml`：显式日期/板块、隔离暂存、禁止先清空权威目录 |
| `four-board-afternoon-scan.yml` | 拆成`collect-intraday-5m` → `validate-dataset` → `analyze-and-score` → `generate-report` → `send-production-email` |
| `four-board-daily-close.yml` | 拆成日线采集、校验、收盘交集策略、报告、邮件、单写入data |
| `hybrid-daily-v2-replay.yml` | `strategy-backtest.yml`，手动/PR触发，结果写research artifacts |
| `hybrid-daily-v3-optimization.yml` | 拆成`dynamic-model-optimization.yml`和`strategy-backtest.yml`，候选参数必须经过独立回测 |
| `market-context-history-backfill.yml` | 拆分行业/概念行情、成分快照、资金流collector；手动回补 |
| `market-context-source-audit.yml` | 保留手动只读diagnostics |
| `star-5min-baostock-daily.yml` | 替换为通用intraday collector；来源对比另做diagnostics；测试时不发送邮件 |
| `star-chart-validation.yml` | 迁移为CI图表单元/集成测试 |
| 两个`ths-board-*.yml` | 合并为一个THS source adapter/failover collector，测试输出隔离 |
| `chinext-history-gap-repair.yml` | 改为手动修复任务，修复数据先进入quarantine，验收后申请写data |

最终新增/保留的工作流：
- `ci-validation.yml`：PR触发；静态检查、单测、schema、合成样本；不访问行情接口。
- `collect-daily-data.yml`：生产编排或手动指定日期；只采集。
- `collect-intraday-5m.yml`：生产编排；固定14:35–14:40目标bar。
- `collect-auction.yml`：独立竞价采集。
- `collect-market-context.yml`：行业/概念/成分等独立采集入口。
- `validate-dataset.yml`：统一校验，可复用。
- `analyze-and-score.yml`：只做策略分析评分。
- `analyze-close-limitup.yml`：15:30收盘涨停交集策略。
- `analyze-auction.yml`：09:25竞价分析。
- `generate-report.yml`：只生成CSV/图表/邮件预览。
- `send-production-email.yml`：仅生产编排在全部门禁通过后调用。
- `strategy-backtest.yml`：固定数据/代码/策略/参数版本。
- `dynamic-model-optimization.yml`：独立输出候选参数。
- `historical-backfill.yml`：手动回补。
- `new-feature-strategy-dev.yml`：新功能/新策略独立测试。
- `release-gate.yml`：整合测试证据和人工批准。
- `production-orchestrator.yml`：只编排顺序，不写业务逻辑。

可通过reusable workflow实现“独立功能+统一编排”，避免日常链路出现过多互相触发的workflow_run依赖。

## 4. 动态优化 → 独立回测 → 参数发布

```text
固定data commit + 当前策略版本 + 优化空间
                    ↓
       dynamic-model-optimization
                    ↓
  candidate_params.json + experiment_manifest
                    ↓
            strategy-backtest
                    ↓
训练区间 / 验证区间 / 样本外区间
                    ↓
胜率、收益、盈亏比、回撤、交易次数、阶段稳健性
                    ↓
        参数候选验收 / 对照正式版本
                    ↓
        PR + release-gate + 人工批准
                    ↓
            main正式参数版本
```

优化器不得直接写入`configs/strategies/production`，也不能把训练区间表现当成最终效果。每次实验必须固定数据版本、策略代码commit、参数版本、随机种子、优化空间、目标函数、样本切分和成交成本模型。

验收指标应同时约束收益、盈亏比、最大回撤、交易次数、样本量、市场阶段表现及成本/滑点敏感性；不在没有基准回测前擅自设置目标阈值。

## 5. 分支迁移

- `main`：正式代码、已验收配置、生产workflow、CI和文档。
- `data`：权威数据；策略与回测只读。
- `develop`：模块化重构和集成测试。
- `strategy-dev`：策略开发、动态优化和回测研究。
- `feature/*`：单项功能或策略开发，PR进入develop或strategy-dev。
- 现有`test/*`、`fix/*`、`run/*`：冻结历史证据，不直接合并、不删除，直到迁移验收完成。

当前main没有五阶段pipeline和竞价采集脚本，dev/test/fix分支的关键Python文件存在不同blob版本。迁移前必须以固定测试样本比较各版本，不以分支名称或最新提交自动判定哪个版本正确。

## 6. 测试、报告和数据隔离

运行时产物：
- `artifacts/test/<run_id>/input/`：原始测试输入及其来源信息。
- `artifacts/test/<run_id>/reports/`：全量CSV、候选CSV、图表、质量报告、日志。
- `artifacts/research/<experiment_id>/`：候选参数、回测明细、指标、对照报告。
- `artifacts/release/<version>/`：release包、测试证据、回测验收manifest。
- `data/`：权威数据，仅验收后写入。

权限规则：
- 测试/研究程序对data只读，不具备data写入凭据。
- 测试/研究workflow不注入正式SMTP secrets。
- 测试报告标注TEST；研究报告标注RESEARCH；不得发送到正式收件人。
- release产物只包含代码、配置和验收证据，不把测试输出混入data。
- 每份报告记录run_id/experiment_id、代码commit、data commit、config/strategy/parameter version。

## 7. 分阶段实施与验收

| 阶段 | 内容 | 验收门槛 |
|---|---|---|
| 0 审计与冻结 | 暂停、资产盘点、依赖/数据schema/workflow审计 | 资产清单、迁移图、删除候选、所有触发保持暂停 |
| 1 分支与骨架 | 经批准建立develop/strategy-dev；建立src包、配置和CI | 分支权限/职责清楚；CI不访问外部行情；无生产workflow触发 |
| 2 数据契约 | 日线、5m、竞价、THS行情/成分schema与validator | 字段、时间、单位、PRE_LISTING -1、null、主键和版本均有测试 |
| 3 采集模块 | BaoStock、Tencent、THS、Meoz provider/collector拆分 | 采集只写隔离输入；错误、缺失、重复可追踪；不含策略/邮件 |
| 4 分析与报告 | 特征、策略、评分、报告模块化 | 固定输入下结果与旧版差异可解释；报告不重算策略 |
| 5 回测与优化 | 统一成交模型、回测、动态参数优化 | 固定data commit可复现；候选参数必须通过样本外回测 |
| 6 工作流隔离 | 建立新工作流；测试artifact按run_id隔离 | 测试不能写data/main、不能发送正式邮件；并发写入无冲突 |
| 7 历史回放 | 2026-06-01至2026-12-02固定数据重放 | 结果对照、样本量/缺失/前视检查和成本滑点报告通过 |
| 8 Release | PR、CI、回测验收、人工批准、发布标签 | 所有门禁通过；main只引用release版本；可回滚 |
| 9 恢复生产 | 按用户指示逐条恢复生产workflow | 单workflow验收、邮件/数据写入确认后才恢复下一条 |

## 8. 本次审计后的操作边界

当前只完成静态审计和文档迁移图。没有：
- 删除/移动Python脚本或workflow；
- 创建develop/strategy-dev；
- 合并、重置、删除任何分支；
- 修改data分支或任何权威数据；
- 改变A/B策略阈值、14:35–14:40口径、覆盖率门槛或09:25竞价规则；
- 启动采集、选股、回测、优化、邮件或Release。

下一步实施从阶段1开始，但在新分支创建和大批量文件迁移前，应先审阅本迁移地图及删除候选；之后按阶段提交PR和验收证据。


## 9. 用户最新确认的范围修订（2026-12-05）

本节覆盖本地图前文中与当前业务边界冲突的旧目标；旧内容保留为历史方案，不代表当前仍需实施。

- 日常主任务为定时任务1/2/3；任务3统一负责四板块日常日线采集。
- 四板块历史日线回补只允许用户主动触发，不进入每日定时链，不因push自动执行。
- 10:00股票池刷新是支持性维护任务，不作为第四项策略任务。
- 科创板全日5分钟采集及Tencent时间戳对照已弃用，不纳入正式生产模块/工作流；14:40正式任务所需14:35—14:40目标bar仍按既有契约保留。
- 旧地图中 collect_intraday_5m、STAR全日5分钟生产采集等表述不能被理解为恢复/新建已弃用的STAR测试功能；任何新workflow均须重新对照主台账和日常自动化台账。
- 数据分析模块第一轮静态审计见 docs/ANALYSIS_MODULE_AUDIT.md。实施次序为先纯特征，再策略纯函数，再报告拆分；扫描与回测复用同一features/strategies实现。
- 本阶段不改变工作流、不恢复任务、不执行真实采集/扫描/回测/优化/邮件；不删除或移动旧脚本。

## 数据入口caller审计补充（2026-12-05）
- 兼容入口与实际workflow调用关系见`docs/DATA_ENTRYPOINT_AUDIT.md`。
- 特别注意：旧`collect_market_context_history.py`仍被市场上下文回补workflow调用；新`ashare.collectors.market_context`和`ashare.orchestration.historical_backfill`尚未接管。完成逐项数据契约/输出路径/持久化等价核对前，不替换旧脚本。
- 兼容wrapper存在不等于所有workflow caller已切换到新模块；workflow checkout分支与实际运行SHA必须单独核对。
