# 重构实施进度

更新时间：2026-12-03（北京时间）

## 已完成
- 已从 main 的盘点文档提交建立 `develop` 集成分支。
- 已从 develop 建立 `strategy-dev` 策略研究分支。
- 在 develop 建立 `src/ashare` 包骨架，按 providers、collectors、schemas、validation、storage、features、strategies、backtest、optimization、reporting 分层。
- 建立第一批纯函数数据契约测试：上市前 -1 占位值隔离、14:35–14:40目标窗口、覆盖率严格小于1%的门禁。
- 新增离线BaoStock provider契约测试，覆盖默认请求参数、查询失败、读取失败、传输异常和旧版重试流程；测试使用fake client，不连接真实数据源。
- 新增旧CSV无损序列化adapter，保留原始数值文本与小数尾零；真实四板块样本测试逐字段验证输出文本。
- 新增股票池纯函数拆分模块，提取旧版代码板块映射、ST/退市/停牌过滤、去重排序和最小数量门槛；未接入旧入口。
- 新增交易日历纯函数拆分模块，提取交易日筛选、截止日期、历史窗口校验和原错误文本；未接入旧入口。
- 当前静态测试函数共32个；未执行pytest。strategy-dev已通过PR #9、#10、#11同步无损序列化层、股票池和交易日历辅助模块。
- 从data分支只读提取四板块各一条2026-12-02真实日线样本，建立固定fixture及数值不漂移测试；data分支未修改。
- 从旧的fetch_board_history逻辑中提取lazy-loaded BaoStock provider、日线row normalizer和逐行validator；保留最多3次请求尝试、挂起股票OHLC相同才允许将空volume/amount修复为0的旧规则。
- 建立8份JSON Schema初稿（日线、5分钟、竞价、THS板块、成分关系、manifest、东方财富板块、资金流），并在数据契约文档中标明旧CSV与新标准化格式的差异。
- strategy-dev增加实验上下文版本契约，要求固定代码commit、data commit、配置版本及训练/验证/样本外区间；PR #8、#9已同步最新共享模块及日线无损序列化层。
- 添加 pyproject.toml，明确 Python 3.11+ 与 pytest 配置。
- 新增[重构项目台账](REFACTOR_LEDGER.md)、[重构硬性规则](REFACTOR_RULES.md)、[重构变更日志](REFACTOR_CHANGELOG.md)和[日线采集旧版基线](DAILY_COLLECTOR_BASELINE.md)，将用户最新要求设为重构最高约束。
- 对照旧版fetch_board_history.py发现新validator曾增加旧版没有的volume整数限制和普遍OHLC形状检查；已移除这些新增限制，并恢复旧版停牌OHLC一致性规则。

## 未完成 / 禁止误判为完成
- 尚未迁移任何旧脚本的生产逻辑。
- 尚未接入任何外部行情接口。
- 尚未创建或启用新的 GitHub Actions 工作流。
- 尚未删除旧脚本或旧工作流。
- 尚未执行历史回测、参数优化、数据采集或邮件发送。
- 已通过GitHub API重新读取并检查8份JSON Schema均可解析；没有从GitHub分支checkout执行pytest，也没有固定真实样本逐行回归。旧采集脚本尚未切换到新provider，迁移仍处于并行实现阶段。数值类型转换与CSV精度保持尚未验证。
- 尚未将任何代码合并到 main。

## 下一步
1. 已固定旧版日线采集脚本blob SHA，并登记数据源、输入、输出、参数、校验和副作用；已新增离线provider fake-client测试，已建立四板块最小真实数据fixture；下一步扩展异常/停牌/重复/失败场景fixture并实际运行pytest。
2. 建立golden fixtures，对provider、normalizer、validator做逐字段回归；核对CSV序列化精度。
3. 只有等价性通过后，才继续拆分股票池、交易日历、持久化和报告职责；不接入正式入口。
4. 后续按相同方式拆分5分钟、竞价、板块概念和分析模块。


## 最近同步
- PR #5、#6、#7均已合并到strategy-dev，只用于同步develop的共享基础模块；没有合并到main。
- 最新develop: cb09457e；最新strategy-dev: c4a0260c；main与data保持原HEAD。
- main的19个workflow文件仍存在；抽查14:40 workflow确认trigger仍为repository_dispatch，没有恢复常规触发。
