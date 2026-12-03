# 数据契约 v1（重构分支初稿）

> 本契约用于新模块的标准化输入输出，不会自动改写 data 分支现有 CSV。旧格式必须由显式 adapter 转换，转换前保留原始文件与来源信息。

## 通用约定
- 时间统一标注 `Asia/Shanghai`；采集时间、行情区间时间和可用时间分别记录。
- 每条记录带 `row_status`，区分有效、上市前占位、缺失、来源错误和无效数据。
- 上市前占位 `-1` 只表示“该股票当日尚未上市”，不得参与价格指标、成交量计算、选股或回测。
- 缺失行情不能用 `-1` 伪装成上市前；缺失和来源错误必须保留状态与诊断。
- 成交量、成交额必须显式记录单位；不得假设不同数据源单位相同。
- 每批数据记录数据源、代码commit、数据commit、配置版本、采集时间和覆盖率统计。

## 数据集
| 数据集 | 主要来源/现状 | 新契约 |
|---|---|---|
| 个股日线 | 现有BaoStock CSV：date/code/name/OHLC/volume/amount/tradestatus | `daily_stock.schema.json`；volume单位为股，amount为人民币元；旧CSV由adapter补充来源和状态 |
| 5分钟K线 | 盘中测试曾使用Tencent；现有数据仓库尚无已验收历史5分钟数据 | `intraday_5m.schema.json`；明确bar_start/bar_end/available_at；目标14:35–14:40 |
| 集合竞价 | Meoz采集脚本仅在开发/测试分支，data尚无已验收竞价历史 | `auction_snapshot.schema.json`；匹配/未匹配量单位为手，金额单位人民币元 |
| THS行业/概念日线 | 现有CSV七列：date/OHLC/volume/amount | `ths_sector_daily.schema.json`；标准化时补齐板块代码/名称/类型、单位、来源和状态 |
| 东方财富板块日线 | 尚未验收 | `eastmoney_sector_daily.schema.json`；独立于THS schema，成交量单位必须先由具体接口确认 |
| 资金流 | 尚未采集/验收 | `capital_flow_observation.schema.json`；保留来源定义的metric_code和unit，不允许用成交额/成交量推算资金流 |
| 行业/概念成分关系 | 现有关系文件覆盖不完整，非逐日完整快照 | `membership_relation.schema.json`；必须保留观测时间与有效区间，不得将缺失关系推断为不属于板块 |
| 数据清单 | 当前manifest字段仍需统一 | `manifest.schema.json`；每个数据集批次记录行数、状态分布和版本定位 |

## 重要边界
- 资金流尚未采集，不能以成交额、成交量或价格涨跌替代。
- 东方财富板块历史数据尚未验收；不得与THS数据混为同一schema。
- 上述schema是新标准化层契约，不意味着旧CSV已满足这些字段。必须通过adapter转换并执行验证。
- 14:40策略只读取14:35–14:40这一根K线的收盘价和截至14:40的累计成交量；不能读取14:40之后的数据。
- 四板块全部采集结束后统一计算覆盖率；单板块缺失率必须严格小于1%才可进入分析阶段。
