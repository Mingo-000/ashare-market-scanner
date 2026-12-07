# 项目状态看板

最后更新：2026-12-07（北京时间）
**唯一执行入口：** [docs/MASTER_LEDGER.md](docs/MASTER_LEDGER.md)

## 当前状态

| 工作项 | 状态 | 当前证据 / 下一步 |
|---|---|---|
| main-only代码与workflow | 静态核验完成，动态验收待测试 | main共16个workflow；14个通过Bootstrap固定使用main，2个迁移workflow为main内自包含脚本 |
| main离线全量测试 | BLOCKED，待重跑 | [Run 47758273672](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47758273672)在依赖安装阶段失败；已改为独立requirements-test.txt，需从[测试工作流入口](https://github.com/Mingo-000/ashare-market-scanner/actions/workflows/main-offline-full-validation.yml)重新手动触发 |
| 旧分支清理 | WAITING_FOR_USER_ACTION | 用户在[Branches页面](https://github.com/Mingo-000/ashare-market-scanner/branches)删除25个旧分支，保留main/data/reports |
| 台账整合 | IMPLEMENTED，待最终复核 | 旧版详细记录已归档，当前文档改为精简看板 |

## 用户需要手动完成

在[GitHub Branches页面](https://github.com/Mingo-000/ashare-market-scanner/branches)删除除以下三个分支外的其他分支：

- 保留：`main`、`data`、`reports`
- 删除：`analysis`、`cleanup/remove-one-off-tests`、`dev/phase-gated-afternoon-1440`、`develop`、`diagnostic/cloud-connectivity`、`fix`、`integrate/four-board-universe-to-main`、`ops/cloud-runtime-architecture`、`refactor/ashare-business-system`、`refactor/cloud-first-storage`、`refactor/quant-research-architecture`、`report`、`run/afternoon-1440-speed-test`、`run/2026-12-02-four-board-1445`、`runner/cloud-smoke-test`、`strategy-dev`、`task/afternoon-1440-strategy`、`task/auction-pool-limit-price-rounding`、`task/backfill-20261203-cloud-once`、`task/backfill-20261204-cloud-once`、`task/backfill-daily-20261203`、`task/board-membership-20261202`、`task/four-board-universe-refresh`、`task/run-star-daily-20261203`、`test`。

删除后通知助手复核；在复核前不标记完成。

## 说明

- 本页只提供当前状态摘要，详细约束和验收标准以主台账为准。
- 旧版项目状态快照已保存至 `docs/archive/PROJECT_STATUS_HISTORY_2026-12-07.md`。
- GitHub Actions workflow显示active表示已启用，不表示正在执行；任何生产任务仍需遵守主台账的单独授权要求。
