# 09:25竞价数据契约（设计草案）

状态：`DRAFT / TODO_OR_BLOCKED`  
日期：2026-12-05（北京时间）  
依据：`docs/AUCTION_0925_MODULE_AUDIT.md`、`docs/DAILY_AUTOMATION_LEDGER.md`、现有AKShare与Meoz代码。  
范围：只定义原始输入、标准化字段和数据质量边界；不定义尚未确认的买入条件、评分权重或生产workflow。

## 1. 核心时间语义

必须分开保存以下三个时间，不得混为一谈：

| 字段 | 含义 | 当前状态 |
|---|---|---|
| `business_signal_time` | 策略所代表的交易所业务时点，如09:25最终撮合 | 用户目标时点为09:25 |
| `source_timestamp` | 数据源实际返回的时间标签，如09:26 | AKShare可返回09:26补充行；其最终撮合语义尚未在本项目验证 |
| `available_at` / `collected_at` | 该记录实际可被系统取得/采集的北京时间 | 必须由运行时记录，不得预设为09:25 |

Meoz历史脚本将09:20–09:24逐分钟快照与单独的09:25最终撮合API结果分开。当前AKShare采集器保留09:15–09:25及可选09:26源行，但没有证据证明09:26行与Meoz的09:25最终撮合字段完全等价。因此：

- 09:26记录先标记为`provider_supplement`，不能静默改写为`final_match`。
- 只有来源级字段/时点验证通过后，才允许建立AKShare的最终撮合映射。
- 报告生成时间必须晚于所有必要数据的实际`available_at`；不能要求系统在数据尚未可用时发送09:25最终撮合报告。

## 2. 标准化原始观察记录

建议一条股票/一个源时间点一行；原始字段必须完整保留。

| 字段 | 含义 | 约束 |
|---|---|---|
| `trade_date` | 竞价交易日 | YYYY-MM-DD |
| `signal_date` | 对应前一交易日 | YYYY-MM-DD |
| `board` | `main_sh` / `main_sz` | 当前task1股票池为沪深主板 |
| `code`, `name` | 股票代码、名称 | 代码统一为6位字符串，另保留原始代码 |
| `source`, `source_version` | 数据来源和版本 | 不同来源不可混成同一来源 |
| `source_timestamp` | 数据源原始时间标签 | Asia/Shanghai；保留原字符串 |
| `business_signal_time` | 该记录代表的业务时点 | 未确认时留空，不按source_timestamp推断 |
| `record_type` | `provider_minute_row` / `final_match` / `provider_supplement` | 必须区分分钟行情与最终撮合 |
| `price`, `change_pct` | 价格、涨幅 | 原始值与标准数值分开保存 |
| `volume`, `volume_unit` | 成交/匹配量及单位 | AKShare公开文档标注成交量单位为手；Meoz量字段也是手 |
| `amount`, `amount_unit` | 成交/匹配金额及单位 | Meoz字段明确为人民币元；AKShare成交额单位须在本项目源数据核验后登记 |
| `unmatched_volume`, `unmatched_volume_unit` | 未匹配量 | Meoz字段单位为手；AKShare当前接口没有已确认等价字段 |
| `unmatched_side` | 未匹配方向 | 只接受来源明确给出的方向；不从正负数自行推断 |
| `turnover_rate_pct` | 竞价换手率 | 保留源字段和单位 |
| `auction_to_prevday_volume_pct` | 竞价量相对前日成交量 | 只在来源明确提供/可复算时填写 |
| `raw_fields_json` | 原始行字段 | 不丢弃供应商字段 |
| `row_status`, `error` | 行级质量状态和原因 | 数据异常不等同于策略失败 |
| `collected_at`, `available_at`, `run_id` | 采集/可用时间及运行标识 | 北京时间；按run隔离 |

### 已知来源映射

**AKShare `stock_zh_a_hist_pre_min_em`：**
- `时间` → `source_timestamp`
- `开盘/收盘/最高/最低/最新价` → 对应原始价格字段
- `成交量` → `volume`，单位手
- `成交额` → 暂保留原值；单位在本项目验证前标记`UNVERIFIED`
- 不映射未匹配量/方向，也不把09:26行映射为最终撮合。

**Meoz历史接口：**
- `daily_auc_detail`：09:20–09:24分钟记录，`m_price`、`auc_pct_chg`、`auc_vol`、`auc_amt`、`um_vol`、`um_side`、`auc_turnover_rate`、`auc_to_pre_vol_pct`。
- `daily_auc`：单独的09:25最终撮合字段，`m_price`、`open_bid_pct`、`auc_amt`、`auc_vol`、`um_vol`、`auc_turnover_rate`、`auc_to_pre_vol_pct`等。
- Meoz量单位为手，金额单位为人民币元；未匹配量是数量及方向，不是资金净流入。

## 3. 股票池契约

股票池必须单独版本化，不得只在观察记录中隐式体现。

| 字段 | 含义 |
|---|---|
| `trade_date` | 竞价日 |
| `signal_date` | 前一交易日 |
| `board`, `code`, `name` | 沪深主板股票身份 |
| `pool_source` | `previous_day_all_limit_up` 或 `historical_replay_candidates` |
| `previous_close`, `signal_close`, `limit_price` | 前日价格及涨停判断依据 |
| `limit_rule_version` | 涨停幅度/特殊交易制度判定版本 |
| `pattern_A`, `pattern_B` | 如来源有此标签则保留；不可默认作为当前实时池过滤条件 |
| `pool_status`, `pool_reason` | 纳入/排除状态与原因 |
| `universe_version`, `source_data_version` | 股票池及源数据版本 |

现状差异：
- 当前AKShare实时采集器按前一交易日沪深主板日线构造全部收盘涨停池，并排除ST/退市名称。
- 历史Meoz脚本读取回放候选CSV，再按主板及`limit_up_close=true`筛选；它不是同一个全量股票池。
- 当前采集器用固定10%乘以前收盘计算涨停价；这项规则需要对新股无涨跌幅限制、特殊交易制度等情况做显式处理/排除，不能默认为全市场恒定10%。

在完成点时股票池核对前，不允许把两种池子的历史数据拼接成同一回测样本。

## 4. 数据状态与策略状态分离

建议使用独立字段：

- 数据状态：`COMPLETE`、`PARTIAL`、`MISSING`、`SOURCE_ERROR`、`NOT_ATTEMPTED`、`UNSUPPORTED_FIELD`。
- 策略状态：`PASS`、`FAIL`、`NOT_EVALUATED`。
- `auction_change_pct > 3`：按用户确认的初始硬门槛标记`HARD_SKIP_OVER_3_PERCENT`，不进入正文推荐。
- `auction_change_pct <= 3`：只表示允许进入后续判断，不代表策略通过。
- 数据不完整或来源字段不支持时，策略状态应为`NOT_EVALUATED`，不得记为FAIL或填造分数。

全池CSV必须保留所有池内股票，包括硬门槛排除、策略未通过、数据缺失、请求失败和未尝试记录，并带明确原因。邮件正文只展示策略通过者及竞价专属分数。

## 5. 尚未确认/不得自行实现的项目

1. 09:25最终撮合数据是否允许使用09:26到达的供应商补充行，以及报告期望发送时点。
2. task1当前股票池是否严格采用“前一交易日沪深主板全部收盘涨停股”；历史Meoz回放候选池不能替代该确认。
3. 两种买入策略的完整公式、风险过滤、优先级和各自独立通过条件。
4. 竞价评分维度、权重、缺失值处理和并列排序。
5. 竞价涨幅>3%的计算字段及基准价口径；3%暂为初始回测门槛。
6. AKShare 09:26补充行与09:25最终撮合的来源级等价验证，以及AKShare成交额单位核验。

## 6. 安全与实施顺序

- 本文仅为设计草案，不代表已实现schema或策略。
- task1保持暂停；09:27辅助采集workflow不在本文件中修改。
- 不调用付费Meoz API，不请求真实行情，不发送邮件，不写入data分支。
- 下一步先对AKShare原始字段/09:26行语义做可复现的来源验证方案；在数据时点和股票池契约明确后，再实现标准化adapter和合成样本测试。
