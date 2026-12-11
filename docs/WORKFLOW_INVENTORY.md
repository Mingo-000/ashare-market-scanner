# 当前GitHub Actions工作流清单

最后核验：2026-12-11（北京时间）
仓库：Mingo-000/ashare-market-scanner
核验基线：main SHA 9462eab047c658b4b9533db49fc3db01710011c8

**唯一正式业务代码与Workflow来源：main。** 当前保留共享Bootstrap及四个正式业务入口。以下结论来自当前main四个Workflow文件，不以旧PR或开发分支内容替代。

## 1. 正式入口与触发方式

| 文件 | 任务 | 当前触发方式 | 主要职责 |
|---|---|---|---|
| _cloud-code-bootstrap.yml | 共享入口 | workflow_call | 验证运行条件，按Workflow事件SHA准备不可变代码快照 |
| auction-analysis.yml | 09:26竞价分析 | workflow_dispatch | 竞价数据准备/采集、分析评分、报告和邮件 |
| opening-pool-0945.yml | 09:45开盘池观察 | workflow_dispatch | 读取前一交易日主板收盘涨停池，观察开盘前三根5分钟K线，输出结果和报告 |
| four-board-afternoon-scan.yml | 14:40尾盘扫描 | workflow_dispatch | 四板块目标时点5分钟K线、分析评分、图表、报告和邮件 |
| four-board-daily-close.yml | 15:30收盘任务 | workflow_dispatch | 四板块日线、股票池/涨停池维护、收盘分析、报告和邮件 |

## 2. 定时任务状态

- 当前main四个正式业务Workflow均只有workflow_dispatch入口；四个文件均未配置GitHub Actions schedule。
- 14:40的GitHub schedule已由PR #41对应的main更新取消。
- 本清单只证明GitHub Actions Workflow中没有schedule；不证明云主机外部cron、systemd timer或其他调度器已停止。外部调度需另行只读核验，不在本次文档更新中操作。
- 未经用户明确授权，不恢复任何schedule或修改外部定时器。

## 3. 市场行情采集开关：当前main与用户要求不一致

当前main四个Workflow仍保留collect_market输入，且默认值均为true：

| 任务 | main是否保留collect_market输入 | 默认值 | 当前结论 |
|---|---:|---:|---|
| 09:26 | 是 | true | 尚未落实默认关闭/移除选项 |
| 09:45 | 是 | true | 尚未落实默认关闭/移除选项 |
| 14:40 | 是 | true | 尚未落实默认关闭/移除选项 |
| 15:30 | 是 | true | 尚未落实默认关闭/移除选项 |

**用户已确认的目标：**取消市场行情采集的手动选项，并在程序中默认关闭。当前main尚未达到该目标，因此不得在状态或报告中写成已完成。

发现开发分支 feat/manual-only-market-off-email-preview-20261211 已移除四个Workflow中的collect_market输入，但该分支相对当前main为25个提交领先、2个提交落后，比较涉及21个文件，混有邮件预览Workflow、邮件模板和Reporting代码。它不是单一范围的干净变更，不得直接合并。应将市场采集开关整改与邮件预览/报告模板任务拆开，分别基于最新main验证。

## 4. 手动输入默认值

- 四个任务的send_email输入默认值均为true；测试时必须显式隔离收件人或关闭正式发送，除非用户明确授权使用默认收件人进行测试。
- 四个任务的validation_only默认值均为false；纯离线验证必须显式选择validation_only=true，并确认不会进入采集、分析、邮件或归档链路。
- 14:40的collect_intraday默认true；15:30的collect_daily默认true；这些是个股业务数据采集，不等同于行业/概念市场行情采集开关。

## 5. 清理与保护边界

- 共享Bootstrap必须保留供四个正式工作流复用。
- 旧Workflow文件从main工作树移除，不代表GitHub Actions历史Run、data/reports分支、云端数据与归档可删除。
- 不因Workflow存在或可手动触发，就认定业务E2E已验收通过。

## 6. 验收状态

- 本清单只记录当前main文件事实，不代表四项业务真实E2E已通过。
- 编译/单测、真实采集、邮件投递、reports归档回读和文件SHA256必须按实际代码SHA、Run/Attempt和产物逐项核验。
- 09:26与09:45的实时窗口若已过，盘后补采只能标记为历史补采。
