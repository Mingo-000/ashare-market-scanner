# 日线采集旧版基线（兼容性对照）

状态：VERIFIED_EXECUTION（旧代码已读取）；尚未完成新旧回归。
对照分支：`main`
旧文件：`fetch_board_history.py`
旧文件blob SHA：`a6675c0416cfef21f06d06665456b199a8ca198e`
读取日期：2026-12-03（北京时间）

> 本文件只记录旧程序当前版本的可见行为，作为结构拆分时的golden baseline。若旧代码更新，必须新建基线版本，不得静默覆盖本记录。

## 1. 运行参数与环境

| 项目 | 旧程序实际值/行为 |
|---|---|
| socket timeout | 模块加载时执行 `socket.setdefaulttimeout(30)` |
| 最大请求尝试 | `MAX_REQUEST_ATTEMPTS = 3` |
| 时区 | `timezone(timedelta(hours=8))` |
| 日期参数 | `AS_OF_DATE`，为空时按北京时间当前日期 |
| 收盘截止 | 无AS_OF_DATE时，当前时间小时>=15取当天，否则取前一自然日 |
| 历史长度 | `HISTORY_DAYS`，默认1，只接受1/10/11/60 |
| 板块参数 | `BOARD`，只接受main_sh/main_sz/star/chinext |
| 请求字段 | date,code,open,high,low,close,volume,amount,tradestatus,isST |
| K线频率 | `frequency="d"` |
| 复权参数 | `adjustflag="3"` |

以上全部为冻结参数。重构不得改变默认值、允许值或计算方式。

## 2. 数据源与股票池

- 数据源：BaoStock（`baostock`）。
- 交易日历：`query_trade_dates`，从TODAY往前180个自然日查询，再截取截止日前已完成交易日。
- 股票池：`query_all_stock(day=dates[-1])`，仅使用所选窗口最后一个交易日的当前股票列表。
- 过滤：`tradeStatus=="1"`；名称包含ST或退的股票排除；按代码正则归入四板块。
- 最小股票数门禁：main_sh=1000、main_sz=900、star=400、chinext=900。
- 逐股历史请求：`query_history_k_data_plus`，日期范围dates[0]至dates[-1]。

不得在本次结构拆分中改变数据源、股票池时点、过滤条件、板块映射、最小数量或请求范围。

## 3. 请求、重试与错误处理

- 每只股票独立请求，最多3次。
- 查询/读取错误进入异常处理；非最后一次失败时先尝试logout，再login。
- 重连失败记录在错误文本中，但仍按原流程继续下一次尝试。
- 退避等待：`min(attempt * 2, 10)`秒。
- 最终失败返回`rows=None`、错误文本和`MAX_REQUEST_ATTEMPTS - 1`。
- 统计超时、重试次数、最慢请求和请求耗时。

provider拆分必须保留字段、参数、重试顺序、返回语义和诊断内容。socket timeout的设置时机（模块加载时）与新provider设置时机不同，属于待核对差异，不可忽略。

## 4. 逐行质量规则

- OHLC字段不能为空，必须可转成float且大于0。
- volume、amount不能为空（停牌修复例外），必须可转成float且不小于0。
- tradestatus只允许"0"或"1"。
- 若tradestatus=="0"，且四个OHLC字段均存在、数值有效：
  - 四个OHLC完全相同：空volume/amount可修复为字符串"0"；
  - OHLC不完全相同：记录`suspended_ohlc_not_identical`异常。
- tradestatus=="1"时，volume/amount为空判无效。
- 旧逻辑**没有**强制volume必须为整数。
- 旧逻辑**没有**对所有交易日增加high/low关系约束。
- 重复日期行不进入有效行；重复行计入重复异常。

## 5. 输出与持久化

- 每板块报告：`output/<BOARD>_baostock_report.json`。
- 日线：`data/boards/<BOARD>/daily/<YYYY-MM-DD>.csv`。
- 股票池：`data/boards/<BOARD>/universe.csv`。
- 日线CSV列顺序固定为：`date,code,name,open,high,low,close,volume,amount,tradestatus`。
- 读取已有文件后合并当前日期范围；如已有记录与新记录冲突，保留已有记录并登记storage conflict。
- 新数据先采集和校验，随后立即持久化；最终报告记录覆盖率、缺失、重复、无效、API错误和存储冲突。
- PASS条件：coverage==1.0、missing_total==0、invalid==0、duplicate_rows==0、errors为空、storage_conflicts为空。

新模块可使用内部标准化对象，但接入旧输出前必须证明列顺序、值精度、字符串格式、合并策略和报告字段完全兼容。

## 6. 已知迁移差异 / 未验收项

| 差异 | 当前状态 | 处理原则 |
|---|---|---|
| 新provider把socket timeout设置在请求时，而旧程序在模块加载时设置 | DISCOVERED_NOT_APPROVED | 先评估副作用和调用时序，不擅自变更旧程序 |
| 新normalizer将字段转换为Python数值类型，旧程序CSV主要保留源字符串 | IN_PROGRESS | 需做精度/序列化golden comparison |
| 新provider延迟import BaoStock，旧脚本模块加载时立即import | DISCOVERED_NOT_APPROVED | 不接入旧入口前先核对启动和依赖行为 |
| 新内部记录增加source/row_status | 设计新增 | 只能作为内部标准化字段，不改变旧CSV |
| 新schema是标准化层结构，不等于旧CSV结构 | 已记录 | 必须使用显式adapter，不覆盖旧格式 |

## 7. 已建立的真实样本fixture

- fixture文件：`tests/fixtures/daily_baostock_2026-12-02.json`。
- 来源：data分支commit `ee3c2996a92e05941d923d076a19d4f63d903c6c`，四个板块各取一条真实日线记录。
- 原始CSV blob SHA记录在fixture metadata中；data分支只读，未修改。
- 对应测试：`tests/test_daily_data_fixtures.py`。测试尚未运行，当前仅完成fixture创建和静态核对。

## 8. 回归验收要求

至少覆盖：
- 正常交易日行；
- 停牌且OHLC相同、volume/amount空；
- 停牌但OHLC不相同；
- OHLC缺失、非数字、非正数；
- volume/amount缺失、非数字、负数及小数；
- tradestatus异常；
- 重复日期；
- API查询失败、读取失败、重连失败和最终失败；
- 1/10/11/60交易日参数边界；
- 四板块股票池映射及最低数量门禁；
- 已有CSV冲突时保留旧记录；
- 输出CSV列顺序、精度和报告字段。

在上述回归完成前，新模块只允许并行开发，不得替换旧入口。
