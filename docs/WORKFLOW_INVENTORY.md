# 当前GitHub Actions工作流清单

最后核验：2026-12-07（北京时间）
仓库：`Mingo-000/ashare-market-scanner`
**唯一正式workflow来源：** `main/.github/workflows/`

> 本文只列出main当前存在的工作流。旧分支workflow清理记录和2026-12-03历史审计快照已归档至 `archive/WORKFLOW_INVENTORY_HISTORY_2026-12-07.md`。GitHub显示workflow为active只代表已启用，不代表正在运行或生产任务已获授权。

## 当前工作流

| 文件 | 触发方式 | 职责 / 备注 |
|---|---|---|
| `_cloud-code-bootstrap.yml` | workflow_call | 可复用云端Bootstrap；固定main，拒绝其他业务代码分支 |
| `auction-analysis.yml` | 手动；工作日09:30 | 竞价采集与分析入口 |
| `cloud-migration.yml` | 手动；仅修改本文件时push | 一次性云端资产迁移；脚本直接定义在main workflow内，未触发 |
| `cloud-migration-resume.yml` | 仅修改本文件时push | 一次性迁移续传；使用固定历史Run ID，未触发，执行前必须重新核对迁移现场 |
| `four-board-1440-collection.yml` | 手动；工作日14:41 | 14:40目标bar采集 |
| `four-board-afternoon-scan.yml` | 手动；工作日14:46 | 14:40策略扫描与报告 |
| `four-board-daily-close-analysis.yml` | 手动；工作日17:10 | 15:30收盘分析与报告 |
| `four-board-daily-close.yml` | 手动；工作日15:30 | 四板块收盘日线采集编排 |
| `main-offline-full-validation.yml` | 仅手动workflow_dispatch | 使用`requirements-test.txt`安装requests/pandas/matplotlib；main离线全量编译及单元测试，不安装AKShare、不运行生产任务 |
| `market-constituents-sina-baseline.yml` | 仅手动 | 新浪板块成分基准采集 |
| `market-constituents-sina-weekly.yml` | 工作日16:00；手动 | 代码内部限制为交易周最后交易日 |
| `market-indices-sina.yml` | 工作日09:26、14:40、15:30；手动 | 市场指数/时点快照 |
| `reporting-layer-tests.yml` | repository_dispatch: reporting-layer-tests | 报告层定向测试入口 |
| `sina-sector-history-backfill.yml` | 仅手动 | 历史板块日线回补 |
| `storage-layer-tests.yml` | 限定路径push | 存储层测试及Runner只读审计 |
| `universe-initialize-cloud.yml` | 仅手动 | 一次性云端股票池初始化 |

## main-only核验

- 当前共16个YAML：1个可复用Bootstrap、15个可调用workflow。
- 13个workflow调用共享Bootstrap，均显式传入 `code_ref: main`。
- 2个云端迁移workflow不调用Bootstrap；它们的脚本直接存放在main的workflow YAML中，不从其他分支下载业务代码。
- Bootstrap在运行时固定请求main分支并校验输入；任何非main `code_ref` 会立即失败。
- 离线全量验证workflow中出现的旧分支名称是静态检查的搜索模式，且该检查排除自身文件；不是业务运行依赖。
- 已有历史核验：非main分支workflow YAML已清理；本轮进一步核验GitHub分支列表仅剩 `main`、`data`、`reports`，无其他分页结果。

## 运行与授权边界

- workflow enabled/active不等于正在运行。
- 手动workflow不因存在而自动执行；不得擅自触发生产采集、扫描、竞价、正式邮件、回测或优化。
- 每次Run必须记录代码SHA、Run ID、Job状态、实际产物和副作用。
- 当前离线全量测试：[Run 47758273672](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47758273672)因AKShare/lxml依赖解析失败而未进入compileall和unittest；workflow已改用独立requirements-test.txt。此前`ashare/reporting/auction.py:99`的Python 3.11语法错误已按用户授权仅调整f-string内引号，不改变Reporting职责、接口或业务行为；等待用户手动重跑完整workflow。

