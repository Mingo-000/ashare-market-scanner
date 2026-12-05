# 量化研究与数据分析系统架构

状态：第一阶段架构基线；以 main 当前代码为基准，分阶段迁移，不整体覆盖任何历史分支。

## 1. 项目边界

- `main` 是唯一正式代码、正式配置和正式工作流来源。
- `data` 是权威数据资产分支，历史原件永久保留；程序与研究任务默认只读。
- 腾讯云自托管 Runner 是正式运行环境。代码、数据、运行结果分开存储。
- 云端数据根目录由 `ASHARE_DATA_ROOT` 指定；当前正式路径为 `/var/lib/ashare-cloud-assets/current/branch-assets/current/data/data`。
- 运行结果按 `runtime/results/<task>/<run_id>` 隔离；研究实验按 `runtime/research/<experiment_id>` 隔离；诊断按 `runtime/diagnostics/<run_id>` 隔离。
- 本次重构不恢复暂停中的业务工作流，不触发采集、扫描、回测、优化或正式邮件。

## 2. 目标代码结构

```text
ashare/
  providers/       # BaoStock、Tencent、AKShare/THS、Eastmoney 等数据源适配
  collectors/      # 日线、5分钟、竞价、行业/概念数据采集
  universe/        # 四板块当前股票池、交易日历、股票代码分类
  schemas/         # 统一数据契约、字段和单位定义
  validation/      # 完整性、重复、异常、上市状态和覆盖率门禁
  storage/         # 云端路径、数据版本、manifest、结果隔离
  features/        # MA、量价、板块强弱、市场阶段等特征
  strategies/      # A/B尾盘、收盘涨停交集、次日竞价策略
  backtest/        # T+1、涨跌停可成交性、费用、滑点和组合回测
  optimization/   # 候选参数搜索，不直接发布正式参数
  reporting/       # CSV、图表、报告内容生成
  notifications/   # 正式邮件发送，与报告生成分离
  orchestration/  # 只编排模块顺序，不实现业务逻辑

configs/
  data_sources/
  datasets/
  strategies/
  backtest/
  runtime/

scripts/
  maintenance/     # 手动数据修复、初始化和运维入口
  diagnostics/    # 数据源探测、诊断和一次性检查
  research/       # 手动研究工具入口

tests/
  unit/
  integration/
  regression/
  fixtures/

.github/workflows/ # 只保留薄编排入口和可复用工作流
docs/
old/               # 已归档旧版程序和工作流，保留历史证据
```

## 2.1 模块粒度与复用原则（用户确认，2026-12-05）

**按业务功能拆分，按技术能力复用。** 逻辑步骤分层说明不意味着每个步骤都要成为独立模块、程序或工作流。

- 日线采集模块内部完整执行“获取 → 标准化 → 校验 → 存储”；日线校验和存储不单独拆成三个业务模块。
- 5分钟、竞价、行业/概念等采集也按数据业务类型组织为完整模块，内部复用通用provider、schema、validator和storage能力。
- 四板块使用统一采集引擎，通过配置表达差异，不复制四套代码。
- 优先保持同一Python项目和云端运行环境内的模块化；不引入不必要的微服务或复杂分布式架构。
- 数据采集、数据分析、量化策略、回测/优化、报告/通知按业务边界分开；每个模块内部允许保留紧密耦合的小步骤。

## 3. 数据与研究流水线

数据源适配 → 原始采集 → 标准化 → 数据质量门禁 → 数据集版本/manifest → 特征计算 → 策略硬条件 → 评分排序 → 独立回测 → 参数优化 → 样本外验证 → 发布门禁 → 报告/通知。

每层只做自己的职责。工作流只负责依赖顺序；不得在 YAML 中复制业务逻辑，也不得让策略脚本自行采集、发邮件或修改正式参数。

## 4. 关键业务契约

- 四板块统一使用 `main_sh`、`main_sz`、`chinext`、`star`；板块差异通过参数/配置表达，不复制四套采集引擎。
- 当前股票池快照与历史点时股票池是不同概念。最新 `universe.csv` 不得被回测当成所有历史日期的股票池。
- 日线、5分钟、竞价、行业/概念数据使用独立 schema；时间戳、成交量单位、来源、采集时间和缺失状态必须明确。
- 上市前 `-1` 占位必须标记为 PRE_LISTING，不能参与价格指标、特征和回测。
- 数据完整性门槛维持已确认的 100%；不以策略未通过掩盖数据缺失。
- A/B策略硬条件和已确认阈值不因重构改变；评分只负责通过硬条件后的排序。
- 14:40目标K线仍为14:35–14:40；15:30收盘策略和09:25竞价策略保持独立入口。
- 优化器只生成带版本的候选参数；候选必须由独立回测在固定数据版本上验证，经过样本外门禁和批准后才能发布。

## 5. 分支治理

- `main`：唯一正式主干；只接收完成测试、数据契约检查和回归验收的代码。
- `data`：永久权威数据资产，不参与代码重构和常规代码合并。
- `strategy-dev`：策略研究、回测和优化实验；不直接成为生产运行来源。
- `feature/*`、`fix/*`：短期开发分支，完成后通过 PR 合并 main。
- `refactor/quant-research-architecture`：本次短期整合分支；验收后合并 main 并归档，不作为第二套长期系统。
- 既有 `test/*`、`run/*`、`task/*`、`analysis`、`report`、`develop`、`ops/*` 等分支先保留为历史证据；不批量删除、不强制重置。

## 6. 迁移原则

1. 以最新 main 为基线，不用旧分支整体覆盖 main。
2. 从 `refactor/cloud-first-storage` 选择性迁入云端路径、版本检查、云端 Runner 和存储隔离能力。
3. 从 `integrate/four-board-universe-to-main` / `task/four-board-universe-refresh` 迁入已验证的四板块股票池功能；一次性初始化与每日10:00刷新分开管理。
4. 从 `task/afternoon-1440-strategy` 只迁移经核对的策略代码、配置和测试；该分支含大量历史 CSV，不整体合并。
5. 先迁移共享基础设施和数据契约，再迁移采集、校验、特征、策略、回测、优化、报告和工作流。
6. 每迁移一层，保留旧入口兼容壳，执行单元测试、固定样本回放和新旧结果对照；完成调用迁移后才讨论归档旧入口。
7. 所有历史数据、CSV、报告、manifest、提交历史和旧版 Runner 程序永久保留；不清理 GitHub 原件和云端正式数据。

## 7. 当前实施顺序

- 阶段A：建立包结构与统一存储/股票池入口（本分支首批变更）。
- 阶段B：按数据业务类型迁移完整采集模块（获取/标准化/校验/存储）；公共 provider、schema、validator、storage 能力按复用需要抽取。当前已迁移四板块股票池刷新模块、日线采集模块和开盘集合竞价采集模块；行业/概念历史数据与资金流采集、5分钟数据和盘中快照仍待审查迁移。
- 阶段C：拆分14:40、15:30、09:25策略与报告/通知。
- 阶段D：统一回测成交模型，隔离优化实验和候选参数发布。
- 阶段E：收敛 GitHub Actions 为薄入口与可复用编排，保留现有暂停状态。
- 阶段F：静态检查、单测、集成测试、固定数据回放和发布门禁；全部通过后再合并 main。

本文件是目标架构和迁移边界，不代表所有模块已经迁移或验收完成。


## 8. 旧版程序独立封存（用户确认，2026-12-05）

旧程序不作为长期的 `old/` 子目录留在新主项目中。迁移完成后，集中复制到独立仓库 `ashare-market-scanner-legacy`，保留完整目录结构、工作流、配置、依赖说明和可追溯Git历史，并以只读封存为目标。

归档采用“先替代、后复制封存、再移除新仓库中的旧实现”的顺序：

1. 盘点旧脚本、入口、依赖、工作流调用、数据读写和外部引用。
2. 新模块迁移后通过静态检查、单测、固定样本回归和新旧结果对照。
3. 将调用方迁至新模块，确认旧脚本不再被正式工作流或其他程序调用。
4. 将旧代码及历史Git记录复制到独立legacy仓库，并核验目录、文件和提交历史。
5. 在新主项目移除已被替代的旧实现；仍有用途的兼容CLI/必要配置保留，直到调用链完全迁移。

归档仅复制代码，不迁移或删除GitHub原始数据、历史CSV、报告、manifest、data分支、云端正式数据和Runner资产。不得因建立legacy仓库而删除或重写原分支、原仓库历史。legacy仓库不作为生产运行来源。


## 9. 下一批采集模块迁移边界与工作流风险（2026-12-05）

- `collect_market_context_history.py` 是复合脚本：包含BaoStock股票日线缺口回补，以及Eastmoney行业/概念历史K线、供应商计算资金流和当前成分股快照。市场上下文模块只承接后者；股票日线回补必须与现有 `ashare.collectors.daily` 的职责关系先明确，不能复制一套平行日线引擎。
- 当前成分股接口只提供当前快照，不能回填成历史成员关系；资金流字段保留供应商计算方法说明，不得描述为交易所确认的机构资金流。
- `audit_market_context_sources.py` 属于只读诊断；`fetch_intraday_snapshot.py` 属于时点快照而非5分钟K线；`diagnose_star_5min_and_collect_baostock.py` 需要把5分钟采集与来源对照诊断分开。
- 现有market-context回补workflow会在main相关文件push时触发，并写入旧测试分支；STAR 5分钟workflow会在push时运行GitHub-hosted Runner、写回main并发送正式邮件。不得因替换根脚本或PR合并意外触发。调用方和数据落点未审查完成前，旧脚本/工作流保持原样。
- 迁移先做业务模块与纯函数测试，再做调用链迁移和工作流编排；不运行真实市场采集、历史回补、邮件或生产写入来验证架构。


### 10. 市场上下文采集模块首版（2026-12-05）

新增 `ashare.collectors.market_context`，负责Eastmoney行业/概念分类、历史板块K线、供应商计算资金流和当前成分股快照。模块完整执行数据获取、标准化、基础结构校验与按日期归档；不承担股票日线历史回补，避免与日线采集引擎重复。

- 默认数据根目录：`data_root()/market_context/eastmoney_sectors`。
- 默认诊断根目录：`diagnostics_root()/market-context-history`，按运行ID隔离。
- 当前成分股明确标记 `historical_membership=False`；当前接口不支持的历史成分关系不回填。
- 资金流来源标记为 `eastmoney_vendor_calculated`，保留“按订单规模分类的供应商计算值，非交易所确认机构资金流”方法说明。
- 通过注入式数据获取函数和路径实现离线单元测试；不在模块导入时创建目录或访问网络。
- 当前仅新增模块与纯函数/契约测试，旧混合脚本和push触发工作流尚未切换。下一步先等待CI验证，再审查并整合BaoStock交易日历入口，之后才设计安全的工作流调用迁移。


## 11. 日线采集器导入与运行配置边界（2026-12-05）

日线采集器的 `BOARD` 是单次运行参数，不应成为Python模块导入条件。已把板块合法性检查放在 `main()` 执行入口，并将报告目录创建延后到实际写报告时，避免导入模块时提前创建运行目录。新增导入契约测试；采集逻辑和数据契约不变。

最近一次CI失败Run [47457298855](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47457298855) 是Runner拉取GitHub代码时443连接超时/TLS中断，测试步骤未执行。不得将该Run归类为代码测试失败或成功；需在后续PR验证中重新执行。

补充：`main(board_name=None)` 可由编排方显式传入板块；未传入时继续读取既有 `BOARD` 环境变量，兼容原命令行入口。


## 12. 盘中时点快照采集模块

原 fetch_intraday_snapshot.py 已迁入 ashare.collectors.intraday_snapshot，根目录保留CLI兼容入口。采集业务逻辑、字段映射、分页完整性检查、重试和状态判定保持原样；数据写入统一 data_root()，报告使用run隔离的 results_root()。该模块采集的是某一时点的行情快照，不是5分钟K线。

diagnose_star_5min_and_collect_baostock.py 与 audit_market_context_sources.py 及相关工作流尚未迁移；特别是STAR 5分钟工作流具有push触发和正式邮件副作用，必须继续保持不变，直到单独完成调用链和工作流安全迁移。


## 13. 历史股票日线回补模块

旧混合脚本中的历史股票日线回补完整迁入 `ashare.collectors.daily_backfill`。其业务流程和数据校验保持旧版行为：按缺失交易日获取历史股票池，分四板块、排除ST/退市，对股票逐一请求日线，只有整日完整且有效才写文件，并且绝不覆盖已存在的日期文件。交易日历由任务入口提供，数据写入使用统一 `data_root()`。该模块尚未接入正式任务入口，旧混合脚本和工作流保持原样。


## 14. 历史数据回补任务编排入口

新增 `ashare.orchestration.historical_backfill`，作为旧复合脚本的替代编排入口。它按原业务顺序取得BaoStock权威交易日历，调用历史股票日线回补模块，再调用Eastmoney市场上下文采集模块，并汇总总报告和最终状态。交易日历适配器位于 `ashare.providers.baostock`；日线回补和行业/概念采集仍是两个完整业务模块，编排层不复制业务逻辑。

当前入口支持 `START_DATE` / `END_DATE` 环境变量，默认日期沿用旧脚本；运行方式为 `python -m ashare.orchestration.historical_backfill`。已完成离线单元测试，但尚未连接生产工作流，也未执行真实数据采集。旧脚本和旧工作流继续保留，待固定样本新旧结果对照及调用链迁移后再处理。


## 15. 只读市场上下文来源审计

旧 `audit_market_context_sources.py` 已迁入 `ashare.diagnostics.market_context_sources`。它仅验证Eastmoney行业/概念列表、当前成分股、板块历史及指数历史接口的可用性和返回结构，不采集或写入正式市场数据。保留旧检查范围、日期参数和PASS判定；网络请求通过依赖注入隔离测试，报告使用run隔离诊断路径。旧根脚本和工作流尚未切换。

5分钟旧复合脚本需要进一步拆为BaoStock数据采集和Tencent时间戳对照诊断；新采集模块不得覆盖或删除已存在日期文件，不能继承旧脚本的破坏性写文件行为。


## 16. STAR全日5分钟采集与来源对照诊断

BaoStock全日5分钟数据采集迁入 `ashare.collectors.five_minute`，仅负责STAR板块既有股票池。Tencent原生5分钟数据获取及时间戳对照迁入 `ashare.diagnostics.five_minute_source_comparison`；Tencent endpoint/header/timeout集中在 `ashare.providers.tencent`，采集模块不再依赖策略扫描脚本。

新采集器保留旧版已完成交易日选择、股票池范围、BaoStock字段与查询参数、重试和48根完整性判定。为遵守数据资产不可覆盖/删除规则，已有日期CSV一律保留并跳过，不再沿用旧脚本覆盖或删除文件的行为。当前未连接任何工作流，旧STAR正式邮件链保持原样。

- STAR 5分钟采集只把完整覆盖（全股票至少48根且无查询错误）的数据写入正式日期CSV；不完整数据仅放在run隔离诊断目录，避免被下游误当作完整数据。已有日期文件先做覆盖检查，绝不覆盖或删除。
- `ashare.orchestration.star_five_minute` 协调BaoStock采集和Tencent时间戳对照，输出兼容旧字段的汇总诊断报告；当前尚未接入任何生产工作流。
