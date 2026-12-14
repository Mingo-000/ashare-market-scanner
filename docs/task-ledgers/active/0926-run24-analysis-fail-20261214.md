# 09:26 Run #24 运行错误专项

- 任务ID：0926-run24-analysis-fail-20261214
- 任务名称：修复09:26竞价采集与分析Workflow Run #24的分析阶段失败
- 负责区域（01—08）：01 四大正式任务；03 分析与评分策略；05 测试与验收
- 负责人对话：当前专项对话
- 状态：DEV
- 开始时间（北京时间）：2026-12-14
- main基线SHA：3aa086dde6ed0537bfe841343f707176f7af76cb
- 开发分支：fix/0926-run24-analysis-fail-20261214
- PR：待创建
- 涉及文件/资产：
  - ashare/collectors/auction.py
  - ashare/orchestration/auction_analysis_task.py
  - tests/unit/test_auction_analysis_orchestration.py
  - tests/unit/test_auction_fetch_retry.py
  - docs/task-ledgers/active/0926-run24-analysis-fail-20261214.md

## 1. 目标与非目标

目标：修复Run #24中分析Job的专项单测失败，使测试契约与当前正式Workflow的市场行情关闭配置一致，并使分析结果返回完整的数据质量状态字段。

非目标：不修改09:26业务硬条件、数据源、市场行情开关、正式Workflow触发方式；不重跑正式采集、不发送正式邮件、不归档或修改云端正式数据。

## 2. 用户确认与授权边界

用户要求为926运行错误建立专项分支、检查Run #24并解决问题。允许在专项分支诊断和修改代码/测试。main合并须另行明确批准。正式运行、邮件、云端数据写入及正式归档不在本次授权内。

## 3. 验收标准

1. Run #24两个失败断言有明确修复，且不改变最多两次读取规则。
2. 测试符合正式Workflow的COLLECT_MARKET=false行为：市场上下文应为NOT_REQUESTED，不应导致竞价数据质量失败。
3. 分析函数返回data_quality_status，且与报告内部状态一致。
4. 编译及相关专项单测通过；未运行的测试不得标记通过。
5. 不触碰main，不触发正式采集、邮件或云端归档。

## 4. 风险、隔离要求与回滚方案

分支基于main SHA `3aa086dde6ed0537bfe841343f707176f7af76cb`。所有修改仅限专项分支。回滚可通过撤销本分支提交实现；不改云端数据、凭据、Runner或调度器。

## 5. 执行记录

- 2026-12-14：确认main HEAD为`3aa086dde6ed0537bfe841343f707176f7af76cb`；Run #24 ID `49262341224`，Attempt 1。bootstrap和collect成功，analyze失败。
- 失败测试1：`test_missing_0926_is_limited_to_two_total_requests`；实际审计错误码为`missing_0926_source_row`，旧测试却要求错误文本包含`09:26`。
- 失败测试2：`test_reads_persisted_inputs_calls_analysis_and_strategy_and_saves_manifest`；测试读取`result["data_quality_status"]`，但函数返回字典遗漏该字段。
- Run #24 workflow设置`COLLECT_MARKET=false`；旧编排测试却设置true并断言市场行情缺失导致PARTIAL，与正式入口规则不一致。
- 采集Job日志进一步确认：交易日2026-12-14，股票池53只，最终结果3只COMPLETE、50只FAIL，覆盖率5.66%，采集状态PARTIAL；三只成功股票为劲旅环境、永顺泰、东信和平。
- 同一日志显示`failed_code_count=53`，但最终状态统计为50只FAIL；代码检查发现`stock_audits`在`data_status`赋值前已复制审计字典，导致失败清单把成功记录也列入。已将此项作为同一Workflow结果正确性问题纳入专项修复，并补充单测。
- 2026-12-14：创建本专项分支，基于main HEAD `3aa086dde6ed0537bfe841343f707176f7af76cb`。分支HEAD经GitHub比较为9个提交ahead、0个behind，变更文件共5项。
- 2026-12-14：已补充分析函数返回字段 `data_quality_status`；编排测试改为符合正式Workflow的 `COLLECT_MARKET=false`，断言市场上下文 `NOT_REQUESTED` 且不影响个股数据质量；读取失败测试断言实际结构化错误码 `missing_0926_source_row`。另修复采集失败清单未同步标准化结果状态的问题，避免将3只COMPLETE股票误列入失败CSV，并增加对应单测。

## 6. 最终结论

- 最终状态：进行中
- 合并PR / Merge SHA：无
- 实际变更：分支已修改 `ashare/collectors/auction.py`、`ashare/orchestration/auction_analysis_task.py`、`tests/unit/test_auction_analysis_orchestration.py`、`tests/unit/test_auction_fetch_retry.py`；本台账记录执行事实。
- 测试与验收证据：Run #24日志已读取；GitHub compare确认5个文件、9个提交，分支0个behind。修复后的编译和单测尚未执行；当前连接没有workflow_dispatch写操作工具，容器无法访问GitHub。
- 对应领域台账最终更新位置：docs/ledgers/01_FORMAL_TASKS.md（仅最终结论确有长期价值时）
- 未解决事项及责任区域：分支修复验证；01/03/05
- 关闭日期（北京时间）：未关闭

## 7. 关闭检查

- [ ] 用户批准合并
- [ ] 已核对main最终SHA和实际变更
- [ ] 已完成适用测试，未执行项明确标注
- [ ] 已更新对应领域台账（仅最终结论）
- [ ] 已更新当前状态快照（仅在当前状态确有变化时）
- [ ] 已删除本临时小台账
- [ ] 已清理临时分支（保留PR、Commit、Run等审计证据）
