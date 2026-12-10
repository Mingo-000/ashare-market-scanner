# 项目状态看板

最后更新：2026-12-07（北京时间）
**唯一执行入口：** [docs/MASTER_LEDGER.md](docs/MASTER_LEDGER.md)

## 当前状态

| 工作项 | 状态 | 当前证据 / 下一步 |
|---|---|---|
| main-only代码与workflow | 静态核验完成，动态验收待测 | 正式业务代码和工作流统一从main运行；Bootstrap锁定workflow事件SHA |
| main离线全量测试 | IMPLEMENTED，待新Run | Run #44发现2项失败、15项错误；旧测试入口/接口和一个Reporting重建参数缺陷已修复，需在最新main重新运行 |
| 旧分支清理 | IN_PROGRESS_USER_ACTION_REQUIRED | 2026-12-10复核发现18个旧分支仍存在；需在GitHub网页端删除，保留data/main/reports |
| 台账整合 | IMPLEMENTED | 旧版详细记录已归档，当前文档为精简现行台账 |

## 代码修复基准

`6682ba2f33ccbab6f2c41f20799bbf29b20cff3b`（业务修复；后续测试及台账同步提交已记录在主台账）

## 分支清理结果

目标保留分支为（旧分支尚待删除）：

- `main`：正式业务代码和全部正式业务workflow。
- `data`：权威原始行情数据。
- `reports`：报告和附件归档。

已查询全部分页，没有发现其他分支。未恢复任何旧分支。

## 下一步

从 [Main Offline Full-System Validation](https://github.com/Mingo-000/ashare-market-scanner/actions/workflows/main-offline-full-validation.yml) 选择 `main` 手动触发新Run。当前修复尚未获得云端执行结果；只有完整单元测试全部通过、全仓编译通过、旧分支引用检查通过且清理步骤成功，才能关闭动态验收。

## 说明

- 本页只提供当前状态摘要，详细约束和验收标准以主台账为准。
- 旧版项目状态快照已保存至 `docs/archive/PROJECT_STATUS_HISTORY_2026-12-07.md`。
- workflow显示active只代表已启用，不代表正在执行；本轮未触发正式采集、扫描、竞价、邮件、回测或优化。

## 多对话操作互斥规则

已于2026-12-07写入唯一主台账第10节并立即生效：同一时间，一个工作流只能由一个对话负责操作；一个代码文件只能由一个对话负责修改。其他对话仅可只读审查，交接必须记录目标、main分支最新SHA、Run ID/状态及完成情况，并由原负责人明确释放操作权。负责人不明时暂停写操作。详见 [主台账第10节](docs/MASTER_LEDGER.md)。

