# 特征公式登记表与固定样本测试基线

版本：1.0  
登记日期：2026-12-05（北京时间）  
适用分支：refactor/quant-research-architecture  
性质：旧代码静态登记 + 离线测试规范；不是策略参数调整或生产切换授权。

> **当前执行状态覆盖（2026-12-07）：** 本文登记的旧分支/历史公式基准仅作审计追溯，不是当前代码来源。正式实现以main中的ashare代码和策略参数配置为准；任何必须使用旧分支版本的例外，须先向用户二次确认。

## 1. 口径总原则

1. 同名指标只有在输入、窗口、单位、截止时点和缺失处理完全一致时才允许共用同一实现。
2. features只计算事实，不判定A/B、不筛选候选、不评分、不发报告。
3. 每项特征必须显式声明窗口和数据截止时点；禁止读取信号日之后的数据。
4. 策略阈值、评分权重属于strategies/config，不属于features。
5. 旧实现中存在差异的公式先保留为不同调用口径，不为追求代码复用强行统一。

## 2. 原子特征公式登记

| ID | 特征 | 公式 | 输入与窗口 | 单位/时点 | 缺失或异常处理 |
|---|---|---|---|---|---|
| F-001 | K线区间 | high - low | 单根OHLC | 价格单位；该bar结束时 | high<=low不可计算 |
| F-002 | 收盘位置 | (close-low)/(high-low) | 单根OHLC | 0–1；该bar结束时 | high<=low不可计算 |
| F-003 | 上影线比例 | (high-max(open,close))/(high-low) | 单根OHLC | 0–1；该bar结束时 | high<=low不可计算 |
| F-004 | 下影线比例 | (min(open,close)-low)/(high-low) | 单根OHLC | 0–1；该bar结束时 | high<=low不可计算 |
| F-005 | 实体比例 | abs(close-open)/(high-low) | 单根OHLC | 0–1；该bar结束时 | high<=low不可计算 |
| F-006 | MA-N | 最近N个收盘价算术平均 | N个已完成收盘价 | 价格单位；明确截止日期 | 样本不足或非正窗口不可计算 |
| F-007 | 信号时点MA5 | (此前4个完整日收盘价之和 + 信号时点价格)/5 | 4个完整日收盘价 + 信号bar/时点价 | 价格单位；14:40或日线收盘 | 必须明确传入前4日，不包含未来日线 |
| F-008 | MA5乖离率 | (信号价格/MA5 - 1)*100 | F-007 | 百分比；同信号时点 | MA5<=0不可计算 |
| F-009 | 单日成交量比 | 当日成交量/前一交易日成交量 | 两个交易日或时点累计量/昨日全天量 | 倍数；由调用者标注分子截止时点 | 分母<=0不可计算 |
| F-010 | 昨量/此前3日均量 | 前一交易日成交量 / 前一交易日前3个交易日成交量均值 | 连续4个已完成交易日的成交量，最后一个为前一日 | 倍数；信号日之前 | 前3日均量<=0不可计算 |
| F-011 | N日区间幅度 | (窗口最高价-窗口最低价)/窗口收盘价均值*100 | N个已完成交易日的high/low/close | 百分比；窗口截止日明确 | 样本不足或收盘均值<=0不可计算 |
| F-012 | 日收益率 | (当日收盘/前日收盘-1)*100 | 两个连续交易日收盘价 | 百分比；日线收盘后 | 前收<=0不可计算 |

## 3. 各业务路径当前实际口径（不可混用）

### 3.1 14:40正式扫描
代码基准：task/afternoon-1440-strategy 分支的 scan_four_boards_afternoon.py；参数基准为同分支 config.json。

- 目标bar：14:40；盘中窗口为当日开盘至14:40（含目标bar）。
- 当日累计量：目标时间前（含14:40）所有5分钟bar成交量之和；非STAR板块乘100换算为股，STAR乘1。该换算是Tencent供应商单位适配，不是通用features规则。
- 当日量比：上述已换算累计量 / 前一交易日全天成交量；参数范围1.1–3.5。
- 昨量收缩：前一交易日全天成交量 / 前一交易日前3个交易日全天成交量均值；上限0.85。
- MA5：此前4个完整日收盘价 + 14:40目标价格，除以5；乖离率0%–6%。
- K线：以当日开盘、截至14:40最高/最低、14:40价格计算上/下影线和收盘位置。
- 上影线比例<=0.45；要求14:40价格高于当日最低价。
- A/B形态：此前5个完整交易日；A要求前5日末收盘低于首日收盘、最近2日平均量低于此前3日平均量，且14:40收盘位置>=0.60。B要求前5日区间幅度<=12%、最近2日平均量低于此前3日平均量、14:40价格>=前5日收盘均值，且收盘位置>=0.70。
- 基础条件另含阳线（14:40价>当日开盘）及14:40价>前收。
- 100分评分只对A/B通过者排序：形态30、成交量25、MA5位置20、K线质量15、价格位置10。该评分不是概率，也不改变硬条件。

### 3.2 15:30收盘扫描
代码基准：main 分支 scan_four_boards_daily_close.py；当前实际主板交集逻辑：
- 只对沪市主板、深市主板构建收盘候选及次日竞价池。
- 必须先收盘涨停；收盘涨停股进入limit_up_pool。
- 当日量比=当日全天成交量/前一交易日全天成交量；参数1.1–3.5。
- 昨量收缩、MA5、上影线和A/B前5日形态公式与代码中登记值一致，但分子时点是当日收盘。
- A/B通过者与收盘涨停取交集，作为策略候选；仅涨停未通过A/B者仍保留在次日竞价观察池。
- 此路径使用日线OHLCV，不可拿14:40盘中累计量比替代。

### 3.3 replay_daily_v2历史回放
代码基准：refactor/quant-research-architecture 分支 replay_daily_v2.py。
- 当日量比=信号日全天成交量/前一交易日全天成交量，是日线历史代理，不等价于14:40量比。
- 昨量收缩=前一日成交量/此前3日均量；MA5以此前4日收盘价+信号日收盘价计算。
- K线影线和收盘位置使用信号日完整日线。
- 硬条件目前含阳线、收盘高于前收、量比1.1–3.5、昨量收缩<=0.85、MA5乖离0–6%、上影线<=0.45、收盘高于最低价。
- A/B窗口均为前5个完整交易日；A/B公式与14:40/15:30主体相近。
- 历史回放自有评分：收盘位置20、量比15、MA5偏离15、缩量15、实体10、A/B各5。不得替换成14:40的100分评分。

### 3.4 optimize_daily_v3参数优化
代码基准：refactor/quant-research-architecture 分支 optimize_daily_v3.py。
- 个股特征仍使用日线全天量比、昨量收缩、MA5乖离、上影线、收盘位置、前5日区间、日收益。
- A/B标签在build_events中生成；候选硬过滤、市场/板块过滤、路径限制在selected_by_day中完成。
- 市场广度：当日上涨股票数/有有效日收益股票数*100。
- 收益中位数/均值：四板块有效个股日收益分布；当前实现偶数样本取排序后中间偏上的值（index=len//2），不是统计学偶数中位数的两数平均。
- 板块量比：有效个股成交量比的算术平均。
- 板块成交额变化：当前实现先累加当日有记录股票的成交额；前一日成交额只累加其中同时有前日记录的股票，再按(当日成交额/前日成交额-1)*100计算。因此两边覆盖集合可能不完全相同，不能将其描述为严格同一股票池金额变化；迁移时应先决定是原样兼容还是另立修正规则，未经批准不改变旧口径。
- 板块5日趋势：当索引位置至少达到第5个交易日时，逐日计算最近5个交易日的板块个股收益中位数，再对实际得到的中位数取平均；若某日无有效收益则该日不进入平均，若不足5日则为0。当前中位数采用排序后index=len//2的上中位数。
- 总市场量比：四板块有效个股量比的算术平均。
- 参数profile评分和回测目标函数属于optimization/backtest，不是基础features。

## 4. 已确认参数登记（只登记，不修改）

14:40正式策略 config.json：
- yesterday_volume_ratio_max = 0.85
- ma5_deviation_min/max = 0 / 6
- close_position_a_min/b_min = 0.60 / 0.70
- upper_shadow_ratio_max = 0.45
- b_range_max_pct = 12
- lower_shadow_ratio_min = 0（代码实际要求close>low，不使用正比例门槛）
- today_vs_prevday_min/max = 1.1 / 3.5
- max_candidates=50；history_days=30（采集/运行配置，不是特征公式）

main 收盘扫描config使用同名参数；迁移时仍须按对应代码版本逐项核对，不把config文件名相同当成口径相同。

## 5. 固定合成样本（Golden Fixtures）

所有数值为人为构造，不代表真实股票或历史行情。测试不得联网、不得读取云端生产数据。

### Fixture P1：单根K线
输入：open=10.0, high=12.0, low=9.0, close=11.4。
预期：
- range=3.0
- close_position=0.8
- upper_shadow_ratio=0.2
- lower_shadow_ratio=1/3
- body_ratio=1.4/3

### Fixture P2：MA5与乖离
此前4个收盘价：[8, 9, 10, 11]；信号价格=12。
预期MA5=10；乖离率=20%。

### Fixture V1：量比
当日量=120；前日量=100。
预期量比=1.2倍。

### Fixture V2：昨量收缩
按时间顺序的最近4个已完成日成交量：[50, 60, 70, 80]，其中最后一个为前一交易日。
预期此前3日均量=60；昨量收缩=80/60=1.3333333333倍。

### Fixture R1：前5日区间幅度
high=[11,12,11.5,12.5,12]；low=[9,9.5,10,10,10.5]；close=[10,10.5,10.8,11,11.2]。
预期最高=12.5、最低=9、收盘均值=10.7；区间幅度=3.5/10.7*100。

### Fixture E1：边界与异常
- high==low：K线比例特征不可计算，必须明确报错/缺失，不可生成inf或nan。
- MA样本不足：不得静默缩短窗口。
- 分母成交量为0：量比不可计算，不得返回0或无穷。
- 前收/均价为0或负数：对应比率不可计算。
- 输入包含NaN/inf：拒绝输入。

## 6. 固定样本回归矩阵

| 测试层 | 输入 | 核对项 | 当前阶段 |
|---|---|---|---|
| 原子K线特征 | P1 | 区间、实体、上下影线、收盘位置 | 本次实现 |
| MA/乖离 | P2 | MA5和乖离率 | 本次实现 |
| 成交量 | V1/V2 | 量比、昨量/前三日均量 | 本次实现 |
| B形态区间基础值 | R1 | 5日最高/最低/收盘均值及区间幅度 | 本次实现 |
| 14:40盘中数据归一 | 固定bar列表+板块单位因子 | 截止时点、bar过滤、供应商单位换算 | 后续独立适配测试 |
| A/B策略 | 固定5日历史+信号bar | A/B标签及每项硬条件 | 公式核对后再迁移 |
| 15:30收盘交集 | 固定主板日线样本 | 涨停池、A/B交集、次日竞价池 | 策略层阶段 |
| 市场广度 | 多股票固定横截面 | 上涨占比、中位数、量比、成交额变化、5日趋势 | 市场特征阶段 |
| 回测/优化 | 固定事件序列 | 事件标签、成交路径、收益与评分 | 不属于本次原子特征迁移 |

## 7. 迁移验收标准

- 原子特征测试必须100%通过。
- 对照旧脚本时必须使用同一输入数据、同一窗口和同一单位；输出数值允许的浮点误差仅用于舍入误差，不允许公式差异。
- 不得把策略阈值写进features函数。
- 不得在features层读文件、访问网络、读取系统当前时间或写结果文件。
- 未完成14:40、15:30和回测三条路径的独立对照前，不得替换旧evaluate/classify函数。
- 本文件中的旧实现事实是代码登记，不代表所有旧公式都已获最终策略规则确认。

## 8. 市场与板块横截面特征（optimize_daily_v3兼容口径）

| ID | 特征 | 当前旧代码公式/行为 | 空样本默认值 |
|---|---|---|---|
| M-001 | 上涨广度 | 有效日收益中严格大于0的股票数 / 有效日收益股票数 × 100 | 0 |
| M-002 | 收益上中位数 | 排序后取 index=len//2；偶数样本取中间偏上的值 | 0 |
| M-003 | 收益算术均值 | 有效个股日收益的算术平均 | 0 |
| M-004 | 板块量比均值 | 有效个股当日量比的算术平均 | 1 |
| M-005 | 板块成交额变化（legacy） | (当日成交额合计 / 前日成交额合计 - 1) × 100；旧代码两侧合计的股票覆盖集合可能不同 | 0（前日合计<=0） |
| M-006 | 五日板块趋势（legacy） | 最近5个交易日各自的有效个股收益上中位数，再对非空日中位数求平均 | 0（不足5个交易日或窗口内全空） |
| M-007 | 四板块市场量比 | 四板块有效个股量比合并后的算术平均 | 1 |
| M-008 | 四板块市场收益统计 | 合并四板块有效个股日收益后计算M-001至M-003 | 依各项空样本规则 |

实现位置：ashare/features/market_breadth.py。该模块只接收已由上游完成股票池归属、日期对齐和有效性筛选的数值序列；不负责加载CSV、合并股票池或判定有效记录。

### 固定合成样本 MB1
- 收益序列：[-1, 0, 2, 4]；上涨广度=50%；上中位数=2；算术均值=1.25。
- 量比序列：[1.0, 1.5, 2.0]；均值=1.5；空序列默认=1。
- 五日日收益分布：[[1,3], [], [-2,2], [0], [4,8,9]]；每日上中位数为[3, 空, 2, 0, 8]；趋势=(3+2+0+8)/4=3.25。
- 成交额兼容样本：当日合计输入[100,50]，前日合计输入[100]；旧公式结果=50%。该例故意体现两侧覆盖集合不一致，不能解释为同一股票池成交额增长。


## 9. A/B五日形态纯策略规则（2026-12-05）

A/B形态使用信号日前最近5个完整交易日，窗口顺序为旧→新；信号日价格/收盘位置单独传入。

- A弱势条件：第5日收盘价 < 第1日收盘价；不要求5日逐日连续下跌。
- 共同缩量条件：最近2个交易日成交量均值 < 前3个交易日成交量均值。
- A标签：A弱势条件、共同缩量条件同时成立，且信号日收盘位置 >= A阈值（14:40/15:30/replay/optimizer当前代码为0.60）。
- B区间幅度：(前5日最高价 - 前5日最低价) / max(前5日收盘价均值, 0.01) × 100。
- B标签：B区间幅度 <= B阈值（当前代码12%）、共同缩量条件成立、信号日价格 >= 前5日收盘价均值，且信号日收盘位置 >= B阈值（当前代码0.70）。
- A/B可同时成立，不互斥。A/B纯函数只返回形态标签及必要中间事实，不应用阳线、昨收、量比、MA5、影线、涨停、板块/市场过滤、评分或候选数量等各任务独立规则。
- 14:40的信号日K线来自14:40目标时点；15:30/replay/optimizer来自完整日线。只有五日历史窗口及形态比较本身可复用，信号日输入时点仍由调用方明确传入。
- ashare/strategies/patterns.py 是本次纯策略实现；tests/unit/test_ab_patterns.py 使用合成样本验证。旧脚本尚未切换到新函数。

### 固定合成样本 AB1
此前收盘价[10.0,9.8,9.7,9.6,9.5]，成交量[100,100,100,80,80]，最高价[10.2,10.0,9.9,9.8,9.7]，最低价[9.8,9.6,9.5,9.4,9.3]，信号价9.8、收盘位置0.8。
预期：前五日均价9.72；区间幅度=(10.2-9.3)/9.72×100；共同缩量为真；A、B标签均为真。


## 10. 14:40专属100分排序公式（策略评分，不是基础特征）

实现目标：ashare/strategies/scoring.py::score_afternoon_1440。仅用于14:40正式策略中已通过A/B资格的候选排序，不代表胜率/成功概率，不改变候选资格。不得用于15:30、replay_daily_v2或optimize_daily_v3。

- 形态分：A+B同时通过30；仅A 26；仅B 24；均未通过0。
- 成交量分：25 × max(0, 1 - abs(量比-2.0)/1.5)。
- MA5分：20 × max(0, 1 - abs(MA5乖离率-2.0)/4.0)。
- K线质量分：阳线5分（收盘>开盘）；上影线分=5×max(0,1-上影线比例/0.45)；反弹分=2.5（收盘>最低价）；下影线分=2.5×max(0,1-下影线比例/0.5)。
- 价格位置分：10 × min(1,max(0,收盘位置))。
- 五个分项先分别round到2位小数，再相加并round到2位小数得到总分。
- 量比、MA5乖离、上影线比例、收盘位置任一缺失时，所有评分字段返回None；其他有效输入必须为有限数。
- replay_daily_v2另有收盘位置20、量比15、MA5偏离15、缩量15、实体10、A/B各5的评分；optimize_daily_v3按多个profile加权。这两套评分均不复用本函数。

### 固定合成样本 SC1
A/B均通过；量比2.0；MA5乖离2.0%；上影线0；收盘位置0.8；收盘11、开盘10、最低9、下影线比例0.25。预期分项：形态30、成交量25、MA5 20、K线13.75、价格8；总分96.75。


## 11. 四条正式路径的A/B旧公式对照结论（2026-12-05）

已静态核对以下四个旧实现，并将四个路径名称纳入 `tests/unit/test_ab_patterns.py` 的固定样本等价测试：

| 正式路径 | 旧实现来源 | A/B历史窗口 | 信号日输入 | 对照结论 |
|---|---|---:|---|---|
| 14:40盘中扫描 | `task/afternoon-1440-strategy:scan_four_boards_afternoon.py` | 前5个完整日 | 14:35–14:40目标bar价格/收盘位置 | 五日A/B数学公式一致 |
| 15:30收盘交集 | `scan_four_boards_daily_close.py:evaluate` | 前5个完整日 | 当日完整日线 | 五日A/B数学公式一致 |
| 历史回放 | `replay_daily_v2.py:classify_day` | 前5个完整日 | 当日完整日线 | 五日A/B数学公式一致 |
| 参数优化 | `optimize_daily_v3.py:build_events` | 前5个完整日 | 当日完整日线 | 五日A/B数学公式一致 |

共同公式：A以第5日收盘低于第1日收盘、最近2日均量严格小于前3日均量、信号收盘位置达到A阈值为条件；B以五日区间幅度、同一严格缩量条件、信号价格不低于五日收盘均值、收盘位置达到B阈值为条件。B区间旧实现分母为 `max(五日收盘均值, 0.01)`；真实有效股票日线均价为正且远大于0.01时，与共享正均价公式一致。共享函数对非正均价直接拒绝，属于异常输入保护，不改变有效行情口径。

**不可合并的边界：**
- 14:40的目标bar与15:30/replay/optimizer的完整日线不是同一信号输入；不能在公共函数内自行取数或推断时点。
- 14:40、15:30的基础过滤、涨停处理、评分、候选排序和报告仍由各自调用方负责。
- replay评分与optimizer profile评分保持独立，不能接入14:40评分。
- 15:30 workflow采集四板块日线，但当前收盘A/B与涨停交集只对沪深主板执行；这不代表策略覆盖四板块。
- 旧 `scanner.py` 的A/B不是上述五日规则：A使用近8日窗口（至少5日）及末3日均量对首3日均量；B使用近10日窗口（至少6日）及10日区间、3日对3日缩量。该旧实现不得接入五日公共函数，也不得被误记为当前四条正式路径之一。

本次测试只验证相同五日输入下的A/B标签和中间事实；不构成各路径完整扫描结果回归。所有旧入口继续保留，尚未切换调用。


## 12. 14:40评分纯函数验证状态（2026-12-05）

`ashare/strategies/scoring.py::score_afternoon_1440` 已在PR验证Run [47470046392](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47470046392)所覆盖的84项离线测试中通过。旧实现来源为 `task/afternoon-1440-strategy:scan_four_boards_afternoon.py::score_record`。

- 保留旧公式：形态30/26/24/0；量能25；MA5位置20；K线质量15；价格位置10。
- 保留每个分项先round(2)，总分对已舍入分项求和后round(2)。
- 任一必需输入（量比、MA5乖离、上影线比例、收盘位置）缺失时，所有评分字段均为None。
- 阳线、收盘高于最低价、下影线比例仍按旧record字段语义计算；缺省值保持0。
- 新函数拒绝非有限数值，属于异常输入保护；有效有限输入与旧公式一致。
- 该评分只属于14:40路径；不得复用到15:30、replay或optimizer。当前未接入旧入口。
undefined

## 13. A/B日线record适配契约（2026-12-05）

`ashare/strategies/adapters.py::evaluate_ab_daily_rows` 接收按时间旧→新排列的5条OHLCV映射记录，并显式接收信号价、收盘位置及A/B阈值。字段映射为 `close`、`volume`、`high`、`low`；不自动补齐窗口、不排序、不推断信号日期，也不应用任务基础过滤。

首个调用方为重构分支 `scan_four_boards_daily_close.py:evaluate`。调用方负责从历史DataFrame取出 `prior.tail(5)`，传入完整日线收盘价与收盘位置；适配器只转交公共A/B数学规则。14:40目标bar、replay及optimizer尚未切换。旧record顺序、数据截止时点和各路径的过滤条件必须由调用方保证。


## 14. 15:30收盘策略A/B调用验证

重构分支 `scan_four_boards_daily_close.py:evaluate` 已调用 `evaluate_ab_daily_rows`。PR验证Run [47470710347](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47470710347)通过，包含完整evaluate固定样本：A与收盘涨停交集、涨停但A/B未通过、非涨停排除。该验证确认A/B公共函数接入没有改变这三类筛选结果；不代表真实市场全量回测或生产邮件验收。


## 15. 参数优化路径A/B适配契约

优化器 `build_events` 使用公共五日A/B函数，阈值保持A close-position >=0.60、B close-position >=0.70、B prior-range <=12.0%。A/B仅作为事件字段输出，不在 `build_events` 阶段排除非形态事件；`selected_by_day` 仍按配置的 `either`、`A`、`B`、`none` 模式后置筛选。事件生成、涨停/次日开盘路径、事件评分、参数池和训练/样本外切分不属于公共A/B函数。


## 16. Optimizer market-context integration
- `optimize_daily_v3.py:build_context` now delegates market/board breadth, upper median, arithmetic return mean, mean individual volume ratio, and five-session board trend calculations to `ashare.features.market_breadth`.
- Preserved stock-record cohorts, validity gates, upper-middle median for even samples, empty defaults, and the rule that sessions without valid returns are skipped in the five-session trend.
- Preserved the legacy board amount-change calculation exactly: current amount sums all valid current-day rows, while prior amount sums only rows with a previous-day record; the cohorts can differ. The helper receives separate totals and does not reconcile them.
- Validation Run 47474962307 passed on CPython 3.11.18: compileall and all 104 offline unit tests passed. New fixtures cover board/market metrics, empty-board defaults, and the differing amount-change cohorts.
- Optimizer main, real data, backtests, parameter searches, reports, and production workflows were not run or changed.


## 17. Optimizer event feature integration
- `optimize_daily_v3.py:build_events` now reuses shared daily-price features for signal-time MA5, deviation, candle close-position/upper-shadow and daily return, plus shared volume-ratio and prior-three-session contraction features.
- Preserved the full-day signal cutoff, prior-four-closes-plus-signal MA5, prior-three-volume window, event fields, A/B labels, limit-up/next-open path and return proxies. No intraday 14:40 volume semantics were introduced.
- Validation Run 47475149891 passed on CPython 3.11.18: compileall and all 104 offline unit tests passed; optimizer event fixture asserts the migrated feature outputs.


## 17. Optimizer event-level feature reuse
- `optimize_daily_v3.py:build_events` uses shared pure functions for signal-time MA5, MA5 deviation, candle close position and upper shadow, daily volume ratio, prior-day/prior-three-session contraction, daily return, and shared A/B pattern evaluation.
- Static comparison with the main-branch implementation confirms the same full-day signal row, previous-four-closes-plus-signal MA5, prior-day volume denominator, prior-three-session shrink window, and close-to-close return. Event eligibility, limit-up next-open proxy, holding-period result fields and downstream pattern filtering remain unchanged.
- Added a regression fixture for zero volume within the prior-three window when the average remains positive; the caller falls back to the legacy arithmetic.
- Validation Run 47475251290 passed on CPython 3.11.18: compileall and all 105 offline unit tests passed.
- No optimizer main, market-data access, backtest, parameter search, or production workflow was executed.
