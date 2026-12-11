# 项目当前状态快照

更新时间：2026-12-11（北京时间）
仓库：`Mingo-000/ashare-market-scanner`
正式分支：`main`

> 本文件是快速状态快照，不替代主台账、专项文档或实时证据。未注明实时核验的状态，开始执行前必须重新确认。

## 1. 当前代码基线

- 最近核验的 `main` HEAD：`5a3324be7a19ba2ab701dd1c7a9b5cff8e8aec2c`。
- 核验来源：GitHub `branches/main`；该提交时间为2026-12-10 16:45:08（北京时间）。
- 该SHA只代表本次文档治理开始时读取到的基线；每次代码任务开始前都必须重新读取main HEAD。
- 仓库默认分支为 `main`；`main` 是唯一正式代码、配置和Workflow来源。
- 数据资产分支 `data` 与报告归档分支 `reports` 的保护规则见主台账和仓库数据治理文档。

## 2. 正式任务入口概况

当前主台账记录四个正式业务Workflow入口：

| 任务 | Workflow | 已知职责 |
|---|---|---|
| 09:26 竞价分析 | `.github/workflows/auction-analysis.yml` | 竞价数据准备/采集、分析评分、报告和邮件 |
| 09:45 开盘池观察 | `.github/workflows/opening-pool-0945.yml` | 读取前一交易日主板收盘涨停池，观察开盘初段5分钟K线 |
| 14:40 尾盘扫描 | `.github/workflows/four-board-afternoon-scan.yml` | 四板块14:35–14:40目标K线、分析评分、图表、报告和邮件 |
| 15:30 收盘任务 | `.github/workflows/four-board-daily-close.yml` | 四板块日线、股票池/涨停池维护、收盘分析、报告和邮件 |

- `WORKFLOW_INVENTORY.md`最后核验日期为2026-12-10；其中记录四个业务入口均为手动 `workflow_dispatch`，无GitHub schedule。
- 外部cron、systemd timer或其他调度器状态未由该文档证明；不得据此宣称外部定时已暂停或已恢复。
- Workflow文件存在不等于该任务真实E2E通过。四项任务的最新运行状态、运行中Actions、邮件及归档证据均须按任务重新核验。
- 市场行业/概念行情采集状态（按当前main工作流配置核对）：

| 任务 | Sina市场环境/行业概念行情 | 当前配置证据 |
|---|---|---|
| 09:26 | 暂停 | Workflow收集与分析阶段均强制 `COLLECT_MARKET=false` |
| 09:45 | **未暂停：默认启用** | `collect_market` 默认值为 `true`，并传入收集/分析阶段；需用户确认是否也应暂停 |
| 14:40 | 暂停 | Workflow强制 `COLLECT_MARKET=false` |
| 15:30 | 暂停 | 市场行情及每周行业/概念成分刷新Job均由 `if: false` 禁用；收盘个股日线和股票池刷新仍保留 |

以上暂停只针对市场环境、行业/概念行情及相应成分数据，不代表暂停个股竞价/盘中行情、四板块个股日线或四项任务整体。任何候选数据源（包括妙想API）均需先研究和隔离验证，不能仅因接口可用就视为生产启用。

## 3. 系统模块与对话职责

项目当前按00–06七个对话分工：

- **00 总控：**全局状态、规则、模块依赖、优先级及跨模块协调。
- **01 正式任务：**四项正式任务的业务流程、参数、依赖和Workflow入口。
- **02 数据采集：**数据源、Provider/Collector、数据契约、质量和采集存储。
- **03 分析评分：**指标、特征、市场环境、策略硬条件、评分和排序。
- **04 报告邮件：**报告内容、图表、邮件模板、通知和归档。
- **05 测试验收：**隔离测试、测试矩阵、执行证据、验收门槛和回归。
- **06 云端存储：**云主机、Runner、存储、COS和资产保护。

详细职责和交接规范见 `PROJECT_CONTEXT_GUIDE.md`。

## 4. 关键全局约束

- 所有业务时间使用北京时间（UTC+8）。
- 正式代码和Workflow只从 `main` 获取；开发修改先在独立分支。
- 同一组Workflow/代码文件同一时间只能由一个对话负责写入。
- 单只股票最多读取两次（首次+一次重试）；仍失败标记FAIL并隔离。
- 测试必须隔离数据、收件人和归档；未经授权不发正式邮件、不触发正式任务。
- 不擅自删除、覆盖、迁移云端数据/报告/研究/诊断/代码快照，不改生产调度或Runner服务。
- 代码提交、Workflow绿色、Run创建、SMTP接受均不单独构成业务验收通过。

完整规则见 `MASTER_LEDGER.md` 和对应专项文档。

## 5. 云端与存储已知状态

- 主台账记录云端环境为腾讯云Lighthouse、上海区、Ubuntu 24.04.4、4 vCPU、约3.6 GiB RAM、40 GiB系统盘。
- 已记录两套自托管Runner：`tencent-cloud-runner`、`tencent-cloud-runner-2`。在线状态和磁盘容量未在本次文档治理中重新核验。
- 默认资产根：`/var/lib/ashare-cloud-assets`；数据、results、research、diagnostics分别管理。
- 当前存储后端为filesystem；COS后端尚未实现/启用。不得将 `cos://` 当作本地文件系统路径。
- 不执行云端清理、迁移、覆盖或Runner维护；这些工作必须由06专项在单独授权下进行。

## 6. 当前文档治理状态

- 当前main已有精简版 `MASTER_LEDGER.md`、架构、工作流清单和云端策略文档。
- 项目附件中的同名文档可能是旧副本；不能将其自动视为当前main版本。
- 当前仓库没有 `docs/COLLECTION_LAYER_INVENTORY.md`；项目中上传的同名文件是参考副本，不应误认为已存在于main。
- 本次上下文治理先新增入口规范与状态快照，不改业务代码、Workflow、数据或生产配置。
- 专项文档进一步瘦身应由对应专项对话分批负责，避免本次总控任务大范围改写技术文档。

## 7. 本阶段执行状态

- 目标：建立统一上下文读取流程、00–06职责边界、状态快照和交接格式。
- 当前工作：文档治理开发分支 `docs/project-context-governance-20261211`，PR [#37](https://github.com/Mingo-000/ashare-market-scanner/pull/37)（待审查，未合并）。
- 本次基线SHA：`5a3324be7a19ba2ab701dd1c7a9b5cff8e8aec2c`。
- 本文件及上下文规范在PR审查/合并前，不视为main正式规则。
- 未触发任何业务Workflow、Actions测试任务、邮件、云端写入或资产操作。

## 8. 每次继续项目的唯一正确入口

1. 阅读 `PROJECT_CONTEXT_GUIDE.md`。
2. 阅读本文件，确认快照日期及main SHA是否过期。
3. 阅读 `MASTER_LEDGER.md`。
4. 只阅读当前任务所需的专项文档。
5. 涉及代码/运行时，重新核验main SHA、PR、分支、Actions及真实产物。
6. 结束时按交接模板更新对应专项文档；只有全局状态变化才更新本快照。
