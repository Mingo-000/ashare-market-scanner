# 当前GitHub Actions工作流清单

最后核验：2026-12-07（北京时间）
仓库：`Mingo-000/ashare-market-scanner`
**唯一正式workflow来源：** `main/.github/workflows/`

> 本文只列出main当前存在的工作流。旧分支workflow清理记录和2026-12-03历史审计快照已归档至 `archive/WORKFLOW_INVENTORY_HISTORY_2026-12-07.md`。GitHub显示workflow为active只代表已启用，不代表正在运行或生产任务已获授权。

## 当前工作流

| 文件 | 触发方式 | 职责 / 备注 |
|---|---|---|
| `_cloud-code-bootstrap.yml` | workflow_call | 可复用云端Bootstrap；固定main，拒绝其他业务代码分支 |
| `cloud-python-runtime.yml` | 仅手动workflow_dispatch | 一次性创建/验证云端常备Python 3.11环境；验证两个Runner，不触发业务采集或邮件 |
| `auction-analysis.yml` | 手动；工作日09:30 | 竞价采集与分析入口 |
| `cloud-migration.yml` | 手动；仅修改本文件时push | 一次性云端资产迁移；脚本直接定义在main workflow内，未触发 |
| `cloud-migration-resume.yml` | 仅修改本文件时push | 一次性迁移续传；使用固定历史Run ID，未触发，执行前必须重新核对迁移现场 |
| `four-board-1440-collection.yml` | 仅手动；与14:40主流程共享互斥组 | 单独诊断/补采，不是正式定时入口 |
| `four-board-afternoon-scan.yml` | 工作日14:40；手动 | 依次采集市场环境、四板块14:35–14:40 K线，再分析、评分、报告、质量门禁、邮件与归档 |
| `four-board-daily-close-analysis.yml` | 手动；工作日17:10 | 15:30收盘分析与报告 |
| `four-board-daily-close.yml` | 手动；工作日15:30 | 四板块收盘日线采集编排 |
| `four-board-1440-e2e-simulation.yml` | 专用触发文件push；手动 | 模拟14:40端到端测试；不发送邮件，测试归档到reports/test/ |
| `main-offline-full-validation.yml` | 仅手动workflow_dispatch | 使用云端常备Python 3.11环境；main离线全量编译及单元测试，不运行生产任务 |
| `market-constituents-sina-baseline.yml` | 仅手动 | 新浪板块成分基准采集 |
| `market-constituents-sina-weekly.yml` | 工作日16:00；手动 | 代码内部限制为交易周最后交易日 |
| `market-indices-sina.yml` | 工作日09:26、15:30；手动 | 市场指数/时点快照；14:40由主流程顺序采集 |
| `reporting-layer-tests.yml` | workflow_dispatch；报告层代码/测试路径push；repository_dispatch: reporting-layer-tests | 报告层定向测试、隔离reports归档及SHA256回读验证 |
| `reporting-smtp-delivery-test.yml` | 仅手动workflow_dispatch；confirm_send默认no，选择yes才发送一封测试邮件 | 独立SMTP投递测试，不运行生产报告任务 |
| `sina-sector-history-backfill.yml` | 仅手动 | 历史板块日线回补 |
| `storage-layer-tests.yml` | 限定路径push | 存储层测试及Runner只读审计 |
| `universe-initialize-cloud.yml` | 仅手动 | 一次性云端股票池初始化 |

## main-only核验

- 当前共19个YAML：1个可复用Bootstrap、18个可调用workflow。
- 16个workflow调用共享Bootstrap，均显式传入 `code_ref: main`。
- 2个云端迁移workflow不调用Bootstrap；它们的脚本直接存放在main的workflow YAML中，不从其他分支下载业务代码。
- Bootstrap固定业务代码来源为main，拒绝非main `code_ref`；同时校验调用workflow的触发ref必须是`refs/heads/main`，并按本次事件的`github.sha`取代码快照，避免运行中main前进造成SHA漂移。
- 离线全量验证workflow中出现的旧分支名称是静态检查的搜索模式，且该检查排除自身文件；不是业务运行依赖。
- 已有历史核验：非main分支workflow YAML已清理；本轮进一步核验GitHub分支列表仅剩 `main`、`data`、`reports`，无其他分页结果。

## 运行与授权边界

- workflow enabled/active不等于正在运行。
- 手动workflow不因存在而自动执行；不得擅自触发生产采集、扫描、竞价、正式邮件、回测或优化。
- 每次Run必须记录代码SHA、Run ID、Job状态、实际产物和副作用。
- Main Offline Full-System Validation Run #47（47763850224）在执行SHA d9988043b7c2947c7a4e45094da12ae78df04218上289/289项测试通过，compileall、main-only审计和清理步骤通过；Bootstrap实际下载SHA与事件SHA一致。Run #47之后的Reporting归档路径修复已由独立报告层Run 47774699744针对性覆盖（10/10通过）；完整289项全量测试尚未在该后续代码SHA重新运行。详情见MASTER_LEDGER.md第11节。



## 报告层验收更新（2026-12-07，北京时间）

- reporting-layer-tests.yml 已具备workflow_dispatch、限定路径push和既有repository_dispatch三种入口；Run 47774699744最终SUCCESS，10/10定向单测通过，compileall通过。
- 同一Run已真实写入reports分支 test/reporting-test-47774699744/，回读Manifest与report.md，核对内容commit、回执commit和产物SHA256一致；详情见REPORTING_LAYER_REFACTOR.md第11节及reports分支docs/REPORT_ARCHIVE.md。
- reporting-smtp-delivery-test.yml仅手动运行，confirm_send默认no；尚未获准发送真实测试邮件，不会自动发送。


- 后续Manifest语义补强提交：lifecycle.py将质量通过的report_type=test顶层状态改为TEST；对应单元测试和工作流远端断言已提交。Run 47775871160仍在Bootstrap阶段，Run 47775909602等待执行；该补强尚未验收，详见MASTER_LEDGER.md第12节。


## 云端常备Python环境（2026-12-07）

- 统一运行时依赖清单：`requirements-cloud.txt`；包含requests、pandas、akshare、baostock、matplotlib。
- 常备环境固定位置：`/var/lib/ashare-cloud-assets/runtime/python/py311-cloud-v1`。
- 业务workflow统一调用`scripts/activate_cloud_python.sh`，不再运行`actions/setup-python`或临时`pip install`。
- 唯一例外：`cloud-python-runtime.yml`是手动环境维护workflow，保留`actions/setup-python@v5`用于首次建立虚拟环境；之后普通业务运行不再初始化Python。
- `_cloud-code-bootstrap.yml`继续使用云端系统自带的`python3`下载不可变代码快照，不依赖业务虚拟环境。
- 当前为代码已提交、云端安装待执行状态；首次安装与双Runner验证完成前，不得将常备环境标记为已验收。
