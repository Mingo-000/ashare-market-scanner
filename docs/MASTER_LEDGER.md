# 百万计划｜主台账

更新日期：2026-12-12（北京时间）
仓库：Mingo-000/ashare-market-scanner
正式代码基线：main

> 全项目唯一全局规则入口。只保存长期有效规则、架构边界、资产保护和文档索引；不保存开发过程、测试流水、已完成小任务或历史方案。

## 1. 权威来源

1. 用户最新明确确认：需求、业务口径、优先级和操作授权。
2. GitHub当前main：正式代码、配置、依赖、文档和Workflow唯一基线。
3. 专项分支、PR、Commit、Actions Run及产物：开发与验收证据。
4. 本台账和领域台账：当前规则、最终结论与索引，不替代代码或执行证据。
5. 历史PR和Git提交：仅按需追溯，不作为当前执行指令。

## 2. 分支与资产边界

| 位置 | 用途 | 保护规则 |
|---|---|---|
| main | 正式业务代码、配置、依赖、文档和Workflow | 唯一正式来源；变更先分支开发、验收后经用户批准合并 |
| data | GitHub数据分支仅保留采集工具和说明 | GitHub原始数据副本及旧清单已按用户授权清理；用户确认原始数据已上传云端，但云端完整性尚未由本次操作核验 |
| COS / 云端资产库 | 大体量研究与历史归档 | 仅按已确认的资产策略使用；未经明确授权不得清理、迁移、覆盖或改变访问策略 |
| reports | 报告产物归档分支 | 旧正式报告和测试产物目录已清空；后续由当前main重新生成并按manifest/SHA256验收归档 |
| 其他分支 | 单项需求的临时开发、测试和审查 | 不作为正式运行来源；任务关闭后清理 |

00—08是ChatGPT项目的长期职责区，不是GitHub永久代码分支。每项需求只建一个专项分支和一份临时任务台账。

## 3. 当前架构边界

| 层/模块 | 职责 |
|---|---|
| Providers / Collectors | 外部数据适配、采集、标准化、质量校验和保存 |
| Analysis / Features | 读取A层数据，计算指标、特征和市场环境 |
| Strategies / Orchestration | 策略硬条件、候选筛选、评分排序及业务时点任务编排 |
| Research | 数据集、事件研究、回放、回测、评估、优化和实验治理 |
| Reporting | 图表、报告、文件、邮件内容和归档产物 |
| Notifications | 邮件封装、凭据与传输 |
| Orchestration | 任务入口、参数、调用顺序和状态汇总 |
| Storage / Config / Schemas | 数据路径、版本、配置、契约和基础设施 |

完整当前目录和业务链路见`docs/REFACTOR_MIGRATION_MAP.md`。

长期方向：建设由AI研发团队、AI量化研究中心和完整量化交易平台组成的协同体系；研究成果必须经过验证和人工批准后才能进入正式策略或交易链路。

## 4. 开发、测试与运行规则

1. 开始任务前核对main最新HEAD、相关文件、分支、PR和Actions状态。
2. 所有代码、配置、Workflow和正式文档修改先在独立临时分支完成；不得未经分支开发直接修改main。
3. 分支基于明确main基线；合并前重新审查差异、数据兼容性、生产影响和回滚方式。
4. 测试使用隔离数据路径、收件人和归档目标；测试范围只覆盖本次变更和明确要求。
5. 未经用户明确授权，不触发正式采集、正式邮件、历史回补、回测、参数发布、正式归档、数据迁移或云端清理；不擅自修改schedule、外部cron/systemd、Runner服务或凭据。
6. 单只股票最多读取2次；两次仍失败即标记FAIL，不增加停牌等特殊状态分支。
7. 业务日期和时间统一使用北京时间（UTC+8）。
8. 不把代码提交、Workflow绿色、Run创建、Runner启动或SMTP接受单独视为完整业务验收；结论对应实际SHA、Run/Attempt和产物。
9. 分支验收通过后，完整审查diff；只有用户明确批准后才合并main。
10. 合并后核对main实际变化；只将最终有效结论写入对应领域台账。
11. 同一Workflow或代码文件同一时间只能由一个对话负责写入；其他对话只读审查。
12. 不改变用户确认的业务硬条件、数据口径、任务时点和分层职责。

## 5. 任务与台账生命周期

状态：NEW → DEV → TEST → MERGED → CLOSED。

- NEW：确认目标、非目标、负责人、基线、验收标准和授权范围。
- DEV：建立专项分支和临时任务台账，只实施本任务。
- TEST：在隔离环境记录真实SHA、Run/Attempt、产物和结果；未执行的测试明确标注。
- MERGED：测试/审查完成并经用户批准后合并main。
- CLOSED：最终结论进入对应领域台账，删除临时台账和已完成分支；PR/Commit/Run保留作追溯。
- 未合并、未通过验收或仍有阻塞的任务不得提前清理。

## 6. 文档分层与索引

| 层级 | 权威位置 | 内容 |
|---|---|---|
| 全局规则 | 本文件 | 全局治理和资产保护 |
| 当前状态 | PROJECT_CURRENT_STATE.md | 当前业务状态和重要未解决事项 |
| 当前架构 | REFACTOR_MIGRATION_MAP.md | 当前目录、分层和业务闭环 |
| 对话协作 | PROJECT_CONTEXT_GUIDE.md | 00—08职责、最小读取和交接 |
| Workflow | WORKFLOW_INVENTORY.md | 正式入口和触发状态 |
| 长期领域台账 | ledgers/01—08 | 当前规则、重要阻塞和最终合并结论 |
| 技术契约 | 各领域专项文件 | 稳定字段、公式、路径和接口规则 |
| 临时任务台账 | task-ledgers/active/ | 单项任务执行期间的过程记录 |

同一事实只设一个权威正文，其余文档使用链接索引。已完成迁移的过程说明、一次性测试、旧审计快照和重复历史台账不进入当前文档体系。

## 7. 长期领域台账索引

| 区域 | 领域台账 | 稳定技术文档 |
|---|---|---|
| 01 四大正式任务 | ledgers/01_FORMAL_TASKS.md | WORKFLOW_INVENTORY.md、AFTERNOON_1440_PIPELINE.md、AUCTION_0925_DATA_CONTRACT.md、AUCTION_0925_STRATEGY_CONTRACT.md |
| 02 数据工程与数据资产 | ledgers/02_DATA_ENGINEERING.md | market-context-data-design.md、data-dictionary/、SINA_SECTOR_HISTORY_COLLECTOR.md、CLOUD_STORAGE_AND_RUNNER_POLICY.md |
| 03 分析与评分策略 | ledgers/03_ANALYSIS_STRATEGY.md | STRATEGY_LAYER_REFACTOR.md、analysis/INPUT_CONTRACTS.md、AUCTION_0925_STRATEGY_CONTRACT.md |
| 04 报告与邮件 | ledgers/04_REPORTING_EMAIL.md | REPORTING_LAYER_REFACTOR.md及ashare/reporting/ |
| 05 测试与验收 | ledgers/05_TEST_ACCEPTANCE.md | tests/与当前验证Workflow |
| 06 量化研究 | ledgers/06_QUANT_RESEARCH.md | STRATEGY_MEMORY.md、RESEARCH_LAYER_ARCHITECTURE.md、STRATEGY_PERFORMANCE_FEEDBACK.md |
| 07 交易与风险 | ledgers/07_TRADING_RISK.md | 后续按实际功能建立正式契约 |
| 08 研发与运维 | ledgers/08_ENGINEERING_OPS.md | RUNTIME_ENVIRONMENT.md、CODE_SNAPSHOT_GIT_METADATA_OPTIMIZATION.md、CLOUD_STORAGE_AND_RUNNER_POLICY.md |

对话分工见`PROJECT_CONTEXT_GUIDE.md`；当前状态见`PROJECT_CURRENT_STATE.md`；任务小台账规则见`task-ledgers/README.md`。
