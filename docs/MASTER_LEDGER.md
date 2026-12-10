# A股量化系统主台账

更新日期：2026-12-11（北京时间）
仓库：`Mingo-000/ashare-market-scanner`
正式代码基线：`main`
本文件定位：**系统总览、模块说明、文件索引与长期有效规则**。不记录逐次开发日志、测试日志或历史 Run 明细。

---

## 1. 项目简介

本项目用于构建一套云端运行的 A 股数据采集与量化筛选系统。

核心业务闭环：

**采集行情数据 → 数据校验与整理 → 特征/市场环境分析 → 策略筛选、评分和排序 → 生成图表与报告 → 邮件发送 → 必要结果归档。**

系统以稳定、可复核地完成业务闭环为目标。模块和技术架构服务于业务，不为增加技术复杂度而增加无必要的任务、数据或流程。

## 2. 仓库、分支与数据资产

| 分支/位置 | 职责 | 基本规则 |
|---|---|---|
| `main` | 正式业务代码、配置、依赖、文档和正式工作流 | 唯一正式代码基线 |
| `data` | 权威行情数据及数据资产 | 历史原件受保护；未经明确授权不得删除、重置或直接覆盖 |
| `reports` | 报告、图表和邮件附件归档 | 只存报告类产物，不放业务代码和工作流 |
| 其他开发分支 | 隔离开发、测试和审查 | 不作为正式运行代码来源；完成任务后按授权规则处理 |

GitHub 主要保存代码、配置、文档、测试和工作流。正式行情数据、运行结果、研究结果及诊断产物以腾讯云存储为主。

## 3. 系统总体架构

系统按业务职责分为以下模块：

| 模块 | 主要职责 | 不负责的事项 |
|---|---|---|
| 数据采集 Collectors | 获取外部行情、解析响应、字段标准化、质量校验和数据保存 | 策略判断、评分和邮件 |
| 数据分析 Analysis / Features | 读取有效数据，计算指标、特征、市场环境及板块强弱 | 外部采集、交易决策 |
| 量化策略 Strategies | 执行硬条件、候选筛选、评分和排序 | 放宽硬条件、修改原始数据 |
| 扫描与业务适配 Scanners | 将采集、分析和策略组合为具体时点的业务扫描 | 重复实现公共采集或报告能力 |
| 回测与研究 Research | 历史评估、表现跟踪、归因和候选方案研究 | 未经批准修改正式策略或触发生产任务 |
| 报告 Reporting | 生成报告内容、图表、CSV/JSON等文件及邮件草稿 | 管理SMTP凭据和发送流程 |
| 通知 Notifications | 邮件封装、SMTP传输及发送 | 决定策略结果和报告内容 |
| 运行编排 Orchestration | 任务入口、运行参数、模块调用顺序和状态汇总 | 复制采集、分析或策略业务逻辑 |
| 公共基础设施 | Providers、Storage、Config、Schema、校验及Manifest等 | 不形成额外业务任务 |

基本数据流：

`数据源 → Collectors → Storage / Manifest → Analysis / Features → Strategies → Scanners / Orchestration → Reporting → Notifications → reports归档`

## 4. 正式业务任务

当前仓库保留四个业务工作流入口：

| 任务 | 工作流文件 | 主要功能 |
|---|---|---|
| 09:26 竞价分析 | `.github/workflows/auction-analysis.yml` | 竞价数据准备与采集、分析评分、报告和邮件 |
| 09:45 开盘池观察 | `.github/workflows/opening-pool-0945.yml` | 读取前一交易日主板收盘涨停池，观察开盘初段5分钟K线并输出结果 |
| 14:40 尾盘扫描 | `.github/workflows/four-board-afternoon-scan.yml` | 四板块目标时点K线采集、分析评分、图表、报告和邮件 |
| 15:30 收盘任务 | `.github/workflows/four-board-daily-close.yml` | 四板块日线采集、股票池/涨停池维护、收盘分析、报告和邮件 |

工作流只承担触发、环境、参数和调用编排；具体业务逻辑应位于 `ashare/` 对应模块。

**触发状态说明：**当前工作流清单记录上述入口为手动 `workflow_dispatch`。仓库外的 cron、systemd timer 或其他调度器不由该清单证明；涉及调度状态时必须另行核验，未经确认不得修改或恢复定时器。

**市场行情状态：**09:26、14:40、15:30中的行业/概念市场行情采集目前处于暂停状态，不能仅因工作流文件仍存在就认定已恢复。新数据源须先完成独立评估和隔离验证，再经用户确认启用。

## 5. 核心代码目录与文件作用

| 路径 | 作用 |
|---|---|
| `.github/workflows/` | GitHub Actions入口；负责触发、Runner、参数和调用顺序 |
| `.github/workflows/_cloud-code-bootstrap.yml` | 共享云端启动入口；校验运行条件并准备指定代码快照 |
| `ashare/collectors/` | 各类行情和股票池数据采集 |
| `ashare/providers/` | BaoStock、行情供应商等外部数据源连接适配 |
| `ashare/analysis/` | 业务数据分析和分析流程 |
| `ashare/features/` | 可复用指标与特征计算 |
| `ashare/strategies/` | 策略硬条件、筛选、评分和排序 |
| `ashare/scanners/` | 具体时点/任务的扫描业务 |
| `ashare/orchestration/` | 正式任务及维护任务的流程编排 |
| `ashare/reporting/` | 报告、图表、文件输出和邮件草稿生成 |
| `ashare/notifications/` | 邮件发送与通知能力 |
| `ashare/storage/` | 数据路径、存储接口和生命周期相关能力 |
| `ashare/config/` | 程序配置与运行参数 |
| `ashare/research/` | 策略表现跟踪、研究、评估和反馈 |
| `ashare/diagnostics/` | 数据源探测、运行诊断和只读审计 |
| `tests/` | 单元测试、集成测试及固定样本验证 |
| `docs/` | 架构、数据契约、工作流和各专项技术说明 |
| `archive/` | 仅供追溯的历史文档/台账快照（如存在）；不是当前执行指令 |

文件或模块的实际调用关系以当前 `main` 代码和工作流为准；本表是目录职责索引，不代表目录内每项能力都已接入生产或通过验收。

## 6. 数据源与数据范围

系统围绕以下数据类型组织采集和存储：

- **个股数据：**日线、竞价数据、业务任务需要的盘中目标K线/行情。
- **市场与板块数据：**行业指数/板块行情、概念行情，以及策略需要的行业/概念成分股数据。
- **股票池数据：**四板块股票池、主板涨停池等业务所需快照。
- **运行与研究数据：**Manifest、质量报告、扫描结果、图表、研究和诊断产物。

四个股票板块：沪市主板（SH）、深市主板（SZ）、创业板（CY）、科创板（STAR）。

数据源应按数据类型独立管理。当前日线采集以 BaoStock 为既有实现；其他实时/盘中及市场数据源的可用性、配额和生产启用状态必须以专项核验为准。妙想 API 等候选来源处于研究/评估阶段，不因完成接口研究就视为正式数据源。

## 7. 腾讯云与存储信息

### 7.1 云端运行环境

| 项目 | 当前已知配置 |
|---|---|
| 云服务 | 腾讯云 Lighthouse |
| 地域 | 上海（ap-shanghai） |
| 系统 | Ubuntu 24.04.4 |
| 计算资源 | 4 vCPU、约3.6 GiB RAM |
| 系统盘 | 40 GiB |
| 自托管Runner | `tencent-cloud-runner`、`tencent-cloud-runner-2` |
| Runner标签 | `self-hosted`、`tencent-cloud`、`Linux`、`X64` |

云主机规格和Runner在线状态可能变化；执行维护、并发评估或资源清理前必须重新只读核验。

### 7.2 云端目录

默认资产根目录：

`/var/lib/ashare-cloud-assets`

| 路径 | 用途 |
|---|---|
| `current/branch-assets/current/data/data` | 当前权威数据目录（对应 `ASHARE_DATA_ROOT`） |
| `runtime/code/<commit-sha>/` | 按代码SHA隔离的运行代码快照 |
| `runtime/results/<task>/<run_id>/` | 任务运行结果 |
| `runtime/research/<experiment_id>/` | 研究与实验结果 |
| `runtime/diagnostics/<run_id>/` | 诊断和审计报告 |
| `runtime/cache/` | 可重建缓存候选，清理前需确认引用关系 |
| `runtime/tmp/<run_id>/` | 运行临时文件，不能仅凭目录名称自动删除 |

核心配置变量：`ASHARE_CLOUD_ASSET_ROOT`、`ASHARE_DATA_ROOT`、`ASHARE_RESULTS_ROOT`、`ASHARE_RESEARCH_ROOT`、`ASHARE_DIAGNOSTICS_ROOT`、`ASHARE_STORAGE_BACKEND`。

当前存储后端为 `filesystem`。生产路径不可用时应失败关闭，不得回退到仓库根目录中的本地数据。

### 7.3 COS状态

COS存储桶：`ashare-research-archive-1550066518`（上海地域、私有桶）。

**当前COS后端尚未实现/启用。** `cos://` 不是Linux文件系统路径，不得直接作为本地目录使用。启用前必须实现对象存储适配器，并验证版本、Manifest、SHA-256、原子发布、并发和读写行为。

## 8. 长期有效的开发与运行规则

1. `main` 是唯一正式代码和工作流基线；开始工作前核对最新main SHA及相关文件。
2. 所有程序、配置和工作流改动先在独立分支完成；不得直接在main开发。
3. 开发分支完成审查和隔离验证后，先提交变更说明、完整diff和回滚方案；未经用户明确批准不得合并main。
4. 测试必须与生产数据、正式收件人和正式归档隔离；未经授权不得触发生产采集、扫描、邮件、历史回补、回测、优化或云端写入。
5. 不把workflow绿色、Run创建、SMTP接受或代码提交单独视为业务验收通过；结论必须对应实际代码SHA、运行产物和必要的完整性证据。
6. 所有业务日期和时间使用北京时间（UTC+8）。
7. 单只股票最多读取2次（首次及1次重试）；仍失败则记为FAIL并隔离，不增加额外状态分支。
8. 数据资产保护优先。日线同日期数据的自动更新/原子替换机制仍需由数据采集专项设计并验收；新机制正式确认前，不得据此直接覆盖现有权威文件。
9. 不擅自修改正式调度、外部cron/systemd、Runner服务、云端目录、凭据或数据资产。
10. 发现文档与代码不一致时，先标明差异并核对main实际实现；不得把旧文档中的历史描述当作当前运行事实。

## 9. 专项文档索引

以下文档保留的是仍有长期参考价值的架构、业务契约和技术规范，不是开发日志：

| 文档 | 维护内容 |
|---|---|
| `docs/ARCHITECTURE_TARGET.md` | 系统整体架构、模块边界和架构约束 |
| `docs/WORKFLOW_INVENTORY.md` | 当前工作流入口、触发方式、调度核验状态 |
| `docs/CLOUD_STORAGE_AND_RUNNER_POLICY.md` | 云端目录、Runner、存储保护和迁移规范 |
| `docs/REPOSITORY_DATA_GOVERNANCE.md` | 仓库分支、数据资产和读写治理规则 |
| `docs/RUNTIME_ENVIRONMENT.md` | Python版本和云端运行环境约束 |
| `docs/FEATURE_FORMULA_REGISTRY.md` | 指标/特征公式口径及固定样本基线 |
| `docs/AUCTION_0925_DATA_CONTRACT.md` | 竞价采集字段、数据质量和输出契约 |
| `docs/AUCTION_0925_STRATEGY_CONTRACT.md` | 次日竞价策略规则和边界 |
| `docs/RESEARCH_LAYER_ARCHITECTURE.md` | 研究层目标架构与模块边界 |
| `docs/STRATEGY_PERFORMANCE_FEEDBACK.md` | 策略表现监测、回溯和反馈设计 |
| `docs/SINA_SECTOR_HISTORY_COLLECTOR.md` | 新浪行业/概念历史日线采集器说明 |
| `docs/market-context-data-design.md` | 行业/概念成分和行情数据设计 |
| `docs/analysis/INPUT_CONTRACTS.md` | 分析与策略模块输入输出契约 |
| `docs/data-dictionary/market-context-1530.md` | 15:30市场上下文数据字典 |

若某份专项文档与main实际代码冲突，以当前代码为准，并由对应模块在专项任务中更新文档。

---

**使用方式：**开始项目工作先读本台账，再按任务读取对应专项文档，并核对最新main代码。历史档案仅用于追溯，不作为当前执行指令。
