# 15:30 同日股票池修复｜活动任务台账

基线：`main` @ `55c2d3fd301f8fc98841b1500f0b8d3f29dfb4bc`
分支：`fix/1530-same-day-universe-20261214`

## 目标
15:30任务必须使用采集日当日四板块股票池。云端不存在该日期的完整有效快照时，先按该日期采集、校验并保存；存在有效快照时直接复用。不得回退到未来日期或其他日期股票池。

## 实施范围
- `.github/workflows/four-board-daily-close.yml`：准备阶段执行同日股票池 ensure；主分支使用云端正式数据根，非main分支使用Run隔离目录；四板块采集、涨停池和分析统一读取同一股票池根目录。
- `ashare/collectors/preparation/universe.py`：按日期校验并复用已提交快照；缺少快照时调用BaoStock采集；保存四板块日快照、Manifest和当前股票池视图。
- `ashare/collectors/preparation/suspension_calendar.py`：官方日期有效停牌过滤后同步Manifest计数，并保证同日重复执行不丢失停牌排除审计。
- 单元测试覆盖已有快照复用、缺失快照采集保存和停牌审计幂等。

## 验收边界
- 不使用未来快照，不跨日期回退。
- 同一交易日期快照以Manifest为提交标记；已提交快照校验失败时停止，不静默覆盖。
- 当前分支未执行云端采集、正式邮件、外部归档或生产数据写入。
- 自动化单元测试尚未执行；需在本分支运行15:30 Workflow的`validation_only=true`后确认。
- 合并main须另行取得用户明确批准。
