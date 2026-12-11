# 项目当前状态快照

更新时间：2026-12-11（北京时间）  
仓库：`Mingo-000/ashare-market-scanner`  
正式分支：`main`

> 本文件是快速状态快照，不替代主台账、专项文档或实时证据。未注明实时核验的状态，开始执行前必须重新确认。

## 1. 当前代码基线

- 最近核验的main HEAD：`5a3324be7a19ba2ab701dd1c7a9b5cff8e8aec2c`。
- 核验来源：GitHub提交记录；该提交时间为2026-12-10 16:45:08（北京时间）。
- 每项代码任务开始前仍须重新读取main最新HEAD；本SHA仅代表本次文档审查基线。
- `main` 是唯一正式代码、配置和Workflow来源；`data` 保存权威行情资产；`reports` 保存报告归档。

## 2. 四个正式任务入口

| 任务 | Workflow | 当前入口事实 |
|---|---|---|
| 09:26竞价分析 | `auction-analysis.yml` | 手动触发；竞价采集、分析评分、报告和邮件 |
| 09:45开盘池观察 | `opening-pool-0945.yml` | 手动触发；前一交易日主板涨停池，前三根5分钟K线 |
| 14:40尾盘扫描 | `four-board-afternoon-scan.yml` | 手动触发；四板块目标K线、分析评分、图表、报告和邮件 |
| 15:30收盘任务 | `four-board-daily-close.yml` | 手动触发；四板块日线、股票池/涨停池维护、收盘分析、报告和邮件 |

当前main的 `.github/workflows/` 目录共5个文件：上述4个业务入口及共享Bootstrap。四个业务入口均无GitHub schedule。外部cron、systemd timer或其他调度器状态未由本次仓库审查证明。

## 3. 市场行业/概念行情开关

以下只描述Sina市场环境、行业/概念行情及相关成分数据，不代表暂停个股竞价、盘中K线、四板块日线或任务整体。

| 任务 | 当前配置 |
|---|---|
| 09:26 | 采集和分析Job均固定 `COLLECT_MARKET=false`，市场行情暂停 |
| 09:45 | `collect_market`默认true，可手动关闭；当前默认启用，是唯一例外 |
| 14:40 | pipeline固定 `COLLECT_MARKET=false`，市场行情暂停 |
| 15:30 | 市场行情Job由 `if: false` 禁用；个股日线和股票池刷新仍保留 |

是否也暂停09:45市场行情尚待用户确认；本次不修改Workflow。

## 4. 当前明确的待审查PR

| PR | 内容 | 当前证据与结论 |
|---|---|---|
| [#37](https://github.com/Mingo-000/ashare-market-scanner/pull/37) | 项目上下文治理 | 文档分支基于当前main；本次文档精简和状态修订继续在该分支完成，未合并 |
| [#35](https://github.com/Mingo-000/ashare-market-scanner/pull/35) | 日线CSV原子替换与Manifest | 6项离线测试通过；真实隔离Run `48596929010`整体失败：上证有1条无效记录触发质量门禁，深市/科创板采集验证通过但Artifact上传遇到网络重置，创业板Job启动时遇到SSL错误。不能视为真实E2E通过；分支相对当前main落后1个提交 |
| [#32](https://github.com/Mingo-000/ashare-market-scanner/pull/32) | 历史日线只读审计 | Run `48507307171`成功；只读审计代码有参考价值，但分支相对当前main落后11个提交，不应直接合并旧分支 |

PR状态、head SHA和Run状态在下一次执行前必须重新核验。未获用户批准不得合并或关闭这些PR。

## 5. 当前配置风险与未决事项

- `four-board-daily-close.yml`当前仍设置 `ALLOW_INCOMPLETE_DAILY=true`。PR #35拟移除此覆盖，但未合并；不得把该改动写成main已生效。
- 09:45市场行情默认启用，是否保留需用户确认。
- 外部cron/systemd timer状态尚未核验；不得据此宣称外部调度已暂停或恢复。
- 四个正式任务的完整业务E2E状态必须按实际代码SHA、Run、产物、邮件和归档回读证据逐项判断；Workflow存在不代表验收完成。

## 6. 文档与项目附件治理

- 当前main主台账为精简版；本轮正在继续压缩重复的架构/云端说明，并把旧迁移日志从现行架构文档中移出。
- 根目录 `PROJECT_STATUS.md` 旧SHA已过期，拟改为只指向主台账和当前状态，不再维护第二份状态。
- 项目附件中的 `MASTER_LEDGER.md` 是旧版长台账（1184行）；本轮PR把主台账从main基线的187行压缩到91行，保留核心规则和专项文档索引。
- 项目附件中的 `COLLECTION_LAYER_INVENTORY.md` 在当前main的docs目录中不存在，不应继续作为现行执行依据。
- 项目附件应按 `PROJECT_CONTEXT_GUIDE.md` 中的5份高频文件建议重新同步；附件是副本，GitHub main才是权威来源。

## 7. 本阶段下一步

1. 完成PR #37中的文档精简与差异复核。
2. 检查完整diff、文档链接、事实一致性和main基线；不运行任何业务Workflow。
3. 提交PR供用户审查；未经明确批准不合并main。
4. PR获批合并后，生成一套与main一致的5文件项目附件同步包，由用户在ChatGPT项目中替换旧附件。
5. 文档同步完成后，再由00总控创建新阶段的短交接；各专项对话只读取必要文档，不再依赖旧聊天全文。
