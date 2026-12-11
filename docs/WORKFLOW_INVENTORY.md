# 当前GitHub Actions工作流清单

最后核验：2026-12-11（北京时间）  
仓库：`Mingo-000/ashare-market-scanner`

当前 `.github/workflows/` 目录共5个文件：1个共享Bootstrap和4个正式业务入口。四个业务入口均为手动 `workflow_dispatch`；当前未发现GitHub schedule。

## 1. Workflow入口

| 文件 | 任务 | 当前职责/触发 |
|---|---|---|
| `_cloud-code-bootstrap.yml` | 共享启动 | `workflow_call`；验证云端资产目录，拒绝非main触发，按事件SHA准备不可变代码快照 |
| `auction-analysis.yml` | 09:26竞价分析 | 手动触发；竞价数据准备/采集、分析评分、报告和邮件 |
| `opening-pool-0945.yml` | 09:45开盘池观察 | 手动触发；读取前一交易日主板收盘涨停池，采集前三根5分钟K线并生成报告 |
| `four-board-afternoon-scan.yml` | 14:40尾盘扫描 | 手动触发；四板块14:35–14:40目标K线、分析评分、图表、报告和邮件；单一pipeline job |
| `four-board-daily-close.yml` | 15:30收盘任务 | 手动触发；当前股票池刷新、四板块日线、涨停池维护、收盘分析、报告和邮件 |

正式业务代码均通过共享Bootstrap从 `main` 获取，并按触发事件SHA固定运行代码快照。

## 2. 市场行业/概念行情采集状态

以下状态针对Sina市场环境、行业/概念行情及相关成分数据，不代表暂停个股竞价、个股盘中K线、四板块日线或整个业务任务。

| 任务 | 当前Workflow配置 | 结论 |
|---|---|---|
| 09:26 | `collect_market`输入默认false；采集与分析Job环境变量均固定为 `COLLECT_MARKET=false` | 暂停；输入开关目前不能启用 |
| 09:45 | `collect_market`输入默认true，可在手动运行时关闭；采集与分析Job均接收该输入 | 默认启用；这是当前例外 |
| 14:40 | `collect_market`输入默认false；pipeline环境变量固定为 `COLLECT_MARKET=false` | 暂停；输入开关目前不能启用 |
| 15:30 | `market-context` Job使用 `if: false`；`collect_market`输入不能解除该条件 | 暂停；收盘个股日线和股票池刷新仍保留 |

**重要：**不要把“09:26、14:40、15:30市场行情暂停”扩展解释为“09:45也已暂停”。如需暂停09:45市场行情，必须另行确认并单独修改Workflow。

## 3. 调度与清理边界

- 当前四个业务入口均没有GitHub schedule；14:40原工作日schedule已从Workflow移除，手动入口保留。
- 仓库内Workflow状态不能证明云主机外部cron、systemd timer或其他调度器状态；外部调度尚未由本清单核验。
- 未经用户单独确认，不恢复GitHub schedule、不修改外部定时器。
- 当前main工作树只保留上述四个业务入口和共享Bootstrap；GitHub Actions历史Run、data/reports资产及云端文件不因Workflow清理而删除。

## 4. 待核实的配置风险

- `four-board-daily-close.yml`当前仍设置 `ALLOW_INCOMPLETE_DAILY=true`。PR #35拟移除此覆盖，但PR尚未合并且真实隔离E2E未通过；main当前配置不应被误记为已修复。
- 09:45市场行情默认启用是否符合当前用户意图，尚待用户确认；本次只记录配置事实，不修改生产Workflow。

## 5. 验收原则

Workflow存在、手动触发成功或单个Job绿色均不代表业务闭环验收通过。需要分别核对实际代码SHA、采集质量报告、分析产物、邮件投递结果、reports归档及SHA回读证据。

涉及任务验收时，读取当前Workflow文件和对应Actions Run；本清单不代替实时运行核验。
