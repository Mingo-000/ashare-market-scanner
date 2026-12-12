# 长期领域台账

本目录保存00总控下01—08八个长期工作区域的正式领域台账。每个区域按需只读本文件、全局主台账和本区域台账；跨区域事项再读取相关领域台账。

## 维护原则
- 每个区域只维护自己职责内的当前有效规则、重要未解决事项和已合并任务的最终结论。
- 开发过程、逐次测试日志、临时数据和已解决小问题不得写入领域台账。
- 每个具体需求先使用docs/task-ledgers/active/<task-id>.md临时小台账；经用户批准合并后，只将最终结论转入本目录对应领域台账。
- 领域台账不复制专项技术文档的正文，只记录结论、适用范围、合并SHA/PR和技术文档链接。
- 只有全局规则、全局架构边界或跨区域治理变化才更新docs/MASTER_LEDGER.md。
- 只有当前优先级、活动任务或重要阻塞变化才更新docs/PROJECT_CURRENT_STATE.md。
- 历史过程通过Git提交、PR、Actions Run和历史快照追溯。

## 区域索引
| 区域 | 台账 |
|---|---|
| 01 四大正式任务 | 01_FORMAL_TASKS.md |
| 02 数据工程与数据资产 | 02_DATA_ENGINEERING.md |
| 03 分析与评分策略 | 03_ANALYSIS_STRATEGY.md |
| 04 报告与邮件系统 | 04_REPORTING_EMAIL.md |
| 05 测试与验收 | 05_TEST_ACCEPTANCE.md |
| 06 量化研究实验室 | 06_QUANT_RESEARCH.md |
| 07 交易系统与风险控制 | 07_TRADING_RISK.md |
| 08 研发与系统运维 | 08_ENGINEERING_OPS.md |