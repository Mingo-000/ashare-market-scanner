# 专项任务台账｜20261211-ledger-governance

- 任务ID：20261211-ledger-governance
- 负责区域：00｜项目总控与当前状态
- 状态：TEST
- 开始时间：2026-12-11（北京时间）
- main基线SHA：9462eab047c658b4b9533db49fc3db01710011c8
- 开发分支：docs/ledger-governance-20261211
- 范围：仅项目文档、台账和上下文治理。

## 1. 目标

重整仓库台账体系，清除主台账中的过程性历史堆积；建立00—08长期职责分区、八个领域台账、当前状态快照及单项任务临时台账生命周期。

## 2. 非目标

不修改业务代码、正式Workflow、生产配置、调度、Runner、云端资产、权威数据、reports归档或凭据；不合并任何其他未审查PR；不删除data/reports分支或历史业务资产。

## 3. 验收标准
- 主台账只保留全局规则、架构边界、保护要求和文档索引。
- 历史过程记录完整保留在历史快照，不在当前主台账继续显示。
- 00—08职责与用户最终确认的区域顺序一致。
- 每个长期区域有唯一领域台账。
- 单项开发/测试有独立临时分支和小台账；合并后只将最终结论写入对应领域台账，再清理临时台账。
- 根目录过期状态页不再作为第二个状态入口。
- 文档索引、链接和变更范围经检查。
- 仅提交PR，不未经用户批准合并main。

## 4. 当前基线核验
- main HEAD：9462eab047c658b4b9533db49fc3db01710011c8。
- 原docs/MASTER_LEDGER.md：1168行；含大量已完成小任务和历史执行过程。
- 根目录PROJECT_STATUS.md：最后更新日期为2026-12-07，状态已过期。
- PR #38仍开放；其声明范围与实际43文件差异不一致，本任务不复用或合并该PR。

## 5. 执行与验收记录
- PR #42（Draft）：https://github.com/Mingo-000/ashare-market-scanner/pull/42。
- PR base SHA：9462eab047c658b4b9533db49fc3db01710011c8；PR head以GitHub PR #42当前页面为准。
- PR当前状态：OPEN，GitHub复核mergeable=true / clean；尚未合并，等待用户审查和批准。
- 变更范围复核：18个文件，全部为Markdown；无业务代码、Workflow、配置或资产改动。
- 归档逐字一致性检查通过；专项文档路径引用检查未发现缺失。
- 本轮未运行Python测试或触发Actions；文档改造采用静态核验。

## 6. 第一轮静态核验结果
- 本分支相对基线共18个文件变更，全部为Markdown文档；未修改Python业务代码、Workflow、配置或数据资产。
- 原主台账1168行，新主台账116行。
- 原主台账已逐字保存在docs/archive/MASTER_LEDGER_HISTORY_2026-12-11.md；归档内容与main原文件逐字匹配。
- 八个长期领域台账、上下文规范、当前状态快照、临时任务台账说明和模板均已建立。
- 已按当前main核验并更新docs/WORKFLOW_INVENTORY.md：四个正式Workflow均为手动触发、无GitHub schedule；collect_market输入仍在且默认true，与用户目标不一致，已登记至01领域台账。
- 已核验feat/manual-only-market-off-email-preview-20261211虽含移除collect_market选项的改动，但其21文件差异混有邮件预览/Reporting任务，25 ahead / 2 behind；不直接合并。
- main HEAD复核仍为9462eab047c658b4b9533db49fc3db01710011c8，未发生变化。
- 文档改造不需要运行Python业务测试或触发Actions；未触发任何业务Workflow。
- 当前分支HEAD以GitHub PR #42当前页面为准。
- 状态：静态范围核验通过，待PR审查；尚未合并。


## 7. 项目名称统一
- 按用户要求，台账和项目管理文档中的旧项目名称已统一改为“百万计划”。
- 本轮在主台账、项目上下文规范、项目当前状态三份文件中发现并替换名称引用；并检查README、项目历史、重构计划及既有历史归档，未发现该旧名称引用。
- 本次仅统一项目名称，不删除系统架构、策略研发、数据工程等仍然有效的项目内容。
