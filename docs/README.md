# 百万计划｜文档总索引

> 本文件是 `docs/` 的唯一文档目录入口。按区域、职责和状态查找；各文档正文只维护自己负责的事实，不在本索引复制规则正文。

## 协作职责与事实来源

00总控及01—08为管理、协调、审查、验收和台账维护角色，不承担实际研发。每项研发由独立研发子对话在专项分支完成开发、测试、修复、提交、PR和交付全流程。项目规则、状态和正式结论以GitHub当前main正式台账为唯一事实源；不得以项目附件、数据源文件或聊天记录替代。业务程序读取其业务数据源不受此治理规则限制。

- 仓库：`Mingo-000/ashare-market-scanner`
- 本次治理规则更新基线：`main` @ `b6845cb333c11ca4da773b4774021b3568374d8c`
- 更新日期：2026-12-14（UTC）
- 正式文档数量：31份Markdown（含本索引；不含任务期间的active临时台账）
- 00—08是ChatGPT项目长期职责分区，不是GitHub分支。

## 1. 如何读取和维护

1. 所有工作先读 `MASTER_LEDGER.md` 与 `PROJECT_CURRENT_STATE.md`。
2. 分支由专门「新建分支」对话创建；00—08负责提出任务要求和创建请求，不创建分支。
3. 00—08仅承担管理、协调、任务拆解、状态跟踪、审查、验收和台账维护；独立研发子对话在专项分支完成开发到交付的全生命周期，区域不得接管分支或直接修改研发成果。
4. 按任务只读对应的 `ledgers/0X_*.md`；跨区域任务才扩展读取范围。
3. 从领域台账进入所需技术契约、字段字典、架构文档或Workflow清单。
4. 代码、Workflow和文档的实现状态以当前main及可复核运行证据为准；设计文档不代表实现授权或业务验收。
5. 同一事实只保留一个权威正文；索引和其他文档只保留摘要及链接。
6. 逐次开发、测试和审计过程只进入专项任务小台账；完成后把最终有效结论写入领域台账，再删除小台账。Git提交、PR和Actions记录负责历史追溯。

## 2. 00｜项目总控

| 文档 | 唯一职责 | 当前状态 |
|---|---|---|
| [MASTER_LEDGER.md](MASTER_LEDGER.md) | 全局规则、授权边界、分层原则、资产保护和开发纪律 | 当前有效；全局规则权威入口 |
| [PROJECT_CURRENT_STATE.md](PROJECT_CURRENT_STATE.md) | 当前业务状态、重要事项和高频入口 | 当前状态快照；需随重要状态变化更新 |
| [PROJECT_CONTEXT_GUIDE.md](PROJECT_CONTEXT_GUIDE.md) | 00—08对话分工、最小读取、交接和附件规范 | 当前有效；协作规范 |
| [REFACTOR_MIGRATION_MAP.md](REFACTOR_MIGRATION_MAP.md) | 当前系统分层、代码目录、业务闭环和资产边界 | 当前架构地图；不代表规划模块全部完成 |

## 3. 01—08｜长期领域区域

### 01｜四大正式任务

**领域台账：** [ledgers/01_FORMAL_TASKS.md](ledgers/01_FORMAL_TASKS.md)

| 文档 | 用途 | 当前状态 |
|---|---|---|
| [WORKFLOW_INVENTORY.md](WORKFLOW_INVENTORY.md) | 六个GitHub Actions Workflow的入口、状态、触发和职责 | 当前清单；以核验基线为准 |
| [AFTERNOON_1440_PIPELINE.md](AFTERNOON_1440_PIPELINE.md) | 14:40采集、分析、报告及失败边界 | 当前业务流程 |
| [AUCTION_0925_DATA_CONTRACT.md](AUCTION_0925_DATA_CONTRACT.md) | 09:26竞价最终结果的数据定义、股票池、质量和输出 | 当前数据契约 |
| [AUCTION_0925_STRATEGY_CONTRACT.md](AUCTION_0925_STRATEGY_CONTRACT.md) | 普通涨停与A/B两条次日竞价策略的股票池和判断边界 | 基础判断已实现；买入/风险/评分规则待确认 |

### 02｜数据工程与数据资产

**领域台账：** [ledgers/02_DATA_ENGINEERING.md](ledgers/02_DATA_ENGINEERING.md)

| 文档 | 用途 | 当前状态 |
|---|---|---|
| [market-context-data-design.md](market-context-data-design.md) | 新浪市场板块、概念、成分关系和行情数据底座 | 代码模块存在；正式入口关闭，部分来源能力待真实验收 |
| [data-dictionary/market-context-1530.md](data-dictionary/market-context-1530.md) | 市场板块快照及成分股基准字段、目录和完整性规则 | 当前数据字典；所述行情版本当前未由正式任务采集 |
| [SINA_SECTOR_HISTORY_COLLECTOR.md](SINA_SECTOR_HISTORY_COLLECTOR.md) | 新浪行业/概念历史日线采集器接口及失败策略 | 实验性；真实接口覆盖未验收 |


> 存储资产与Runner治理文档由08区域唯一维护：[CLOUD_STORAGE_AND_RUNNER_POLICY.md](CLOUD_STORAGE_AND_RUNNER_POLICY.md)。02区域仅在数据资产任务需要时引用。

### 03｜分析与评分策略

**领域台账：** [ledgers/03_ANALYSIS_STRATEGY.md](ledgers/03_ANALYSIS_STRATEGY.md)

| 文档 | 用途 | 当前状态 |
|---|---|---|
| [STRATEGY_LAYER_REFACTOR.md](STRATEGY_LAYER_REFACTOR.md) | Analysis、Features、Strategies、Research职责和边界 | 当前分层规范 |
| [analysis/INPUT_CONTRACTS.md](analysis/INPUT_CONTRACTS.md) | 四任务采集层到分析/策略层的输入与时点契约 | 当前输入契约 |

### 04｜报告与邮件

**领域台账：** [ledgers/04_REPORTING_EMAIL.md](ledgers/04_REPORTING_EMAIL.md)

| 文档 | 用途 | 当前状态 |
|---|---|---|
| [REPORTING_LAYER_REFACTOR.md](REPORTING_LAYER_REFACTOR.md) | Reporting、Notifications、Orchestration边界及报告职责 | 当前分层规范 |

### 05｜测试与验收

**领域台账：** [ledgers/05_TEST_ACCEPTANCE.md](ledgers/05_TEST_ACCEPTANCE.md)

本区域以领域台账、`tests/` 和实际Actions Run证据为准，不另设重复的测试方案文档。当前台账记录测试隔离、验收证据和发布门禁。

### 06｜量化研究实验室

**领域台账：** [ledgers/06_QUANT_RESEARCH.md](ledgers/06_QUANT_RESEARCH.md)

| 文档 | 用途 | 当前状态 |
|---|---|---|
| [RESEARCH_LAYER_ARCHITECTURE.md](RESEARCH_LAYER_ARCHITECTURE.md) | 研究层模块职责、目标架构、实施阶段和跨层权限 | 用户批准的设计基线；代码已有多模块实现，完整度/业务验收须分别核实 |
| [STRATEGY_MEMORY.md](STRATEGY_MEMORY.md) | 长期保留的策略案例、观察原则和研究假设 | 研究记忆；不是生产策略规则 |
| [STRATEGY_PERFORMANCE_FEEDBACK.md](STRATEGY_PERFORMANCE_FEEDBACK.md) | 推荐快照、表现跟踪、评估归因、候选比较和人工反馈治理 | 用户批准的设计方向；存在部分实现，端到端闭环未据此宣告完成 |

### 07｜交易系统与风险控制

**领域台账：** [ledgers/07_TRADING_RISK.md](ledgers/07_TRADING_RISK.md)

当前没有独立交易执行技术文档。领域台账明确当前交易执行能力边界；在真实交易功能获批实施前，不创建空白设计文档。

### 08｜研发与系统运维

**领域台账：** [ledgers/08_ENGINEERING_OPS.md](ledgers/08_ENGINEERING_OPS.md)

| 文档 | 用途 | 当前状态 |
|---|---|---|
| [RUNTIME_ENVIRONMENT.md](RUNTIME_ENVIRONMENT.md) | 腾讯云Runner持久化Python环境、依赖和升级规则 | 当前生产环境规范 |
| [CLOUD_STORAGE_AND_RUNNER_POLICY.md](CLOUD_STORAGE_AND_RUNNER_POLICY.md) | 云端存储和Runner资产保护 | 与02区域共用同一权威文档，不复制正文 |
| [WORKFLOW_INVENTORY.md](WORKFLOW_INVENTORY.md) | GitHub Actions清单和触发边界 | 与01区域共用同一权威文档 |

> GitHub Actions清单由01区域唯一维护：[WORKFLOW_INVENTORY.md](WORKFLOW_INVENTORY.md)。08区域在CI/CD或运维任务中按需引用，不重复维护入口清单。

## 4. 专项任务台账

目录：[task-ledgers/](task-ledgers/)

- [task-ledgers/README.md](task-ledgers/README.md)：专项任务台账建立、保留和关闭规则。
- [task-ledgers/TEMPLATE.md](task-ledgers/TEMPLATE.md)：单项任务记录模板。
- `task-ledgers/active/<task-id>.md`：仅在存在实际进行中的任务时创建；没有活动任务时不创建空目录或占位文件。
- 任务关闭后，最终结论写入对应领域台账，删除临时小台账和临时分支；PR、Commit、Actions Run及产物保留审计追溯。未合并、未验收或有阻塞的任务不得提前删除。

## 5. 状态标签定义

- **当前有效 / 当前规范**：描述当前已确认规则或职责；实现仍以当前main为准。
- **当前状态快照**：描述某一核验时点的事实，状态变化时更新。
- **基础已实现 / 规则待确认**：部分判断链路存在，但业务规则未完整确认，不得输出未经确认的交易建议。
- **部分实现 / 正式入口关闭**：代码存在，但未接入正式业务或当前被关闭。
- **实验性 / 待真实验收**：离线测试或接口设计不足以证明真实数据源稳定有效。
- **设计基线 / 设计方向**：经用户认可的目标设计，不等于完整实现、生产启用或实施授权。
- **研究记忆**：案例与假设，仅用于研究，不是生产参数或买卖规则。

## 6. 区域台账索引

- [01 四大正式任务](ledgers/01_FORMAL_TASKS.md)
- [02 数据工程与数据资产](ledgers/02_DATA_ENGINEERING.md)
- [03 分析与评分策略](ledgers/03_ANALYSIS_STRATEGY.md)
- [04 报告与邮件](ledgers/04_REPORTING_EMAIL.md)
- [05 测试与验收](ledgers/05_TEST_ACCEPTANCE.md)
- [06 量化研究实验室](ledgers/06_QUANT_RESEARCH.md)
- [07 交易系统与风险控制](ledgers/07_TRADING_RISK.md)
- [08 研发与系统运维](ledgers/08_ENGINEERING_OPS.md)
- [领域台账读取规则](ledgers/README.md)

---
**维护规则：** 新增、移动、删除文档时必须同步更新本索引；只改文档内容而未改变职责/状态时，不必重复维护多份索引。文档总数及核验基线在下一次文档结构变化时重新统计。
