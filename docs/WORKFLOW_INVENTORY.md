# 当前GitHub Actions工作流清单

最后核验：2026-12-12（北京时间）
仓库：Mingo-000/ashare-market-scanner
本次核验代码基线：main提交 `11ceb4067a8331055ee5e16cecbcc2e3768b9af4`

**唯一正式业务代码与Workflow来源：main。** 本清单按该基线的实际Workflow文件及GitHub Workflow API状态核验。API状态`active`表示Workflow已启用，不表示当前正在运行，也不代表外部定时器状态。

## 1. 四个正式业务入口

| 文件 | GitHub Workflow ID | GitHub状态 | 触发方式 | 当前职责及关键输入 |
|---|---:|---|---|---|
| `auction-analysis.yml` | `443510496` | active | 手动 `workflow_dispatch` | 09:26竞价结果采集、分析策略、报告、邮件和归档；可输入交易日期、邮件开关、validation_only |
| `opening-pool-0945.yml` | `446851437` | active | 手动 `workflow_dispatch` | 前一交易日主板涨停池及开盘后三根5分钟K线采集、分析、策略、报告、邮件和归档；可输入交易日期、邮件开关、validation_only |
| `four-board-afternoon-scan.yml` | `436685303` | active | 手动 `workflow_dispatch` | 14:40指定日期/时点/区间的四板块5分钟K线采集、分析评分、图表、报告和邮件；可输入交易日期、collect_intraday、collection_time、board_selection、邮件开关、validation_only |
| `four-board-daily-close.yml` | `439309678` | active | 手动 `workflow_dispatch` | 15:30四板块日线采集、股票池/涨停池维护、收盘分析、报告、邮件和归档；可输入collect_daily、board_selection、邮件开关、validation_only及交易日期 |

四个入口均设置`COLLECT_MARKET=false`，不向正式任务界面开放市场行业/概念行情采集选项。个股任务数据不受该市场行情开关影响。

## 2. 共享与辅助工作流

| 文件 | GitHub Workflow ID | GitHub状态 | 触发方式 | 职责 |
|---|---:|---|---|---|
| `_cloud-code-bootstrap.yml` | `441353245` | active | `workflow_call`，由正式业务Workflow调用 | 检查云端filesystem资产根、安装并校验本次事件的不可变代码SHA；不是独立业务入口 |
| `email-template-preview.yml` | `448106262` | active | 手动 `workflow_dispatch` | 四任务邮件模板隔离预览/验证；使用合成数据并向仓库默认收件人发送预览邮件，属于辅助测试工具，不是正式业务任务 |

## 3. 触发与定时边界

- 当前仓库共6个Workflow文件：4个正式业务入口、1个共享运行环境Workflow、1个邮件模板辅助Workflow。
- 四个正式业务入口均为手动触发；共享Workflow通过`workflow_call`调用；邮件模板预览为手动触发。
- 本次核验的Workflow文件没有`schedule`触发器。
- 本文件只描述GitHub Actions；不代表云主机外部cron、systemd timer或其他调度器已停止或处于何种状态。外部调度必须单独核验。
- 未经用户明确授权，不恢复GitHub schedule或修改外部定时器。

## 4. 市场行情开关

- 当前四个正式任务的市场行业/概念行情采集默认关闭，Workflow界面不显示该选项。
- 关闭时邮件不展示市场行情状态、市场数据、行业/概念区或相关失败提示。
- 市场数据源完成真实接口开发与验证后，才提出恢复统一开关；该开关同时控制市场行情采集与邮件展示。
- 个股竞价、5分钟K线和日线采集不受市场行情开关影响。

## 5. 代码来源、数据和验收边界

- 正式生产运行以`main`为唯一权威代码来源，并由Workflow事件的不可变`github.sha`锁定代码版本；分支运行只用于专项开发/验收，不改变生产基线。
- 14:40正式入口不暴露历史采集Run ID/Attempt；默认本次重新采集后再分析。内部维护复用能力不作为正式用户输入。
- `validation_only=true`只执行编译和离线单元测试，不采集、不分析、不发邮件、不归档。
- 正式Workflow使用云端持久化Python 3.11环境；详见`RUNTIME_ENVIRONMENT.md`。
- 业务验收须对应实际代码SHA、Run/Attempt及产物；Workflow绿色或SMTP接受本身不等于完整业务验收。
- 本清单不记录或推断云端Runner服务、外部调度器、邮件收件人或生产资产的实时状态。
- 旧Workflow历史Run、data/reports分支和云端数据不因文档整理而删除。

## 6. 维护规则

每次Workflow新增、删除、改名、触发器/输入变更或GitHub启用状态变化时，更新本文件并同步`docs/README.md`。更新时同时核对main SHA、Workflow文件内容和GitHub API状态；不得仅凭YAML文件存在推断Workflow处于active状态。
