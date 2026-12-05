# 数据Schema与接口审计（2026-12-03）

状态：只读静态审计。data分支未修改；没有启动采集或回补。

## 1. 权威数据分支现状

- data分支HEAD：`ee3c2996a92e05941d923d076a19d4f63d903c6c`。
- DATA_MANIFEST.json记录的来源快照：`test/ths-source-failover @ 50d8b5ca3d77de4767194f6feb822f7af152ef82`。
- manifest记录：2026-06-01至2026-12-02，126个交易日；四板块日线504个CSV；5,032只股票；634,032个股票-交易日网格（631,861条真实行情、2,171条上市前占位）；THS行业/概念465个CSV（90行业、375概念）；成分关系216份JSON，覆盖46.45%。
- manifest将个股和THS日线覆盖标为100%，但成分关系明确为部分数据；资金流未采集，东方财富板块历史未验证。
- 当前data分支文件树中没有5分钟K线目录/文件，也没有集合竞价数据目录/文件。现有intraday采集脚本写入main代码仓库的data目录，不代表数据已进入data权威分支。

## 2. 已观察到的实际数据格式

### 2.1 个股日线CSV

实际样本路径：`data/boards/main_sh/daily/2026-12-02.csv`、`data/boards/star/daily/2026-12-02.csv`。

当前字段：
`date,code,name,open,high,low,close,volume,amount,tradestatus`

- `date`：交易日期，YYYY-MM-DD。
- `code`：带交易所前缀的代码，如`sh.600000`、`sh.688001`。
- `name`：证券简称。
- OHLC：人民币/股。
- `volume`：BaoStock日线成交量；样本量级与成交额/价格一致，语义为股数。正式契约仍应保留来源单位声明。
- `amount`：人民币成交额。
- `tradestatus`：BaoStock交易状态（0停牌、1正常）。
- CSV没有`isST`、`source`、`adjustflag`、`collected_at`、`row_status`等字段；ST筛选和数据血缘目前主要依赖采集报告/股票池，不应假定每行都含这些字段。
- 当前main的`fetch_board_history.py`查询BaoStock日线字段含`isST`，但写出的标准CSV只保留上述10列。数据采集和质量报告属于同一脚本，需在重构时拆分。
- manifest的2,171条上市前占位需要单独定义明确的`PRE_LISTING`状态/哨兵规则。不得把-1误当成有效价格、成交量或参与均线/回测计算。现有10列schema没有显式row_status字段，必须补齐数据契约。
- `universe.csv`是当前股票池快照，字段为`code,name,board`，不是历史逐日成分/上市状态表。历史回测必须结合上市日期、退市日期和点时股票池，不能直接把最新股票池复制到所有历史日期。

### 2.2 THS行业/概念日线CSV

实际样本路径：`data/market_context/ths_source_failover/akshare_ths/daily/concept_300008.csv`。

字段：
`date,open,high,low,close,volume,amount`

- 该数据来自AKShare THS日线接口；文件本身未包含source、sector_code、sector_name、sector_type或单位字段，板块身份部分依赖文件名及旁边的采集清单。
- 465个文件对应90个行业和375个概念，126个交易日。
- `volume`和`amount`是板块指数/板块行情源定义的聚合字段，不可直接当作单只股票成交量或资金净流入。
- 216份成分关系JSON只有46.45%覆盖，且不是126日逐日点时成分快照。不能用2026-12-02成分名单回填整个半年，否则会产生幸存者偏差/前视偏差。

### 2.3 市场上下文Schema文件

`config/market_context_schema.json`是设计中的市场上下文/Eastmoney schema，包含sector_master、sector_daily、membership_snapshot、industry_mapping、stock_daily_features等字段；它并不等于当前THS实际CSV schema。当前真实THS文件是7列结构，不能直接用该schema宣称已完成验证。应分别定义：
- `ths_sector_daily`：当前已采集的THS板块日线；
- `ths_membership_snapshot`：现有不完整成分快照；
- `eastmoney_sector_daily`：尚未验收的未来独立数据集；
- `capital_flow`：未采集，不允许以成交额或成交量替代。

## 3. 5分钟K线与盘中快照

### 3.1 腾讯原生5分钟K线（14:40策略输入）

当前`scan_four_boards_afternoon.py`直接请求腾讯原生m5接口，解析字段为时间、open、close、high、low、volume。开发分支的`pipeline_stages.py`将采集结果序列化为每板块`*_raw_5m.json`，每只股票保存bars数组和request_error/fetch_meta。

用户已确认的生产契约：
- 唯一目标K线是14:35–14:40，使用标记为14:40的这根K线收盘价；
- 累计成交量截止14:40，不能包含14:40之后的K线；
- 四板块全部采集完成后才计算一次覆盖率；每个板块缺失率必须严格小于1%才允许进入分析；
- 测试原始K线、缺失明细和报告必须按run_id隔离，不进入data权威分支。
- 当前代码对非科创板腾讯5分钟成交量乘100转换为股，对科创板乘1；该单位归一化必须成为schema显式字段，不能只藏在策略代码中。
- 时间戳目前被解析为naive datetime；正式schema必须标注Asia/Shanghai，并明确bar timestamp是区间结束时间，14:40代表14:35–14:40。

### 3.2 Eastmoney盘中快照（不是5分钟K线）

`fetch_intraday_snapshot.py`使用Eastmoney clist接口，输出字段包括snapshot_date/time、last、pct_change、volume_lot、amount_yuan、high/low/open/prev_close等。它是某一时点的全市场报价快照，不是14:35–14:40原生5分钟K线，也不能替代目标K线。

### 3.3 当前持久化缺口

data分支没有5分钟历史数据。14:40采集结果目前由扫描流程实时获取；开发分支的pipeline快照写入代码仓库的`output/test_inputs/<trade_date>/`，尚未做到独立artifact run_id隔离。需要将原始5分钟输入保存为不可变测试输入，记录source、requested_at、bar_end_time、volume_unit、universe_version和run_id。

## 4. 集合竞价数据

- `collect_historical_auction.py`只存在于dev/test分支，不在当前main树。
- 该脚本对沪深主板候选股调用Meoz接口，采集09:20、09:21、09:22、09:23、09:24快照及09:25最终撮合字段。
- 字段包含撮合价、涨幅、匹配量/额、未匹配量及方向、竞价换手等；成交量字段按手(lots)记录，成交额按人民币记录。未匹配量是数量及方向，不是资金净流入。
- API调用默认关闭；当前data分支没有竞价历史数据，亦没有独立09:25生产采集/分析工作流。
- 竞价schema需区分逐分钟快照和09:25最终撮合，不允许将两者混为同一条时间序列。

## 5. 统一数据契约建议

每个数据集都应有统一manifest字段：
`dataset_id, schema_version, source, source_version, exchange_timezone, trade_date, source_timestamp, collected_at, available_at, code/sector_code, unit_metadata, row_status, run_id, code_commit, config_version`。

统一规则：
1. 缺失、停牌、上市前、接口失败、数据异常必须用独立状态区分；不能将缺失伪装成0或策略未通过。
2. 上市前哨兵值-1只能出现在明确标注的PRE_LISTING记录，所有特征和回测读取层必须排除。
3. 成交量按数据源显式记录原始单位和标准单位；禁止把“手”和“股”混算。
4. 所有时间使用Asia/Shanghai；原始源时间、bar区间和可用时间分别记录，防止前视偏差。
5. 每个策略/回测/优化实验必须固定data commit、代码commit、策略版本、参数版本和样本区间。
6. 权威data分支只接受验收后的数据；测试和研究程序只读data，所有输出写入独立artifacts/test或artifacts/research。


## AUC-02补充：BaoStock参考前收盘价

- 当前data分支历史日线CSV（截至2026-12-02）只有10列，不含`preclose`。BaoStock日线API提供`preclose`，其值为交易所参考前收盘价；除权除息日可能不同于前一交易日原始`close`。
- 新版`ashare.collectors.daily`已请求并校验`preclose`，在新采集日CSV中增加该列；既有历史CSV不回写、不覆盖。
- AUC-02竞价池以信号日`preclose`计算涨停价，并另存`prior_bar_close`。若信号日有效`preclose`缺失/非正数，整体失败关闭，不生成可能不完整的池。
- 旧历史CSV仍不满足该要求；需等未来正常日线采集生成含`preclose`的新交易日数据后，才能进行只读真实数据验证。
