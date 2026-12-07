# 采集层任务与调用关系盘点

盘点基线：`refactor/ashare-business-system`，PR #18 当前head `d42f8ab736f0707723863803665dd1dafe0fe4f8`。
盘点日期：2026-12-05。

本文是采集层重构的任务清单和当前代码证据，不代表所有任务已经迁移或通过验收。以仓库当前workflow和代码为准；云端外部定时器/手工运行记录不在GitHub仓库中，不能据此推断。

> **当前状态覆盖（2026-12-07，北京时间）：** 本文开头的 refactor/ashare-business-system 及PR #18仅是2026-12-05历史盘点基线。正式业务代码、采集器当前实现和工作流入口现统一以main为准；任何后续采集层变更仍须遵守主台账的受保护层二次确认规则。本文历史状态描述不得作为旧分支checkout指令。

## 一、采集层边界

采集层负责外部数据获取、原始响应解析、字段标准化、来源/时点/单位标注、数据质量校验和持久化。采集层可以输出采集质量审计文件，但不负责策略判断、候选评分、交易决策或邮件推送。

统一生产数据入口为 `ashare.storage.paths`，生产数据只写入云端 `ASHARE_DATA_ROOT`；结果/诊断分别写入对应云端目录。生产路径缺失时必须明确失败，不得退回仓库根目录 `data/`。

workflow只负责触发、运行环境、参数、调用顺序；不复制采集业务逻辑。四板块共用同一采集实现，板块差异通过参数传入。

## 二、现有采集任务清单

| 任务 | 业务范围/数据 | 当前实现 | 当前调用入口 | 当前状态与缺口 |
|---|---|---|---|---|
| 四板块日线增量采集 | 沪主板、深主板、创业板、科创板日线OHLCV、成交额、交易状态等；支持指定板块和历史天数 | `ashare/collectors/daily.py` | 15:30 workflow直接调用模块；四个单板块手动workflow经`_cloud-runner-bootstrap.yml`调用 | 核心采集已在ashare；需继续检查模块内是否混入报告/调度职责，以及所有历史回补workflow是否仍使用旧分支/入口。15:30流程保持原四板块顺序和参数。 |
| 股票池刷新 | BaoStock交易日历、当日四板块上市且正常交易股票、ST/退市过滤、四板块CSV及manifest | `ashare/universe/refresh.py` | `universe-refresh-daily.yml`（工作日10:00北京时间）和手动初始化workflow仍调用根目录薄入口`refresh_four_board_universe.py` | 实现已在ashare，但外部数据获取与股票池业务混在`universe/`而非采集层；应拆分为`ashare/collectors/universe.py`，保留可复用的股票代码/板块规则在universe域模块；workflow改为直接调用新模块。不得改变10:00时点、股票池过滤和文件契约。 |
| 14:40尾盘目标K线 | 四板块每只股票目标14:40–14:45五分钟bar；并获取报告用约三个月日线图表数据 | `ashare/collectors/afternoon_1440.py`目前只有请求、解析函数 | 正式workflow仍checkout `task/afternoon-1440-strategy`并运行根目录`scan_four_boards_afternoon.py` | **未完成迁移**：股票池读取、并发请求编排、目标bar识别、采集统计和采集结果落盘仍由`ashare/scanners/afternoon_1440.py`控制；正式workflow仍走旧分支/旧入口。须完整迁入collector；分析层只消费规范化采集结果。不得恢复盘中快照或科创板全日5分钟采集。 |
| 09:26竞价采集 | 前一交易日沪深主板收盘涨停股池；AKShare当前日竞价数据，保留09:15–09:25分钟观察行和09:26来源行；生成逐股标准化记录、缺失/异常状态 | `ashare/collectors/auction.py`；根目录`collect_daily_auction.py`仅为兼容CLI | 当前main/开发分支workflow清单中未发现调用该CLI或直接调用该collector的workflow | collector业务实现已在ashare，但仓库内没有可确认的workflow调用链。必须将“任务由哪个外部定时器/任务入口触发、实际运行时点、是否仍在运行”列为待核实项；不能擅自新增或恢复09:27任务。09:25业务信号时间与09:26供应商数据时间继续分开记录。 |
| 行业/概念/资金流与成分股快照 | Eastmoney行业、概念板块列表；板块历史日线；供应商计算的资金流；当前成分股快照（不是历史成分股） | `ashare/collectors/market_context.py` | 目前由手动`market-context-history-backfill.yml`经`ashare.orchestration.historical_backfill`调用 | 历史回补采集已在ashare；未发现独立的日常增量采集workflow。若14:40分析需要当日板块/概念强度和资金流，必须先明确数据更新时间、供应商字段和采集触发时点，再建设日常采集入口；不能把历史回补当成每日更新。 |
| 历史个股日线回补 | 按BaoStock交易日历补齐四板块缺失日线；只提升完整日期文件，不覆盖已有文件 | `ashare/collectors/daily_backfill.py` | 手动`market-context-history-backfill.yml`经`ashare.orchestration.historical_backfill`调用 | 已在ashare；按需手动任务，不属于日常定时采集。需检查研究/半年度回补workflow，避免继续checkout旧测试分支并向GitHub写运行数据。 |
| 创业板日线缺口修复 | 读取创业板近60个交易日文件，识别缺失记录并向BaoStock复查、验证和修复 | 根目录`repair_chinext_history_gaps.py` | 手动`chinext-history-gap-repair.yml`仍编译并运行根目录脚本 | **未迁移**：脚本包含完整采集、修复、校验和报告逻辑，并直接依赖根目录`storage_paths.py`。应拆入`ashare/collectors/daily_repair.py`，workflow改为模块调用；保持只修复符合原规则的缺口，不覆盖有效历史记录。 |
| 一次性旧历史初始化 | Eastmoney抓取全市场股票池及最近日线，写入根目录`data/daily` | 根目录`initialize_history.py` | 当前workflow清单未发现调用 | 旧的一次性脚本，不属于当前正式采集链；与BaoStock股票池刷新、日线采集和历史回补职责重叠。先保留并确认历史用途/资产影响，不直接迁入生产，也不删除。 |

## 三、研究、回补和诊断workflow中的采集依赖

| workflow/入口 | 当前采集相关行为 | 处理原则 |
|---|---|---|
| `half-year-star.yml`、`half-year-main_sh.yml`、`half-year-main_sz.yml`、`half-year-chinext.yml` | checkout `test/star-60session-100pct`，运行该分支的`fetch_board_history.py`，用于半年度历史数据回补 | 作为按需历史回补链单独迁移到ashare云端；保留原日期范围、板块参数和数据契约；迁移前不手动触发，不再把旧测试分支作为未来正式代码来源。 |
| `market-context-history-backfill.yml` | 手动调用`ashare.orchestration.historical_backfill`，依次调用个股日线回补和市场上下文回补 | 当前已进入ashare；继续验证所有输出均在云端，且不覆盖已有历史文件。 |
| `chinext-history-gap-repair.yml` | 手动调用根目录缺口修复脚本 | 按上表迁入collector。 |
| `universe-refresh-daily.yml`、`universe-initialize-cloud.yml` | 调用根目录股票池兼容入口 | 改为直接调用ashare采集模块，避免workflow依赖根目录业务入口。 |
| `four-board-afternoon-scan.yml` | checkout旧14:40策略分支并运行根目录混合脚本 | 采集迁移、离线对照和调用链验收完成后再切换；当前旧分支必须保留。 |
| `market-context-source-audit.yml` | 只读探测Eastmoney数据源可用性、字段和历史覆盖，不写生产行情数据 | 属于diagnostics，不并入正式collector。其实现已在`ashare/diagnostics/market_context_sources.py`，workflow仍需核对是否直接调用模块。 |
| `hybrid-daily-v2-replay.yml`、`hybrid-daily-v3-optimization.yml` | 历史回放/优化研究入口；部分仍checkout旧分支或编译旧脚本 | 不是日常采集任务；其中如需数据回补，应调用独立历史collector/回补编排，并将结果保存云端。策略回放与优化逻辑留在回测层。 |
| THS/备用数据源研究workflow、供应商探测脚本 | 历史备用源试验或诊断，不属于已确认的日常主数据源 | 保持研究/诊断隔离；未确认用途前不并入生产collector、不触发、不批量删除。 |

## 四、采集层目标文件职责

目标采集模块按业务任务独立，不按板块复制：

- `ashare/collectors/daily.py`：四板块常规日线采集。
- `ashare/collectors/universe.py`：四板块股票池外部数据获取、过滤校验和快照持久化；`ashare/universe/`保留纯领域规则/查询能力。
- `ashare/collectors/afternoon_1440.py`：14:40股票池读取、并发抓取目标bar、日线图表原始数据获取、采集质量统计及规范化采集结果落盘；不得放策略筛选和报告邮件。
- `ashare/collectors/auction.py`：前一日涨停池数据准备、当前日竞价原始数据采集、标准化和质量归档；不做买入决策。
- `ashare/collectors/market_context.py`：行业/概念列表、板块日线、资金流、当前成分股快照采集。
- `ashare/collectors/daily_backfill.py`：历史个股日线缺失数据回补。
- `ashare/collectors/daily_repair.py`：指定板块日线文件缺口修复，当前先承接创业板既有修复规则。

供应商协议、HTTP客户端和BaoStock登录/交易日历等共享技术能力放在`ashare/providers/`，但不得把某个业务任务的股票池、筛选规则或采集编排放进provider。

## 五、迁移顺序与验收门槛

1. 先冻结本清单中的任务边界、输入输出、数据来源、时间语义、单位、存储位置和触发入口；对仓库外定时器标记为待核实，不凭猜测补建。
2. 逐项检查采集模块是否只承担采集职责；将股票池刷新、14:40完整采集编排、创业板缺口修复等缺失/错层实现迁入对应collector文件。
3. 每个collector建立离线Mock/固定样本测试，覆盖成功、空数据、字段异常、部分缺失、重复记录、重试及不可覆盖规则。
4. 逐项修改所有workflow和程序调用方，统一直接调用ashare模块；workflow保留原触发方式、时间、runner、参数和顺序。
5. 对照旧实现输出，确认字段、单位、数据范围、日期边界、失败统计和持久化行为一致。
6. 完成调用链核查后，才处理根目录旧实现和旧分支；不删除历史数据、Git历史、云端数据或Runner资产。
7. 采集层整体验收后再开始数据分析层，不并行推进后续层。

## 六、本次盘点发现的未决事项

- 09:26竞价collector在仓库内有实现和兼容入口，但当前GitHub workflow目录没有可确认的调用者；需核实外部任务入口/运行记录。不得据此恢复09:27辅助采集。
- 行业/概念/资金流已有历史采集能力，但没有确认的每日增量workflow；若当日板块强度需要用于14:40分析，必须补齐数据时点和日常采集闭环。
- 14:40采集完整编排仍在scanner，正式workflow仍调用旧分支根入口，是当前第一优先修复项。
- 创业板缺口修复仍在根目录，workflow仍调用旧脚本。
- 股票池刷新模块位于`ashare/universe/`且workflow仍通过根目录薄入口调用，需要按采集层边界重新归位。
- 半年度回补workflow仍checkout旧测试分支并执行旧采集入口；它们是历史回补，不可混入日常定时任务。
- 一次性`initialize_history.py`没有发现当前workflow调用，先保留待历史用途确认。
- 本盘点没有检查云端主机上的外部cron、systemd timer或手动触发记录；因此不对仓库外任务的启停状态作结论。


## 七、采集层第一批代码归位状态（2026-12-05）

本节状态更新覆盖上文对应任务行中的“待迁移”描述：

- 股票池刷新：原`ashare/universe/refresh.py`的外部采集、标准化、原子保存实现已归入`ashare/collectors/universe.py`；纯板块映射/最低数量规则归入`ashare/universe/rules.py`。旧模块成为兼容门面。
- 股票池workflow：`universe-refresh-daily.yml`和`universe-initialize-cloud.yml`已改为直接调用`python -m ashare.collectors.universe`。10:00 schedule、手动初始化触发、runner、环境变量和数据契约未改变。
- 创业板缺口修复：完整旧实现已归入`ashare/collectors/daily_repair.py`，直接使用`ashare.storage.paths`；根目录`repair_chinext_history_gaps.py`成为薄兼容CLI。
- 创业板缺口修复workflow：已改为编译并调用`python -m ashare.collectors.daily_repair`，保留手动触发和原运行环境。
- 新增`tests/unit/test_daily_repair_collector.py`，覆盖有效交易bar、停牌零量bar、无效OHLC和异常交易状态；仅为离线单元测试，尚未取得CI结果。
- 本轮未运行BaoStock、未刷新股票池、未执行缺口修复、未触发任何业务workflow。


## 2026-12-05 用户确认：每日市场环境数据覆盖三个定时任务

- 行业、概念、资金流、当前成分快照属于每日必需数据，不是仅供14:40/15:30使用的可选增强项。
- 定时任务1（09:26竞价分析）、任务2（14:40尾盘分析）、任务3（15:30收盘分析）均须将市场环境因素纳入分析；三个任务共享统一的市场环境数据采集与标准化能力，不各自复制采集逻辑。
- 采集模块负责获取、标准化、来源/单位/采集时间标注、质量状态和持久化；分析层分别在各任务的决策截止时点读取当时可用且不晚于该时点的数据，执行行业/概念强度、资金流、成分变化等分析。
- 不允许把收盘后才产生的数据回填成09:26或14:40时点可见的数据；每条记录必须保留trade_date、source_timestamp（源有提供时）、collected_at及snapshot_date等时点信息。
- 现有`ashare/collectors/market_context.py`具备行业/概念日线、供应商计算资金流、当前成分快照的历史采集能力，但当前调用入口仍是手动历史回补。**每日增量采集触发、三个任务的数据读取接口及各自时点门禁尚未完成**，不得把现状描述为已上线。
- 四板块历史日线回补仍是用户主动触发的维护任务；创业板缺口修复及旧历史初始化是一次性旧工具，不纳入新业务系统常驻模块。

## 2026-12-05 用户确认：一次性旧工具退役

- 用户明确要求创业板缺口修复和旧历史初始化等一次性旧脚本不再保留，可直接从当前重构分支清理。
- 本次清理仅删除对应源代码、专属手动workflow和仅服务于该collector的单元测试；不删除Git历史、历史提交、历史数据或既有运行产物。
- 日常四板块日线采集、股票池刷新、历史日线按需回补、市场上下文按需历史回补均不因本次清理而删除。

## 2026-12-05 后续代码核查更正（以当前refactor HEAD 3cabf6ae为准）

本节优先于本文前面较早的盘点基线和状态描述；前文保留作历史记录，不再代表当前文件状态。

### 用户确认的执行原则
- 任务1/2/3分别完成各自的数据采集后，立即进入分析和报告推送。
- 当前不增加额外的时点过滤、未来数据门禁或复杂时间规则；只有后续实际出现时点相关错误时才针对性补充。
- 行业、概念、资金流、当前成分快照是三项任务共同需要的市场环境数据，使用同一采集实现，不为三个任务复制代码。

### 当前代码事实
- `ashare/collectors/market_context.py`目前提供历史区间采集：行业/概念列表、板块日线、供应商计算资金流、当前成分快照。没有独立的每日增量入口，也没有被三项任务调用。
- 该collector将结果写入按交易日期命名的日线/资金流文件和按日期命名的成分快照；同名文件存在时不覆盖。因此，三项任务在同一交易日分别采集时，后续采集结果无法写入同名文件。接入日常任务前要设计可并存的采集结果保存方式，避免覆盖或丢失。
- `ashare/scanners/auction.py`消费已标准化竞价CSV并生成竞价分析报告，但不调用市场环境collector；任务1尚无正式workflow调用链，且买入规则、评分和邮件推送未完成。
- `ashare/scanners/afternoon_1440.py`仍包含股票池/历史读取、并发请求编排、目标bar提取、指标计算、候选分析和报告调用；`ashare/collectors/afternoon_1440.py`目前主要提供腾讯请求与解析函数。采集职责尚未完整迁入collector。
- 14:40正式workflow仍checkout `task/afternoon-1440-strategy`并运行根目录`scan_four_boards_afternoon.py`，不是当前refactor中的ashare scanner；不能把refactor代码描述为正式任务已使用。
- `ashare/scanners/daily_close.py`负责读取四板块日线、执行分析并调用报告/邮件模块；15:30 workflow在refactor中先调用`ashare.collectors.daily`采集，再调用scanner。市场环境数据仍未接入该流程。
- `ashare/collectors/auction.py`及`ashare/scanners/auction.py`已存在，但没有正式09:26任务workflow接通；task1保持暂停。
- 一次性创业板缺口修复和旧历史初始化已从当前refactor tree删除：`repair_chinext_history_gaps.py`、`ashare/collectors/daily_repair.py`、`.github/workflows/chinext-history-gap-repair.yml`、`tests/unit/test_daily_repair_collector.py`、`initialize_history.py`。Git历史和历史数据未删除。

### 后续整理顺序
1. 完整迁移14:40采集编排至`ashare/collectors/afternoon_1440.py`，让analysis/scanner消费采集结果；保持目标bar、数据单位、参数、候选规则、报告和触发时间不变。
2. 完成市场环境每日采集入口及可并存的数据保存方式；再将同一份市场环境分析输入接入任务1/2/3。当前不引入额外时点过滤机制。
3. 补齐09:26竞价采集、分析、评分、报告和通知链；保持任务1暂停，直到独立验收。
4. 核对15:30链路与市场环境接入，之后逐项完成离线测试和调用方迁移。
5. 所有开发继续在refactor分支；完成离线验收后再通过PR进入main。不得触发真实生产任务或操作云端数据。

## 2026-12-05 最新版本规则及14:40迁移进度

### 市场环境文件版本规则（用户最终确认）
- 每个交易日保留三个独立采集版本，文件名带时点后缀：`0926`、`1440`、`1530`。
- 09:26分析读取当日0926版；14:40分析读取当日1440版；15:30分析读取当日1530版。
- 三个版本独立持久化，互不覆盖。此前“两版本/09:26读前一日1530”的规则已废止。
- 不增加额外时点过滤/未来数据门禁；仅实现版本命名、保存及任务对应读取。

### 第1项：14:40采集层迁移（代码状态）
- `ashare/collectors/afternoon_1440.py`现已承担股票池读取、并发请求目标五分钟bar、统计原始/成功解析/异常行/请求失败/有效目标bar，并将逐股标准化K线及采集审计JSON写入`results/afternoon-1440-collection/{run_id}/{trade_date}/{board}.json`对应的运行结果目录（实际路径由`ASHARE_RESULTS_ROOT`和`ASHARE_RUN_ID`确定）。
- `ashare/scanners/afternoon_1440.py`改为消费collector返回的数据；保留策略分析、评分、图表绘制、报告和邮件职责。
- `four-board-afternoon-scan.yml`已取消固定checkout旧分支，使用触发workflow的当前代码ref；执行入口改为`python -m ashare.scanners.afternoon_1440`，并在正式扫描前编译ashare模块和运行离线单元测试。原schedule（UTC 06:42，对应北京时间14:42）、目标bar参数14:40、云Runner、数据/结果目录及邮件环境变量保持不变。
- 已为collector新增采集结果持久化测试，但尚未执行；因此此项状态为“代码迁移完成、验收待做”，不是已通过测试。
- 根目录`scan_four_boards_afternoon.py`尚未删除，待全仓调用者盘点和旧/新输出离线对照。

## 2026-12-05 三版本市场环境与分析接入实施状态

### 文件命名与任务映射（用户最终确认）
| 分析任务 | 读取版本 | 关键文件后缀 |
|---|---|---|
| 09:26竞价分析 | 0926 | `{trade_date}_0926.csv` |
| 14:40尾盘分析 | 1440 | `{trade_date}_1440.csv` |
| 15:30收盘分析 | 1530 | `{trade_date}_1530.csv` |

具体文件：
- `daily/{trade_date}_{version}.csv`
- `capital_flow/{trade_date}_{version}.csv`
- `members/current_{trade_date}_{version}.csv`
- `sector_master_snapshot_{trade_date}_{version}.csv`

每个版本独立保存；同一版本重复采集只更新同名版本文件，不覆盖其他版本。历史回补继续用无版本后缀文件并保留原有不覆盖逻辑。

### 市场环境采集实现
- `MarketContextCollector.collect_snapshot("0926"|"1440"|"1530", trade_date)`是每日版本采集入口。
- 可执行入口：`python -m ashare.collectors.market_context --snapshot-version 0926|1440|1530`。
- 14:40 workflow在scanner前调用1440；15:30 workflow在四板块日线采集前调用1530。
- 09:26采集入口已实现，但task1尚无确认的正式调用入口，且继续保持暂停。
- 每日版本采集按交易日期命名；历史回补仍由`ashare.orchestration.historical_backfill`调用，不改变其历史文件路径。

### 市场环境分析实现
- 新增`ashare/analysis/market_context.py`。
- 读取严格匹配的交易日期+版本文件；缺文件返回`MISSING`，数据覆盖不足标记`PARTIAL`，不静默改读其他版本。
- 提供行业/概念平均涨幅、上涨占比、主力资金流合计与正流入占比、涨幅/资金流排名。
- 若上一交易日无版本后缀历史日线文件可用，则量化行业/概念成交量变化；没有历史参照时该字段为空，不伪造变化率。
- 通过当前成分快照，将行业/概念涨幅、资金流和量能变化映射到个股记录。
- 任务1/2/3的scanner已分别读取0926/1440/1530版本；市场环境状态和摘要进入报告，个股对应板块数据进入逐股输出。
- 本轮未改变A/B策略硬筛选、候选资格、评分权重和交易参数。行业/概念盘中反转轨迹仍未单独采集；14:40个股自身的日内OHLC与收盘位置指标保留供分析使用。

### 验收状态
- 14:40采集层编排迁入collector，新增单元测试；尚未运行。
- 市场环境三版本持久化测试和分析映射测试已新增；尚未运行。
- 14:40/15:30 workflow已增加离线编译/测试步骤及相应版本采集步骤；workflow未触发，故不能报告测试通过或生产上线。
- 根目录`scan_four_boards_afternoon.py`尚保留；待全仓调用者盘点、离线测试和旧/新输出对照后再决定处理。

## 2026-12-05 第4/5项任务链状态补充

### 09:26竞价任务
- 新增`ashare/orchestration/auction_task.py`，入口`python -m ashare.orchestration.auction_task`，按顺序调用0926市场环境采集、竞价数据采集、竞价分析报告、通知分发。
- `ashare.collectors.auction.main(trade_date)`可由编排层调用并返回采集审计结果；根目录`collect_daily_auction.py`仍是原采集CLI兼容入口。
- 新增`ashare/notifications/auction.py`，使用共享MIME/SMTP transport；编排层默认传`enabled=False`，实际返回`NOT_SENT_TASK1_PAUSED`。本轮没有创建或启用09:26 schedule。
- 策略分析保留共享3%门槛及AB/普通涨停两条独立路径。策略专属买入/风险条件、竞价评分参数仍未确认，状态明确为`PENDING_RULES`/`NOT_CONFIGURED`；禁止把3%门槛单独当作买入信号。
- 任务1状态：采集、分析、报告和通知调用链代码已搭建；策略评分配置和独立验收未完成；继续暂停。

### 15:30收盘任务
- `four-board-daily-close.yml`先采集1530市场环境版本，再采集四板块日线，最后运行`ashare.scanners.daily_close`。
- scanner按1530版本读取市场环境，并把个股所属行业/概念的涨幅、资金流、量能变化特征写入逐股CSV和候选记录；邮件摘要加入行业/概念广度。
- 15:30原策略和通知输出口径保持不变。

### 尚未通过的验收
- 所有新增测试尚未执行；workflow仅加入离线测试步骤，未触发。
- 09:26没有新增schedule；task1继续暂停。
- 不将代码已提交等同于验收通过或生产上线。

## 2026-12-05 更正：14:40根目录入口已收敛为兼容CLI
- `scan_four_boards_afternoon.py`原364行旧业务实现已替换为9行兼容入口，仅调用`ashare.scanners.afternoon_1440.main`。
- 14:40业务逻辑现在只在`ashare/collectors`、`ashare/scanners`、`ashare/analysis`和`ashare/reporting`对应模块内；根目录脚本不再保留第二套14:40策略实现。
- 保留该文件是为了兼容可能存在的外部命令入口；正式workflow已直接调用ashare模块。
- 本次仅将根目录入口收敛为wrapper，没有删除文件或历史记录。

## 2026-12-05 最终离线验收记录

- 09:26市场环境采集与竞价采集现在并行启动；分析等待两项采集均完成后执行。task1未设置schedule，通知默认禁用。
- 根目录14:40入口已替换为薄兼容CLI，业务实现只保留在ashare模块内。
- 最新PR离线验证：run `47538832411`，结果success；compileall/兼容入口编译成功，157项unittest通过。
- 通过测试包括：14:40 collector采集/持久化、三版本市场环境文件独立存储、版本精确读取、个股行业概念映射、量能变化计算、09:26竞价编排和暂停通知。
- 该验证没有触发市场数据采集、业务扫描、回测或邮件；没有写入云端数据。
- PR #18保持Draft；未合并main。生产workflow的实际运行速度、Eastmoney/AKShare/BaoStock在线数据覆盖及邮件投递仍需后续独立验收。
- task1专属买入/风险规则和评分权重未确认，继续保持`NOT_CONFIGURED`；不能标记task1策略已完成。

## 2026-12-06 当前有效更正：新浪基准、每周快照与三个时点

本节优先于本文较早的“每周增量阻塞”及“每日市场环境入口未完成”描述。

1. **首次全量基准**：使用新浪行业/概念板块目录、板块树、独立成分数量接口及完整分页成员接口，生成sector_master.csv、members.csv和manifest.json。只有全部板块抓取成功、板块覆盖率100%时才原子发布；部分失败只写诊断报告，保留上一份完整快照。首次基准由main手动工作流触发，代码从refactor/ashare-business-system的ashare/获取。当前仍待真实全量采集Run和云端文件验收。
2. **三个时点快照**：main工作流 market-indices-sina.yml 在北京时间09:26、14:40、15:30（周一至周五）调度，分别调用market-context-0926、market-context-1440、market-context-1530。GitHub UTC cron依次为01:26、06:40、07:30。各版本文件独立保存，不互相覆盖；交易日判断由collector执行。
3. **新浪变更日志调查结论**：公开资料和当前已配置的新浪接口中未找到可验证的板块/成分股变更日志或原生delta接口。当前可用的是完整当前板块目录、成员分页和成员数量查询。该结论是“未发现可验证接口”，不是声称新浪内部绝对不存在未公开接口。
4. **每周更新方案**：不再阻塞等待原生delta；采用每周全量成分快照。main工作流 market-constituents-sina-weekly.yml 每个工作日北京时间16:10触发一次轻量交易日历判断，仅每周最后一个交易日实际抓取全部行业/概念板块及成员页。非最后交易日返回SKIPPED_NOT_LAST_TRADING_DAY。完整快照以日期+weekly命名独立保存，100%板块采集成功后才发布；manifest明确标注weekly_full_snapshot及source_native_incremental=false。失败时不替换之前的完整快照。
5. **任务1竞价采集**：竞价采集归属定时任务1（09:26），不属于独立09:27任务。采集实现和现有编排链保留；正式schedule/触发链等待交易日再确认，本轮不启用、不运行。
6. **执行架构**：以上调度工作流只保留在main；业务采集逻辑只来自refactor/ashare-business-system的ashare/。重构分支中重复的market-constituents-sina-baseline.yml、market-constituents-weekly.yml、market-indices-early-snapshots.yml已移除，防止PR合并后重复调度。

补充保护：weekly全量刷新必须先检测到至少一份status=PASS且mode=baseline的完整基准快照；不存在时返回BLOCKED_BASELINE_NOT_INITIALIZED，不发起全量weekly抓取。
