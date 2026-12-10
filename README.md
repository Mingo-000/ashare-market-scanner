# A股量化系统

本仓库用于沪市主板、深市主板、创业板和科创板的数据采集、量化分析、策略筛选、历史研究及报告生成。

**项目唯一总入口：** [系统主台账](docs/MASTER_LEDGER.md)

## 系统业务闭环

`行情采集 → 数据校验与存储 → 特征/市场环境分析 → 策略筛选评分 → 报告与图表 → 邮件通知 → 报告归档`

## 四个正式业务入口

| 任务 | Workflow |
|---|---|
| 09:26 竞价分析 | `.github/workflows/auction-analysis.yml` |
| 09:45 开盘池观察 | `.github/workflows/opening-pool-0945.yml` |
| 14:40 尾盘扫描 | `.github/workflows/four-board-afternoon-scan.yml` |
| 15:30 收盘任务 | `.github/workflows/four-board-daily-close.yml` |

当前工作流入口、触发方式及验收说明以 [工作流清单](docs/WORKFLOW_INVENTORY.md) 为准。行业/概念市场行情采集当前暂停，候选数据源必须独立验证并经用户确认后才能启用。

## 仓库职责

- `main`：唯一正式代码、配置、文档和工作流基线。
- `data`：权威行情数据资产，受数据保护规则约束。
- `reports`：报告、图表和附件归档。

正式云端目录、Runner、存储后端和COS状态见 [主台账](docs/MASTER_LEDGER.md) 与 [云端存储规范](docs/CLOUD_STORAGE_AND_RUNNER_POLICY.md)。

## 开发规则

所有代码和工作流变更先在独立分支开发并隔离验收；未经用户明确批准不得合并main。未经授权不得触发生产采集、扫描、正式邮件、历史回补或云端数据写入。详细规则以主台账为准。

本系统是研究与决策辅助工具，不构成自动交易系统或投资建议。