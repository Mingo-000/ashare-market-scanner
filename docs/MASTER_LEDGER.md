# A股量化系统主台账

更新日期：2026-12-11（北京时间）  
仓库：`Mingo-000/ashare-market-scanner`  
正式代码基线：`main`

本文件是项目唯一总入口，记录长期有效的业务边界、分支/资产规则、开发验收门禁和专项文档索引。它不记录逐次开发日志、逐条Run明细或历史迁移过程。

## 1. 项目目标

构建一套云端运行、可复核的A股数据采集与量化筛选系统。

业务闭环：

**数据采集 → 数据质量校验 → 特征/市场环境分析 → 策略筛选、评分与排序 → 图表/报告 → 通知 → 必要结果归档。**

系统以稳定完成业务闭环为目标，不为增加技术复杂度而增加不必要的任务、数据或流程。

## 2. 权威分支与资产边界

| 分支/位置 | 职责 | 规则 |
|---|---|---|
| `main` | 正式业务代码、配置、依赖、文档和正式Workflow | 唯一正式代码基线 |
| `data` | 权威行情数据及数据资产 | 原件受保护；未经明确授权不得删除、重置或覆盖 |
| `reports` | 报告、图表和邮件附件归档 | 只存报告类产物，不放业务代码或Workflow |
| 其他分支 | 隔离开发、测试、审查和历史追溯 | 不作为正式运行代码来源 |

GitHub主要保存代码、配置、测试、文档和Workflow。正式行情数据、运行结果、研究结果及诊断产物以腾讯云资产目录为主。

## 3. 正式业务任务

| 任务 | Workflow | 业务职责 |
|---|---|---|
| 09:26竞价分析 | `.github/workflows/auction-analysis.yml` | 竞价数据准备/采集、分析评分、报告和邮件 |
| 09:45开盘池观察 | `.github/workflows/opening-pool-0945.yml` | 读取前一交易日主板收盘涨停池，观察开盘初段三根5分钟K线 |
| 14:40尾盘扫描 | `.github/workflows/four-board-afternoon-scan.yml` | 四板块目标K线采集、分析评分、图表、报告和邮件 |
| 15:30收盘任务 | `.github/workflows/four-board-daily-close.yml` | 四板块日线采集、股票池/涨停池维护、收盘分析、报告和邮件 |

具体触发方式、可选参数、暂停项和当前Workflow事实，以 `docs/WORKFLOW_INVENTORY.md` 及当前main工作流文件为准。Workflow文件存在不等于业务E2E已验收。

## 4. 系统模块边界

- **Providers：**外部数据源连接、协议和通用客户端适配。
- **Collectors：**按数据业务类型完成获取、标准化、质量检查和持久化。
- **Analysis / Features：**计算指标、特征、市场环境及板块强弱；不负责外部采集和交易决策。
- **Strategies：**执行策略硬条件、候选筛选、评分和排序；评分不能放宽硬条件。
- **Scanners / Orchestration：**组合具体任务流程；编排层只负责入口、参数、调用顺序和状态，不复制业务逻辑。
- **Research：**历史评估、表现跟踪、归因和候选方案研究；不得未经批准修改正式策略或触发生产任务。
- **Reporting / Notifications：**Reporting生成报告、图表和邮件草稿；Notifications负责邮件封装、凭据和发送。
- **公共基础设施：**Storage、Config、Schema、校验及Manifest等跨模块能力，不因此形成额外业务任务。

核心业务实现位于 `ashare/`。Workflow只承担触发、运行环境、参数和薄编排。

## 5. 长期开发与运行规则

1. `main` 是唯一正式代码和Workflow基线；每项工作开始前核对最新main SHA及相关文件。
2. 所有代码、配置和Workflow改动先在独立分支完成，不直接在main开发。
3. 分支完成后审查完整diff、影响范围、测试证据和回滚方案；未经用户明确批准不得合并main。
4. 测试必须与正式数据、正式收件人和正式归档隔离。未经授权不得触发生产采集/扫描、正式邮件、历史回补、回测、参数优化或云端写入。
5. 不得擅自删除、覆盖或迁移云端数据、报告、研究结果、诊断、代码快照及Runner资产。
6. 单只股票最多读取2次（首次及1次重试）；仍失败则标记FAIL并隔离，不零填、不因停牌等原因豁免。
7. 数据不完整、接口失败或校验失败不得伪装为有效数据；是否允许发布由对应数据契约和质量门禁决定。
8. 不把代码提交、Workflow绿色、Run创建或SMTP接受单独视为业务验收通过。结论必须对应实际代码SHA、运行产物和必要的完整性/回读证据。
9. 所有业务日期和时间使用北京时间（UTC+8）。
10. 不擅自修改正式调度、外部cron/systemd、Runner服务、凭据、云端目录或正式配置。
11. 同一组Workflow或同一代码文件同一时间只能由一个对话负责写入；其他对话可只读检查。
12. 发现文档与代码不一致时，先核对当前main实现并标明差异；历史文档不得覆盖用户最新确认或当前代码事实。

## 6. 专项文档索引

| 文档 | 维护范围 |
|---|---|
| `docs/PROJECT_CONTEXT_GUIDE.md` | ChatGPT项目上下文读取、对话分工和交接规范 |
| `docs/PROJECT_CURRENT_STATE.md` | 当前基线、任务状态、阻塞和下一步 |
| `docs/ARCHITECTURE_TARGET.md` | 系统架构、模块边界和数据流 |
| `docs/WORKFLOW_INVENTORY.md` | 正式Workflow入口、参数、触发与暂停状态 |
| `docs/CLOUD_STORAGE_AND_RUNNER_POLICY.md` | 云端目录、Runner、存储保护和迁移门禁 |
| `docs/REPOSITORY_DATA_GOVERNANCE.md` | 分支、数据资产和仓库读写治理 |
| `docs/RUNTIME_ENVIRONMENT.md` | Python与云端运行环境约束 |
| `docs/FEATURE_FORMULA_REGISTRY.md` | 特征公式口径与固定样本基线 |
| `docs/AUCTION_0925_DATA_CONTRACT.md` | 竞价数据字段、质量和输出契约 |
| `docs/AUCTION_0925_STRATEGY_CONTRACT.md` | 竞价策略规则和边界 |
| `docs/RESEARCH_LAYER_ARCHITECTURE.md` | 研究层模块边界 |
| `docs/STRATEGY_PERFORMANCE_FEEDBACK.md` | 策略表现监测、回溯和反馈设计 |
| `docs/SINA_SECTOR_HISTORY_COLLECTOR.md` | 新浪行业/概念历史数据采集说明 |
| `docs/market-context-data-design.md` | 行业/概念成分和行情数据设计 |
| `docs/analysis/INPUT_CONTRACTS.md` | 分析与策略模块输入输出契约 |
| `docs/data-dictionary/market-context-1530.md` | 15:30市场上下文数据字典 |

开始任何专项工作：先读本台账，再按任务读取对应专项文档，并核对当前main、PR、Actions和实际产物。历史Git提交、PR和Run用于追溯，不作为当前执行指令。
