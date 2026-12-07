# 项目状态看板

最后更新：2026-12-07（北京时间）
**唯一执行入口：** [docs/MASTER_LEDGER.md](docs/MASTER_LEDGER.md)

## 当前状态

| 工作项 | 状态 | 当前证据 / 下一步 |
|---|---|---|
| main-only代码与workflow | 静态核验完成，动态验收待测试 | main共16个workflow；13个通过Bootstrap固定使用main，2个迁移workflow为main内自包含脚本 |
| main离线全量测试 | BLOCKED，待重跑 | [Run 47758273672](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47758273672)在依赖安装阶段失败；已改为独立requirements-test.txt，需从[测试工作流入口](https://github.com/Mingo-000/ashare-market-scanner/actions/workflows/main-offline-full-validation.yml)重新手动触发 |
| 旧分支清理 | VERIFIED_EXECUTION | 已复核GitHub全部分支，仅剩data、main、reports；第二页无其他分支 |
| 台账整合 | IMPLEMENTED，待最终复核 | 旧版详细记录已归档，当前文档改为精简看板 |

## 分支清理结果

已完成用户手动删除并经助手复核。当前GitHub分支列表仅有：

- `main`：正式业务代码和workflow。
- `data`：权威原始行情数据。
- `reports`：报告和附件归档。

已查询全部分页，第二页为空；没有发现其他分支。

## 说明

- 本页只提供当前状态摘要，详细约束和验收标准以主台账为准。
- 旧版项目状态快照已保存至 `docs/archive/PROJECT_STATUS_HISTORY_2026-12-07.md`。
- GitHub Actions workflow显示active表示已启用，不表示正在执行；任何生产任务仍需遵守主台账的单独授权要求。
