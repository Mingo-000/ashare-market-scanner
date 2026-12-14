# 15:30 BaoStock同日股票池修复｜活动任务台账

基线：`main` @ `55c2d3fd301f8fc98841b1500f0b8d3f29dfb4bc`
分支：`fix/1530-same-day-universe-20261214`

## 目标
15:30正式链路采用明确的数据源分工：BaoStock负责四板块股票池及交易日历；腾讯负责日线行情。股票池按目标采集日获取并保存到云端对应日期目录；日线采集只接受日期完全匹配且来源标记为BaoStock的股票池，不跨日期回退。

## 实施范围
- `ashare/collectors/preparation/universe.py`：恢复BaoStock登录、交易日历、`query_stock_basic` 和 `query_all_stock(day=...)`；如果目标日期已有完整且来源正确的BaoStock快照，则校验后直接复用并恢复当前视图，避免重复登录和重复采集；否则采集并保存。按目标日期识别四板块成员，校验上市日期、退市日期、证券类型、代码重复、名称及板块最低数量；保存 `universe/daily/YYYY-MM-DD/` 四板块CSV与Manifest，并更新当前股票池视图。
- `.github/workflows/four-board-daily-close.yml`：15:30的 `prepare-universe` 阶段调用现有 `runner --task universe-refresh --trade-date`，将BaoStock同日股票池写入与日线采集共享的数据根目录；之后执行日期有效的官方停牌排除。
- `ashare/collectors/tencent_daily.py`：日线采集器只读取目标日期精确匹配且Manifest来源为 `BaoStock query_all_stock` 的股票池；缺失、日期不符或来源不是BaoStock时立即失败。
- `tests/unit/test_universe_mapping.py`：恢复BaoStock四板块映射、股票池过滤和历史日期成员资格测试。
- `tests/unit/test_tencent_daily_collector.py`：覆盖精确日期BaoStock快照读取、跨日期快照拒绝和腾讯来源快照拒绝。
- 停牌排除仍由项目内有日期效力的官方公告登记表执行，不改变股票池提供方。

## 数据源边界
- 股票池：BaoStock。
- 日线行情：腾讯。
- BaoStock的 `query_all_stock(day=目标日期)` 是日期对应成员资格来源；`query_stock_basic` 提供证券类型、上市日期及当前状态辅助校验。
- 不再扫描腾讯股票代码区间，也不依赖腾讯报价接口发现股票池。

## 验收边界
- 代码和测试已更新到独立分支。
- 自动化测试已补充同日BaoStock快照幂等复用用例，尚未执行；真实BaoStock同日采集尚未执行。
- 未运行云端正式股票池采集、15:30日线采集、正式邮件或外部归档。
- 未修改main；合并须另行取得用户明确批准。
