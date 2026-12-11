# 不亏钱｜项目当前状态

更新时间：2026-12-11 16:41（北京时间）
仓库：Mingo-000/ashare-market-scanner
正式分支：main

> 本文件是当前状态快照，不是历史日志。开始实际开发前必须重新核验main、PR、分支和Run。

## 1. 当前正式代码基线
- 本次只读核验的main HEAD：9462eab047c658b4b9533db49fc3db01710011c8。
- 核验时间：2026-12-11（北京时间）。
- main为唯一正式业务代码、配置和Workflow来源；data为权威数据资产分支；reports为报告归档分支。
- 四个正式任务入口分别为09:26、09:45、14:40、15:30；具体参数、开关和触发状态以当前main的Workflow文件及docs/WORKFLOW_INVENTORY.md为准。

## 2. 当前台账治理专项
- 任务ID：20261211-ledger-governance。
- 状态：TEST；第一轮静态范围核验通过，待PR审查。
- 开发分支：docs/ledger-governance-20261211。
- 开发基线：9462eab047c658b4b9533db49fc3db01710011c8。
- 目标：压缩主台账、建立00—08长期分工、建立八个领域台账、规范单项任务分支与临时台账生命周期。
- 本轮只改项目文档和台账治理文件；不改业务代码、Workflow、生产配置、云端资产或数据。
- 尚未合并main；合并必须经用户明确批准。

## 3. 当前台账治理PR
- [PR #42：docs: reorganize project ledgers and task workflow](https://github.com/Mingo-000/ashare-market-scanner/pull/42)：Draft / OPEN；GitHub复核mergeable=true / clean；等待用户审查和批准，未合并。
- 开发分支：docs/ledger-governance-20261211。

## 4. 与台账治理有关的既有PR
| PR | 当前核验状态 | 处理原则 |
|---|---|---|
| [#38 专项任务台账生命周期](https://github.com/Mingo-000/ashare-market-scanner/pull/38) | OPEN；分支docs/task-ledger-lifecycle-20261211；PR说明称仅改一份文档，但按PR声明基线比较实际涉及43个文件，包含Workflow、Reporting、测试及大量文档变更 | 不直接合并；只提取可确认的台账规则，重新基于当前main实施 |
| [#37 项目上下文治理](https://github.com/Mingo-000/ashare-market-scanner/pull/37) | 已合并，合并SHA 9c2d048cf0633acfb3b6e5b059a73d721ba3c8a4 | 作为历史变更追溯；当前文件仍以最新main树为准 |

其他业务PR不属于本轮台账治理范围，不在本专项中修改或合并。

## 5. 当前正式任务的重要待办\n- 当前main四个正式Workflow均只有workflow_dispatch，没有GitHub Actions schedule；外部cron/systemd尚未核验。\n- 当前main四个Workflow的collect_market输入仍存在且默认true，与用户确认的移除选项/默认关闭目标不一致。\n- 分支feat/manual-only-market-off-email-preview-20261211含有移除collect_market输入的修改，但相对main为25 ahead / 2 behind，21个文件变更并混有邮件预览和Reporting模板；不得直接合并，需拆分任务。\n- 详细状态见docs/WORKFLOW_INVENTORY.md及docs/ledgers/01_FORMAL_TASKS.md。\n\n## 6. 台账治理前的核验发现
- 当前docs/MASTER_LEDGER.md有1168行，包含全局规则、当前状态、历史Run、已完成任务和多轮追加记录。
- 仓库已有docs/archive/MASTER_LEDGER_HISTORY_2026-12-07.md历史快照，但12月7日之后的大量过程记录仍留在当前主台账。
- 根目录PROJECT_STATUS.md仍显示12月7日状态，存在过期信息。
- 仓库已有多个台账治理分支；本轮不复用旧基线分支，已从最新main创建独立治理分支。
- 专项技术文档继续作为各领域的技术依据；领域台账只记录本区域当前有效结论和合并后的最终更新，不复制技术正文。

## 7. 当前阻塞与下一步
1. 完成本分支的主台账精简、领域台账结构、上下文规范、状态快照及任务小台账规则。
2. 检查链接、文件索引、八个区域职责、旧记录归档和变更范围。
3. 形成PR供用户审查；未经用户明确批准不合并main。
4. 合并后只把最终治理结论写入全局主台账；清理本任务小台账和临时分支。