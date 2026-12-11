# 当前GitHub Actions工作流清单

最后核验：2026-12-11（北京时间）
仓库：Mingo-000/ashare-market-scanner
核验基线：main SHA fe4831925b56e62c135570f07ac35f850c462c14

**唯一正式业务代码与Workflow来源：main。** 当前保留共享Bootstrap及四个正式业务入口。以下结论来自PR #44合并后的main。

## 1. 正式入口与触发方式

| 文件 | 任务 | 当前触发方式 | 主要职责 |
|---|---|---|---|
| _cloud-code-bootstrap.yml | 共享入口 | workflow_call | 验证运行条件，按Workflow事件SHA准备不可变代码快照 |
| auction-analysis.yml | 09:26竞价分析 | workflow_dispatch | 竞价数据准备/采集、分析评分、报告和邮件 |
| opening-pool-0945.yml | 09:45开盘池观察 | workflow_dispatch | 读取前一交易日主板收盘涨停池，观察开盘前三根5分钟K线，输出结果和报告 |
| four-board-afternoon-scan.yml | 14:40尾盘扫描 | workflow_dispatch | 四板块目标时点5分钟K线、分析评分、图表、报告和邮件 |
| four-board-daily-close.yml | 15:30收盘任务 | workflow_dispatch | 四板块日线、股票池/涨停池维护、收盘分析、报告和邮件 |

## 2. 定时任务状态

- 当前四个正式业务Workflow均为workflow_dispatch手动入口，没有GitHub Actions schedule。
- 14:40的GitHub schedule已取消。
- 本清单只证明GitHub Actions Workflow中没有schedule；不证明云主机外部cron、systemd timer或其他调度器已停止。外部调度需另行只读核验。
- 未经用户明确授权，不恢复任何schedule或修改外部定时器。

## 3. 市场行情采集与邮件展示

- 当前四个任务的市场行情采集默认关闭，Workflow界面不再显示市场行情采集选项。
- 市场行情数据源尚在开发阶段，因此市场行情按钮保持隐藏；不得把未完成的数据源提前开放。
- 市场行情关闭时，四个任务的邮件不显示市场行情采集状态、行情数据、行业/概念展示区或相关失败提示。
- 后续市场数据源完成开发并验证后，恢复一个统一的“市场行情”按钮；该按钮必须同时控制市场行情采集和邮件展示。开启时采集并展示，关闭时不采集也不展示。
- 个股数据采集选项（如14:40个股5分钟K线、15:30个股日线）与市场行业/概念行情开关不同，不因本次关闭市场行情而取消。

## 4. 手动输入与运行保护

- send_email输入默认值及validation_only行为以各Workflow当前文件为准；测试必须使用隔离收件人或显式关闭正式发送，除非用户明确授权。
- 14:40的collect_intraday、15:30的collect_daily属于个股业务数据采集，不等同于市场行情采集。
- 运行历史、SMTP接受状态或Workflow绿色不单独代表完整业务验收；结论应关联实际代码SHA、Run/Attempt及产物。

## 5. 清理与保护边界

- 共享Bootstrap必须保留供四个正式工作流复用。
- 旧Workflow文件从main工作树移除，不代表GitHub Actions历史Run、data/reports分支、云端数据与归档可删除。
- 未经明确授权，不清理权威行情数据、报告归档、Runner服务或外部定时器。
