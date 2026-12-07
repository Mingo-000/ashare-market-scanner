# 每日自动化任务状态看板

最后更新：2026-12-07（北京时间）
**执行规则：** [docs/MASTER_LEDGER.md](MASTER_LEDGER.md)
**当前触发器权威清单：** [docs/WORKFLOW_INVENTORY.md](WORKFLOW_INVENTORY.md)

> 本文只保留三类日常业务任务的当前入口和状态，不再复制策略公式、参数历史或workflow历史。详细历史已归档至 `docs/archive/DAILY_AUTOMATION_LEDGER_HISTORY_2026-12-07.md`。

| 快捷编号 | 业务任务 | 当前workflow入口 | 当前说明 |
|---|---|---|---|
| 1 | 集合竞价后采集与策略分析 | `auction-analysis.yml` | main现行入口；正式执行与数据覆盖验收需按单次任务授权和Run证据核对 |
| 2 | 14:40尾盘采集与策略扫描 | `four-board-1440-collection.yml`、`four-board-afternoon-scan.yml` | 采集与扫描分开编排；扫描不得越过采集完整性门禁 |
| 3 | 15:30收盘日线采集与分析报告 | `four-board-daily-close.yml`、`four-board-daily-close-analysis.yml` | 采集与分析/报告分开；按各自workflow的触发时间执行 |

## 当前状态纪律

- 本表是任务索引，不代表任务最近一次成功运行，也不代表所有任务当前已获生产恢复许可。
- 各workflow实际触发器、时间和启用状态以 `docs/WORKFLOW_INVENTORY.md` 和GitHub main文件为准。
- 每次运行必须记录Run链接、代码SHA、输入数据版本、输出目录、覆盖率、邮件状态和异常；未核验产物不得标记完成。
- 任何历史回补、研究回放、参数优化或策略变更均不属于这三条日常任务，必须另行授权。
