# 当前GitHub Actions工作流清单

最后核验：2026-12-12（北京时间）
仓库：Mingo-000/ashare-market-scanner
核验基线：main提交 `5d5c36fddfcee6a6c9400df3db2408de0fbd614b`

**唯一正式业务代码与Workflow来源：main。**

## 1. 四个正式业务入口

| 文件 | 任务 | 触发方式 | 主要职责 |
|---|---|---|---|
| `auction-analysis.yml` | 09:26竞价分析 | workflow_dispatch | 竞价采集、分析策略、报告、邮件和归档 |
| `opening-pool-0945.yml` | 09:45开盘池观察 | workflow_dispatch | 前一交易日主板涨停池及开盘后三根5分钟K线分析 |
| `four-board-afternoon-scan.yml` | 14:40尾盘扫描 | workflow_dispatch | 四板块目标时点5分钟K线、分析评分、图表、报告和邮件 |
| `four-board-daily-close.yml` | 15:30收盘任务 | workflow_dispatch | 四板块日线、股票池/涨停池维护、收盘分析、报告和邮件 |

## 2. 共享与辅助工作流

- `_cloud-code-bootstrap.yml`：四个正式入口共用的运行环境和不可变代码快照准备流程，必须保留。
- `email-template-preview.yml`及`.github/scripts/send_email_template_preview.py`：邮件模板预览/验证工具，不属于四个正式业务任务。

## 3. 触发与定时边界

- 四个正式业务Workflow均为手动触发；当前没有GitHub Actions schedule。
- 本文件只描述GitHub Actions；不代表云主机外部cron、systemd timer或其他调度器已停止。
- 未经用户明确授权，不恢复schedule或修改外部定时器。

## 4. 市场行情开关

- 当前四个任务的市场行业/概念行情采集默认关闭，Workflow界面不显示该选项。
- 关闭时邮件不显示市场行情状态、市场数据、行业/概念区或相关失败提示。
- 数据源开发并验证完成后，恢复一个统一开关，同时控制市场行情采集和邮件展示。
- 个股竞价、5分钟K线和日线采集不受市场行情开关影响。

## 5. 代码来源、数据和验收边界

- 正式生产运行以`main`为唯一权威代码来源，并使用该Workflow事件提供的不可变`github.sha`；分支运行只用于专项开发/验收，不改变生产基线。
- 14:40正式入口不暴露历史采集Run ID/Attempt；默认执行本次采集后再分析。
- `validation_only=true`只执行编译和单元测试，不采集、不分析、不发邮件、不归档。
- 当前正式Workflow使用云端持久化Python 3.11环境；详见`RUNTIME_ENVIRONMENT.md`。
- 业务验收须对应实际代码SHA、Run/Attempt及产物；Workflow绿色或SMTP接受本身不等于完整业务验收。
- 旧Workflow历史Run、data/reports分支和云端数据不因清理文档而删除。
