# 05｜测试与验收｜领域台账

更新日期：2026-12-14（北京时间）

## 1. 职责范围

离线测试、单元/集成/E2E测试、测试数据隔离、执行证据、回归门禁和发布验收。

## 2. 当前有效规则

- 测试只覆盖本次变更和明确要求；代码未变化且已有验收证据时，不重复测试。
- 分支验证必须使用该分支本次事件对应的不可变Commit SHA；`main`仍是唯一正式生产基线。
- 优先使用隔离的数据路径、收件人和归档目标。Workflow无法隔离时，执行前必须披露共享云端路径、可能写入/覆盖范围及真实邮件收件人，并取得用户授权。
- `validation_only=true`仅执行编译和离线测试，不采集、不分析、不发邮件、不归档。
- 真实邮件、正式采集、历史回补、正式归档和云端数据写入须按主台账授权边界执行。
- 结论必须对应实际Commit SHA、Run/Attempt和产物；未执行的测试不得标记通过。

## 3. 最近正式结论

- 2026-12-12：PR #51（仓库轻量化及移除过期状态逻辑）已合并main。其14:40 `validation_only=true`验证Run为[48950275471](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/48950275471)，执行编译和专项离线测试；该Run未采集数据、未分析、未发送邮件、未归档。
- 2026-12-14：PR #57（688130停牌登记补录与日期边界回归）已合并，Merge SHA `9cf476fb52fb56f55b87f82f3e9c11ab5e8b087b`。合并后的15:30 Run #171（Attempt 1，workflow_dispatch）在该SHA上完成且结论为success：[Run #171](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/49242284517)。`prepare-universe`日志确认2026-12-14过滤登记停牌的688130；STAR板块607/607、覆盖率100%，四板块日线、竞价池和收盘分析任务均成功。该Run执行的是完整业务链路，`validation-only`分支为skipped，不将其描述为独立离线单测Run。用户另确认代码验证现已通过。

- **09:26 Run #24修复合并记录**：PR [#59](https://github.com/Mingo-000/ashare-market-scanner/pull/59) 已合并，Merge SHA `64c1b2dbbc5d0a627665a76c315b654d0258c59f`。分支增加了分析返回字段、`COLLECT_MARKET=false`编排预期、结构化缺失源错误码及失败清单排除COMPLETE记录的单测。经本次GitHub核验，PR head SHA `b5d27f689fe77921dc5d8ea15c91b81bc6eff19a` 没有关联的Actions验证Run或状态检查；因此只记录代码和测试用例已合并，不记录测试执行通过。后续需在隔离环境补跑编译及相关专项单测。

## 4. 当前重要事项

- 四个正式任务后续的版本验收应按实际改动范围选择对应Workflow；没有代码变化且已有有效证据时，不重复完整测试。
- 市场数据源和统一市场行情开关恢复时，按新功能范围执行专项测试；不重复测试未变化的邮件模板行为。

## 5. 技术索引

- 自动化测试：`tests/`
- 正式Workflow及验证入口：`.github/workflows/`
- 研究表现反馈相关测试：`tests/unit/test_strategy_performance_feedback.py`

本台账只维护测试规则、当前验收门槛和重要最终结论，不保存逐次Run流水或已完成测试历史。
