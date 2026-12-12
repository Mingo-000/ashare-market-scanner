# 长期领域台账与读取规则

本目录保存00总控下01—08八个长期工作区域的正式领域台账。完整文档目录、各文档用途和状态统一见[`docs/README.md`](../README.md)。

## 读取规则

1. **所有区域都必须遵守全局规范**：开始任何工作，先读取`docs/MASTER_LEDGER.md`。它是所有区域共用的开发纪律、分支规则、测试验收、资产保护和授权边界。
2. **再读取当前状态**：按任务需要读取`docs/PROJECT_CURRENT_STATE.md`，不要把旧聊天记录当作当前状态。
3. **每个区域只读取自己的领域台账**：再读取本区域对应的`01—08_*.md`，不要求每次把八份台账全部读一遍。
4. **按需读取技术文档**：从本区域台账进入相关契约、架构、字段字典或Workflow文档；不相关的技术文档不必读取。
5. **跨区域任务按影响范围扩展**：例如数据源变更影响分析和报告时，再读取02、03、04对应台账；不因单一区域任务加载全部项目历史。
6. **00总控**：读取主台账、项目当前状态和本次涉及的领域台账；负责跨区域协调，不替代各区域维护领域规则。

## 维护原则

- 每个区域只维护自己职责内的当前有效规则、重要未解决事项和已合并任务的最终结论。
- 开发过程、逐次测试日志、临时数据和已解决小问题不得写入领域台账。
- 每个具体需求先使用`docs/task-ledgers/active/<task-id>.md`临时小台账；`active/`只在有活动任务时建立。经用户批准合并后，只将最终结论转入本目录对应领域台账。
- 领域台账不复制专项技术文档正文，只记录结论、适用范围和技术文档链接。
- 只有全局规则、全局架构边界或跨区域治理变化才更新`docs/MASTER_LEDGER.md`。
- 只有当前优先级、活动任务或重要阻塞变化才更新`docs/PROJECT_CURRENT_STATE.md`。
- 任务关闭后删除临时小台账，不建立长期过程归档目录；历史通过Git提交、PR、Actions Run和产物追溯。
- 历史过程不作为当前指令。

## 区域索引

| 区域 | 台账 |
|---|---|
| 01 四大正式任务 | [01_FORMAL_TASKS.md](01_FORMAL_TASKS.md) |
| 02 数据工程与数据资产 | [02_DATA_ENGINEERING.md](02_DATA_ENGINEERING.md) |
| 03 分析与评分策略 | [03_ANALYSIS_STRATEGY.md](03_ANALYSIS_STRATEGY.md) |
| 04 报告与邮件系统 | [04_REPORTING_EMAIL.md](04_REPORTING_EMAIL.md) |
| 05 测试与验收 | [05_TEST_ACCEPTANCE.md](05_TEST_ACCEPTANCE.md) |
| 06 量化研究实验室 | [06_QUANT_RESEARCH.md](06_QUANT_RESEARCH.md) |
| 07 交易系统与风险控制 | [07_TRADING_RISK.md](07_TRADING_RISK.md) |
| 08 研发与系统运维 | [08_ENGINEERING_OPS.md](08_ENGINEERING_OPS.md) |
