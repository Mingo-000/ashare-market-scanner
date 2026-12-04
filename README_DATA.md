# A-share authoritative data branch

This branch owns raw market data, data collectors, and collection-side schemas. Analysis, reporting, and strategy logic live in their dedicated branches; scheduled orchestration remains outside this data branch.

- 2026-06-01 to 2026-12-02: 126 trading days.
- Stock daily: 4 boards, 504 CSVs, 5,032 stocks; source reports show 100% coverage.
- THS board daily: 465 CSVs (90 industries + 375 concepts), 126 trading days; AKShare-only report shows 100% coverage.
- THS membership: 216 of 465 JSONs (46.45%), **partial**, not daily point-in-time snapshots.
- Capital flow: not collected. Eastmoney sector history: not verified / not included.

Rules: preserve historical files; daily updates append new trading-date files only; validate before accepting; do not overwrite historical dates. Workflows must be separately tested before switching to this branch.

See DATA_MANIFEST.json. Source snapshot: test/ths-source-failover @ 50d8b5ca3d77de4767194f6feb822f7af152ef82.


## 数据采集程序（分支内维护）

采集程序与权威原始数据统一保存在本分支。当前迁入：

- `fetch_board_history.py`：四板块日线增量/历史采集。
- `collect_market_context_history.py`：行业、概念等市场上下文历史采集（数据源及数据集仍需按契约拆分）。
- `repair_chinext_history_gaps.py`：创业板历史日线缺口修复。
- `fetch_intraday_snapshot.py`：盘中报价快照；它不是5分钟K线。
- `collect_tencent_5m.py`：四板块腾讯原生5分钟原始数据采集，按交易日保存到 `data/boards/<board>/intraday_5m/`。
- `collect_daily_auction.py`：只采集前一交易日沪深主板收盘涨停股的09:25最终开盘竞价结果及成交量；不保存逐分钟快照。

依赖清单：`requirements.txt`。

### 5分钟数据说明

5分钟数据保存原始成交量字段，不在采集阶段做策略计算或评分；科创板与其他板块的成交量单位分别在元数据中标注为股/手。时间戳保留数据源原值并使用北京时间。当前采集脚本尚未完成真实接口运行和字段验收，因此新生成数据不得自动视为正式验收数据。

### 边界

本分支只负责采集、原始数据落盘、采集状态及数据质量所需元数据。不得在此分支执行A/B选股、评分、报告排版、邮件推送、回测或参数优化。所有正式工作流仍按项目暂停规则保持停用，迁移本身不启动任务。


### 任务1：开盘竞价结果采集（需求已收敛）

- 股票池：前一交易日沪深主板收盘涨停股。
- 采集时点：09:25最终撮合结果；程序在北京时间09:26后运行。
- 每只股票只保存一条最终结果，不保存09:20、09:21、09:22、09:23、09:24逐分钟快照，也不保存09:26连续交易时段数据。
- 原始数据文件：`data/auction_daily/<YYYY-MM-DD>.csv`；股票池快照：`<YYYY-MM-DD>_pool.csv`；采集状态：`<YYYY-MM-DD>_report.json`。
- 保留数据源原始字段，避免在采集阶段改写成交量单位或计算竞价策略指标。分析、涨幅门槛、评分和推荐均由 `analysis` 分支负责。
- 若数据源没有返回明确的09:25行，标记缺失，不用09:26行冒充09:25最终撮合结果。


任务1程序版本：`collect_daily_auction.py` 最新修改提交 `ffe2246607131d136195fec0d95459099a6291e9`。真实数据源字段和09:25行返回情况仍待独立验收。


### 5分钟采集股票池兼容修正

- `collect_tencent_5m.py` 优先读取 `data/boards/<board>/universe.csv`。
- 若某板块没有独立股票池文件，则从该板块最新一份日线CSV生成股票池，避免只有沪市主板存在 `universe.csv` 时其他板块采集直接失败。
- 此修正已提交；仍需在云Runner上做四板块只读/小样本接口测试后，才能作为正式采集入口。

## 测试

- `tests/test_auction_final_only.py`：验证仅保留09:25最终撮合行，09:24和09:26不会被当作竞价结果。
- 测试文件已提交，尚未在云Runner或CI执行；不能视为已通过验收。
