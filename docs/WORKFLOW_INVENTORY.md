# 当前GitHub Actions工作流清单

最后核验：2026-12-10（北京时间）
仓库：`Mingo-000/ashare-market-scanner`

**唯一业务代码与工作流来源：`main`。** 当前仅保留共享Bootstrap及四个正式业务入口；全部业务入口只允许从main手动触发，均以事件SHA下载不可变代码快照。

| 文件 | 触发方式 | 职责 |
|---|---|---|
| `_cloud-code-bootstrap.yml` | workflow_call | 验证云端资产目录，拒绝非main触发，按`github.sha`下载代码快照 |
| `auction-analysis.yml` | 手动workflow_dispatch | 09:26竞价与新浪市场快照采集，竞价分析/评分、质量门禁、正式邮件、reports归档 |
| `opening-pool-0945.yml` | 手动workflow_dispatch | 09:45读取前一交易日主板收盘涨停股票池，采集前三根5分钟K线；输出K线CSV、失败代码CSV、报告邮件及reports归档 |
| `four-board-afternoon-scan.yml` | 手动workflow_dispatch | 14:40新浪市场环境、四板块14:35–14:40 K线、分析评分、图表、邮件及reports归档；单一pipeline job |
| `four-board-daily-close.yml` | 手动workflow_dispatch | 15:30新浪市场环境、当日股票池刷新、四板块日线、涨停池刷新、收盘分析、邮件及reports归档；最后交易日16:00后执行新浪行业/概念成分股周更新 |

## 调度状态

- 四个业务入口目前均没有GitHub schedule，仅手动触发。
- 14:40此前的GitHub工作日schedule（UTC 06:40）已于2026-12-10从`.github/workflows/four-board-afternoon-scan.yml`移除，提交`dbd13c76518852d75dedb51ef5630ffd31e0732e`；workflow仍为active，保留手动`workflow_dispatch`，不是整体禁用。
- 不代表外部cron/systemd timer已暂停；外部调度尚未检查或修改。
- 未经单独确认，不恢复GitHub schedule或修改外部定时器。

## 清理边界

- 旧25个迁移、环境维护、隔离E2E、诊断、一次性回补和重复入口已从main工作树移除。
- 仅删除当前工作树中的旧workflow文件；GitHub Actions历史Run、data/reports分支、云端数据与归档均保留。
- 共享Bootstrap不是业务入口，必须保留供四个工作流复用。

## 验收状态

- 当前四项工作流结构已提交main。
- **尚未完成云Runner编译/单测及四项真实E2E。**
- 邮件SMTP接受、reports归档回读和文件SHA256均需逐项核验；工作流创建或Run绿色本身不等于业务验收通过。
- 09:26与09:45的实时窗口已过时，若需真实时点验收，应在下一交易日对应窗口执行；盘后补采只能标记为历史补采。
