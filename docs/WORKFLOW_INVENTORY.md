# 当前GitHub Actions工作流清单

最后核验：2026-12-09（北京时间）
仓库：`Mingo-000/ashare-market-scanner`
**唯一正式workflow来源：** `main/.github/workflows/`

> 本文只列出main当前存在的工作流。旧分支workflow清理记录和2026-12-03历史审计快照已归档至 `archive/WORKFLOW_INVENTORY_HISTORY_2026-12-07.md`。GitHub显示workflow为active只代表已启用，不代表正在运行或生产任务已获授权。

## 当前工作流

| 文件 | 触发方式 | 职责 / 备注 |
|---|---|---|
| `_cloud-code-bootstrap.yml` | workflow_call | 可复用云端Bootstrap；固定main，拒绝其他业务代码分支 |
| `cloud-python-runtime.yml` | 仅手动workflow_dispatch | 一次性分别创建/验证两个Runner的Python 3.11环境，并执行main离线全量回归；不触发业务采集或邮件 |
| `auction-analysis.yml` | 仅手动（生产调度暂停） | 09:26竞价采集→分析→质量门禁→邮件→归档的顺序入口；不再配置09:30 Cron |
| `cloud-migration.yml` | 手动；仅修改本文件时push | 一次性云端资产迁移；脚本直接定义在main workflow内，未触发 |
| `cloud-migration-resume.yml` | 仅修改本文件时push | 一次性迁移续传；使用固定历史Run ID，未触发，执行前必须重新核对迁移现场 |
| `four-board-1440-collection.yml` | 仅手动；与14:40主流程共享互斥组 | 单独诊断/补采，不是正式定时入口 |
| `four-board-afternoon-scan.yml` | 仅手动（生产调度暂停） | 市场环境采集与四板块K线采集；TARGET_TIME只在K线采集步骤配置。分析/策略/报告/归档读取采集Manifest，不绑定固定时间，报告类型为通用intraday；输入完整且报告质量通过才允许邮件/归档 |
| `four-board-daily-close-analysis.yml` | 仅手动 | 15:30收盘分析的人工恢复入口；不再配置17:10 Cron |
| `four-board-daily-close.yml` | 仅手动（生产调度暂停） | 统一入口先规范化北京时间交易日期；市场环境与四板块日线采集前分别执行编译/定向测试门禁；历史日期跳过股票池刷新并复用现有canonical股票池，四板块日线默认使用3个独立BaoStock进程并发采集（每个进程独立会话）；单只股票最多读取2次，两次仍读不到即记FAIL并输出失败代码CSV，允许其他有效股票继续处理；历史刷新Job跳过时，下游涨停池/收盘分析显式校验直接依赖成功后继续，随后报告、邮件及归档 |
| `four-board-1440-e2e-simulation.yml` | 专用触发文件push；手动 | 可选ALL/SH/SZ/CY/STAR真实数据E2E；强制禁发邮件（NOT_SENT_SIMULATION），保留reports/test/隔离归档 |
| `four-board-1045-e2e-simulation.yml` | 仅手动workflow_dispatch；独立隔离 | 完整复制盘中端到端链路；10:45只在采集步骤定义目标K线，分析/策略/报告读取采集Manifest，不绑定固定时间或版本；独立run-scoped数据/结果目录，测试归档到reports/test/；运行时沿用原SMTP收件配置。 |
| `historical-three-timepoint-preflight.yml` | 仅手动workflow_dispatch | 只读核查指定历史日期09:26、14:40、15:30输入数据可用性；不写文件、不采集、不分析、不发送邮件、不归档 |
| `historical-auction-pool-rebuild.yml` | 仅手动workflow_dispatch | 从已持久化的指定日期四板块日线中生成该日主板收盘涨停池；只写对应`auction_daily/<date>_pool.csv`，不重新采集、不分析、不发送邮件、不归档 |
| `main-offline-full-validation.yml` | 仅手动workflow_dispatch | 使用云端常备Python 3.11环境；main离线全量编译及单元测试，不运行生产任务 |
| `market-constituents-sina-baseline.yml` | 仅手动 | 新浪板块成分基准采集 |
| `market-constituents-sina-weekly.yml` | 工作日16:00；手动 | 代码内部限制为交易周最后交易日 |
| `market-indices-sina.yml` | 仅手动 | 市场指数/时点快照诊断入口；正式09:26/14:40/15:30市场数据由各自业务主流程采集，避免重复触发 |
| `reporting-layer-tests.yml` | workflow_dispatch；报告/通知/14:40/09:26/15:30相关代码及测试路径push；repository_dispatch: reporting-layer-tests | 报告层测试、竞价/收盘编排回归、隔离reports归档及SHA256回读验证 |
| `reporting-smtp-delivery-test.yml` | 仅手动workflow_dispatch | 独立SMTP投递测试；运行时发送一封测试邮件，不运行生产报告任务 |
| `sina-sector-history-backfill.yml` | 仅手动 | 历史板块日线回补 |
| `storage-layer-tests.yml` | 限定路径push | 存储层测试及Runner只读审计 |
| `universe-initialize-cloud.yml` | 仅手动 | 一次性云端股票池初始化 |

## 三条主业务链路调度状态（2026-12-08）

- 09:26、14:40、15:30生产Cron当前均保持暂停；本轮只整理手动入口及其业务依赖，不提前恢复生产定时。
- 09:26：`auction-analysis.yml` 内按 collect→analyze 顺序执行；市场快照由竞价采集任务统一完成，`market-indices-sina.yml` 不再重复定时采集。
- 14:40：`four-board-afternoon-scan.yml` 为唯一业务入口；市场环境或四板块K线不完整时，分析可保留诊断结果，但正式邮件和归档必须被输入质量门禁阻断。
- 15:30：`four-board-daily-close.yml` 当日运行先执行`universe-refresh`，刷新canonical股票池后再启动四板块日线采集；显式指定历史日期时跳过刷新、复用现有股票池。市场环境、四板块日线和涨停池完成后，立即运行收盘分析；`four-board-daily-close-analysis.yml` 仅保留人工恢复入口，不再独立定时。
- 周期性16:00成分股快照任务不属于上述三个主业务闭环，本轮未调整。
- 生产Cron恢复前，必须完成最新main SHA的编译、全量单测、工作流静态校验，以及三个时点的隔离端到端模拟；不得把手动入口存在视为生产验收通过。

## main-only核验

- 当前共21个YAML：1个可复用Bootstrap、20个可调用workflow。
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
| `reporting-smtp-delivery-test.yml` | 仅手动workflow_dispatch | 独立SMTP投递测试；运行时发送一封测试邮件，不运行生产报告任务 |


- 后续Manifest语义补强提交：lifecycle.py将质量通过的report_type=test顶层状态改为TEST；对应单元测试和工作流远端断言已提交。Run 47775871160仍在Bootstrap阶段，Run 47775909602等待执行；该补强尚未验收，详见MASTER_LEDGER.md第12节。


## 云端常备Python环境（2026-12-07，北京时间）

- 统一运行时依赖清单：`requirements-cloud.txt`；包含requests、pandas、akshare、baostock、matplotlib。
- 两个Runner分别使用独立的Python 3.11虚拟环境，避免跨Runner共用解释器及动态库：
  - `tencent-cloud-runner`：`/var/lib/ashare-cloud-assets/runtime/python/tencent-cloud-runner/py311-cloud-v1`
  - `tencent-cloud-runner-2`：`/var/lib/ashare-cloud-assets/runtime/python/tencent-cloud-runner-2/py311-cloud-v1`
- `scripts/activate_cloud_python.sh`根据`RUNNER_NAME`选择本机对应环境；不再引用另一Runner的Python解释器。激活阶段只检查Python版本和已安装distribution元数据，不重复pip安装或运行完整依赖导入，降低14:40启动开销。
- 15个常规业务/测试workflow均调用统一激活脚本；静态审计结果：15个均至少调用一次，0个保留`actions/setup-python`，0个执行`pip install`。其中auction-analysis调用2次、four-board-daily-close调用4次，分别对应多个Job/运行步骤。
- 例外：`cloud-python-runtime.yml`是手动环境维护workflow，负责两个Runner分别创建环境，保留`actions/setup-python@v5`并各自安装一次依赖；`_cloud-code-bootstrap.yml`使用系统`python3`下载不可变代码快照；两个云端迁移workflow为独立维护工具，不属于15个常规业务/测试workflow，仍需按其专用执行规范使用系统工具。
- Provision workflow在双Runner环境验证成功后，自动执行常规workflow静态审计、全仓compileall和完整unittest；因此一次手动触发即可完成环境Provision及离线回归，不需要再单独触发Main Offline Full-System Validation。
- Provision完成后，每个Runner目录内保存`runtime-manifest.json`及`requirements-installed.txt`；双Runner验证记录写入`/var/lib/ashare-cloud-assets/runtime/python/verification/<run_id>/`。实际磁盘占用由Provision workflow的`du -sh`输出记录，不预估或虚报。
- 首次Provision和离线回归尚未成功前，不得标记常备环境验收完成。该专项不自动触发生产采集、扫描、报告、正式邮件、回测或历史回补。



## 常备Python运行环境最终验收（2026-12-07，北京时间）

- **最终验收Run #6：** [47787864086](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47787864086)，执行代码SHA `66ac3178f247392dad31002e7ff5f42e1893911b`，全部5个Job成功：Bootstrap、双Runner Provision、覆盖门禁、main离线回归。
- 两个独立Runner身份分别为 `tencent-cloud-runner`、`tencent-cloud-runner-2`，各自Python 3.11.18持久环境成功激活；两边均使用本Runner工具缓存中的 `libpython3.11.so.1.0`，动态库加载成功。
- 两边五项核心依赖真实导入、`pip check`通过，依赖清单完全一致：requests 2.34.2、pandas 3.1.2、matplotlib 3.11.2、baostock 0.9.4、akshare 1.20.74；本次均复用已有有效环境，没有重装。实际占用各约450M。
- 常规workflow静态接入审计通过；全仓compileall通过；unittest全量回归 **296/296通过，0失败、0错误、0跳过**。验证临时目录清理成功。
- 双Runner运行时与离线回归专项状态：**VERIFIED_EXECUTION**。详细Job、路径、SHA、依赖、测试及数据安全边界见 `MASTER_LEDGER.md` 第13.9节。
- 本Run只进行环境验证和隔离离线测试；SMTP/收件人配置为空，没有发送邮件；没有执行生产采集、扫描、竞价、回测、优化或数据迁移。


## 15:30链路与性能修复记录（2026-12-08，北京时间）

- `auction-pool`和`close-analysis`使用`always()`覆盖被跳过的历史股票池刷新祖先状态，并显式检查直接依赖成功；避免历史日期正常跳过universe-refresh后下游被隐式跳过。
- 四板块日线采集使用BaoStock独立进程会话并行，默认3 workers，允许1–4配置；仍要求100%覆盖、0缺失/无效/重复/请求错误，不降低质量门槛。
- 最新修复代码已提交main；尚待云端Runner编译/单测和15:30正式Run验收。生产Cron继续暂停。


## 10:45/11:10 E2E时间解耦与隔离测试入口（2026-12-08）

- 仅K线采集步骤注入`TARGET_TIME=10:45`；分析步骤从不可变采集Manifest读取实际时间、区间和版本。
- 分析/策略输入不再要求固定1440/1530/0926版本；市场快照解析按采集提供的安全版本标识精确定位，不做跨版本回退。
- 目标bar缺失不再通过额外重试掩盖；首轮采集结果直接记录缺失股票代码并保持100%覆盖门禁。
- 修复代码已提交main；尚未取得新Runner回归及10:45 E2E Run验收。生产Cron保持暂停。


- 11:10隔离E2E工作流已加入main：`.github/workflows/four-board-1110-e2e-simulation.yml`，目标区间11:05–11:10；仅手动workflow_dispatch，独立测试数据根目录，分析层读取采集Manifest。尚未Runner验收或手动触发，生产Cron继续暂停。


## 2026-12-09

- `four-board-1440-clock-validation.yml`已删除。它仅在工作日14:40唤起Runner并检查时钟/NTP，不触发业务扫描。
- `four-board-afternoon-scan.yml`仍保留为14:40业务手动入口；09:26与15:30也继续保持手动入口，本轮未启用schedule。
