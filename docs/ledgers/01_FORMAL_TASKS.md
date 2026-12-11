# 01｜四大正式任务｜领域台账

更新日期：2026-12-11（北京时间）

## 1. 职责范围

09:26竞价分析、09:45开盘池观察、14:40尾盘扫描、15:30收盘任务的业务入口、参数、任务间依赖和正式Workflow治理。

## 2. 当前有效状态

- 当前main基线：9462eab047c658b4b9533db49fc3db01710011c8。
- 四个正式业务Workflow均为workflow_dispatch手动入口；当前main未配置GitHub Actions schedule。
- 外部cron/systemd timer未在本次核验范围内，不据此宣称外部调度已停止。
- 当前main的四个Workflow仍保留collect_market输入，默认值均为true；这与用户已确认的“取消市场行情采集选项并默认关闭”目标不一致。

## 3. 当前重要未解决事项

### 3.1 市场行业/概念行情采集开关整改

- 用户目标：取消四个正式任务中的市场行情采集选项，并在程序中默认关闭。
- 当前main状态：09:26、09:45、14:40、15:30四个Workflow均仍暴露collect_market输入，默认值true。
- 已发现分支：feat/manual-only-market-off-email-preview-20261211包含移除该输入的改动，但相对当前main为25个提交领先、2个提交落后，21个文件差异混有邮件预览Workflow、Reporting模板和测试。
- 处理要求：不得将该混合分支直接合并；应拆成独立任务分支，分别处理市场采集开关与邮件预览/模板工作，基于最新main验证后再提PR。
- 责任：01负责四个任务的Workflow输入和默认行为；涉及Collector内部行为时与02协作。
- 状态：TODO / 尚未在main完成。

## 4. 已合并任务的最终更新

只记录最终有效结论，不记录开发过程和逐次测试日志。

| 日期（北京时间） | 最终更新 | PR / 合并SHA | 适用范围与后续影响 |
|---|---|---|---|
| — | 本台账初始化；本轮无新增业务功能合并 | — | 历史按需追溯 |

## 5. 专项技术文档索引

- docs/WORKFLOW_INVENTORY.md：四个正式Workflow当前入口、触发方式和开关状态。
- docs/AFTERNOON_1440_PIPELINE.md：14:40业务流程。
- docs/AUCTION_0925_DATA_CONTRACT.md：09:26竞价数据契约。
- docs/AUCTION_0925_STRATEGY_CONTRACT.md：09:26策略契约。

技术细节以对应文档及当前main实现为准；本台账只记录本区域的最终结论和重要未解决事项。
