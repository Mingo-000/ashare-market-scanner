# 重构实施进度

更新时间：2026-12-03（北京时间）

## 已完成
- 已从 main 的盘点文档提交建立 `develop` 集成分支。
- 已从 develop 建立 `strategy-dev` 策略研究分支。
- 在 develop 建立 `src/ashare` 包骨架，按 providers、collectors、schemas、validation、storage、features、strategies、backtest、optimization、reporting 分层。
- 建立第一批纯函数数据契约测试：上市前 -1 占位值隔离、14:35–14:40目标窗口、覆盖率严格小于1%的门禁。
- 从旧的fetch_board_history逻辑中提取lazy-loaded BaoStock provider、日线row normalizer和逐行validator；保留最多3次请求尝试、挂起股票OHLC相同才允许将空volume/amount修复为0的旧规则。
- 建立日线、5分钟、竞价、THS板块日线、成分关系和manifest六份JSON Schema初稿，并在数据契约文档中标明旧CSV与新标准化格式的差异。
- strategy-dev增加实验上下文版本契约，要求固定代码commit、data commit、配置版本及训练/验证/样本外区间。
- 添加 pyproject.toml，明确 Python 3.11+ 与 pytest 配置。

## 未完成 / 禁止误判为完成
- 尚未迁移任何旧脚本的生产逻辑。
- 尚未接入任何外部行情接口。
- 尚未创建或启用新的 GitHub Actions 工作流。
- 尚未删除旧脚本或旧工作流。
- 尚未执行历史回测、参数优化、数据采集或邮件发送。
- 已通过GitHub API重新读取并检查八份JSON Schema均可解析；新增BaoStock socket timeout边界、日线整数成交量校验和上市前-1占位生成器。本地隔离镜像的契约/日线归一化测试10/10通过，但未直接从GitHub分支checkout运行，正式CI仍待建立。旧采集脚本尚未切换到新provider，迁移仍处于并行实现阶段。
- 尚未将任何代码合并到 main。

## 下一步
1. 在 GitHub Actions 保持暂停的前提下，执行本地/隔离测试并检查新包可导入。
2. 为日线、5分钟、竞价、板块日线、成分关系和资金流分别建立字段级 schema。
3. 复核候选归档脚本的跨分支引用、文档和命令引用；未完成复核前不删除。
4. 分模块迁移 provider / collector / validator，并以固定样本与旧逻辑做回归。


## 最近同步
- PR #5、#6、#7均已合并到strategy-dev，只用于同步develop的共享基础模块；没有合并到main。
- 最新develop: cb09457e；最新strategy-dev: c4a0260c；main与data保持原HEAD。
- main的19个workflow文件仍存在；抽查14:40 workflow确认trigger仍为repository_dispatch，没有恢复常规触发。
