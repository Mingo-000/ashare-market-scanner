# 重构变更日志

> 只记录实际发生的重构操作。所有时间均为北京时间。每条记录必须能追溯到分支、文件和commit。

## 2026-12-03 — 本轮约束补充与兼容性复核

### 用户新增确认
- 所有重构/拆分必须留下简洁记录，保证新对话可通过台账恢复上下文。
- 程序主体功能保持不变；数据源、参数、计算口径和业务行为均不得擅自修改。

### 本轮代码核对
- 对照旧版 `fetch_board_history.py` 与develop中新建的BaoStock provider、daily normalizer/validator。
- 发现新validator曾引入旧代码没有的两项限制：volume必须为整数、所有交易日OHLC必须满足high/low关系；这会改变旧程序的接受结果。
- 发现旧程序对tradestatus=0且四个有效OHLC不完全相同的记录会标为异常；新validator原先未完整保留该规则。
- 已在develop调整validator和测试，使规则回到旧程序已知的接受口径；日线schema的volume类型改为number以匹配旧版数值接受方式。
- 此调整属于重构兼容性修正，不是批准增加新的数据质量规则。
- 新模块尚未接入旧入口；没有运行数据采集、没有改动data/main、没有恢复workflow。

### 尚未验收
- 未直接从GitHub develop checkout执行pytest。
- 未用真实固定样本逐行比较旧/新输出。
- 尚未验证数值类型转换后写CSV是否保持旧版文本精度/格式。
- BaoStock provider尚需逐项对照旧实现的模块导入副作用、socket timeout设置时机、字段、复权参数、重试与错误文本。
- 因此本轮日线拆分仍标记IN_PROGRESS，不得切换正式入口。

### 当前下一步
建立旧版日线采集的golden fixtures与副作用清单，再做离线逐字段回归；任何差异只登记，不自行改变原功能。


## 2026-12-03 — 台账与旧版日线基线补齐

- 新建 `docs/REFACTOR_LEDGER.md`：当前唯一进度入口，记录分支职责、阶段状态、约定和下一步。
- 新建 `docs/REFACTOR_RULES.md`：将“只重构结构、不改变主体功能/数据源/参数/口径”设为强制规则。
- 新建 `docs/REFACTOR_CHANGELOG.md`：本文件作为逐次操作记录。
- 新建 `docs/DAILY_COLLECTOR_BASELINE.md`：固定main版 `fetch_board_history.py` blob SHA `a6675c04...`，登记BaoStock请求字段、frequency/adjustflag、日期参数、股票池过滤、重试、停牌规则、CSV输出、覆盖率门禁和回归场景。
- 更新README和PROJECT_STATUS，使新对话优先从重构台账恢复上下文；旧历史快照保留为历史记录，不再作为当前执行指令。
- 本轮未修改main/data，未运行任何业务workflow或数据任务；新日线模块仍未接入旧入口。


## 2026-12-03 — 日线provider离线契约测试

- 新增 `tests/test_baostock_provider.py`，使用fake client，不访问真实BaoStock接口。
- 测试覆盖默认请求字段、frequency=d、adjustflag=3、日期参数、一次失败后的logout/login/2秒退避，以及三次失败后的终止行为。
- 测试只锁定旧版已存在的请求参数与重试语义；未改变provider正式默认参数，也未调用外部数据源。
- **测试未运行**：目前仅确认测试文件已写入develop；pytest/CI和真实数据golden comparison仍待执行。


## 2026-12-03 — 四板块真实日线样本与诊断顺序兼容

- 从data分支commit `ee3c2996a92e05941d923d076a19d4f63d903c6c`只读抽取2026-12-02四板块各一条日线记录，加入develop的 `tests/fixtures/daily_baostock_2026-12-02.json`。
- fixture记录原始data CSV blob SHA；未修改data分支任何文件。
- 新增 `tests/test_daily_data_fixtures.py`，验证四板块样本经过normalizer后数值不漂移。该测试尚未运行。
- 将validator的异常字段顺序调整为旧版处理顺序，避免重构后诊断输出排序发生无意变化。
- 未执行pytest、采集、扫描、回测、优化或邮件；没有切换旧入口。


## 2026-12-03 — 静态核对与策略分支同步

- 静态重新读取并解析develop中的8份JSON Schema，均为有效JSON。
- 静态读取4个测试文件，共14个测试函数（contracts 5、daily normalization 5、provider 3、real-data fixture 1）。
- 抽查main的14:40 workflow，trigger仍为 `repository_dispatch`；未触发任何workflow。
- PR #8已将最新共享基础模块、兼容性修正、离线测试、真实数据fixture和台账同步到strategy-dev；PR已合并，未合并到main。
- 以上为静态文件/分支核验，不代表pytest执行通过。


## 2026-12-03 — 测试执行环境检查

- 尝试从GitHub克隆develop分支并安装项目测试依赖，以直接执行pytest。
- 克隆失败：当前运行环境无法解析 `github.com`（DNS/network unavailable），因此没有执行pytest，也没有对测试结果作任何PASS声明。
- 现有GitHub Actions workflow仍全部暂停；本轮没有为测试擅自恢复或新增自动触发。
- 下一步：继续完善离线fixtures和静态检查；实际pytest需在可访问GitHub的隔离环境执行，或经用户明确同意后建立仅限develop PR的CI验证入口。


## 2026-12-03 — 日线CSV无损序列化兼容层

- 新增 `src/ashare/storage/daily.py`，提供 `DAILY_CSV_FIELDS` 和 `to_legacy_daily_csv_row`，输出列顺序与旧程序一致，并拒绝序列化无效记录。
- 更新 `src/ashare/collectors/daily.py`，保留内部数值字段供计算，同时增加 `source_values` 保存源文本；OHLC保持原始文本，volume/amount按旧版逻辑trim，停牌修复值仍为字符串"0"。
- 更新daily schema，要求source_values结构。
- 新增测试覆盖小数尾零保留、CSV列顺序、停牌空量额修复、无效行禁止写出；四板块真实样本测试增加原始CSV文本逐字段一致性断言。
- BaoStock provider测试新增read error与transport exception的重试覆盖。
- 这些改动只增加内部兼容适配和测试，不更改旧入口、数据源、参数、业务过滤或生产CSV；实际pytest尚未执行。


## 2026-12-03 — 日线校验边界测试补充

- 扩展 `tests/test_daily_normalization.py`：交易状态为1时缺少volume、负volume/amount、非法tradestatus、非数字OHLC均有独立断言。
- 测试仅固定旧程序已存在的拒绝规则，不增加新的校验条件。
- 测试文件已提交，尚未执行pytest。


## 2026-12-03 — 本轮静态核对

- 重新读取8个核心文件，确认storage adapter、collector、validator、provider和测试文件均存在。
- daily schema可解析，source_values已列入required，测试函数总数静态核对为23个。
- main的14:40 workflow仍为 `repository_dispatch`；没有恢复任何工作流。
- main HEAD仍为 `47d1690d...`，data HEAD仍为 `ee3c2996...`；develop HEAD随文档更新。strategy-dev尚待同步本轮共享模块。
- 仅为静态核对，不代表Python语法检查或pytest通过。


## 2026-12-03 — strategy-dev共享模块同步（PR #9）

- PR #9：`develop` → `strategy-dev`，已合并，merge commit `be7768458e07d4d5e77cc6aeeb398d3c1ade7602`。
- 同步内容：无损日线CSV adapter、source_values schema、真实样本文本一致性测试、provider失败重试测试和日线校验边界测试。
- 仅同步共享基础模块；没有进行策略调参、回测或优化。


## 2026-12-03 — 本轮收尾与分支状态

- PR #9已合并至strategy-dev（merge commit `be7768458e07d4d5e77cc6aeeb398d3c1ade7602`）。
- 本轮develop新增无损日线序列化层与对应测试；测试函数共23个，均未实际执行。
- 静态检查确认daily schema是有效JSON且source_values为必需字段；main 14:40 workflow仍保持repository_dispatch暂停状态。
- main和data分支未修改；无workflow、采集、选股、回测、优化、邮件操作。
- 当前日线模块仍是并行实现，未接入旧采集入口，不能视为验收完成。


## 2026-12-03 — 股票池纯函数拆分（并行实现）

- 新增 `src/ashare/collectors/universe.py`，提取旧版BaoStock股票代码板块映射、交易状态/ST/退市名称过滤、按code去重（后出现记录覆盖前记录）、排序、四板块计数和最小股票数门槛。
- 规则逐项对照main版 `fetch_board_history.py`：沪主板1000、深主板900、科创板400、创业板900；板块正则和过滤表达式保持原样。
- 新增 `tests/test_universe_compatibility.py`，覆盖四板块代码映射、无效代码、ST/退市/停牌过滤、重复code覆盖顺序、排序、数量门槛及原错误文本。
- 新模块未接入旧入口；没有更改股票池、数据源、参数或运行行为。测试未运行。


## 2026-12-03 — 交易日历纯函数拆分（并行实现）

- 新增 `src/ashare/collectors/calendar.py`，提取旧版交易日标记筛选、session cutoff比较、HISTORY_DAYS允许值（1/10/11/60）、尾部截取和不足交易日错误文本。
- 保留BaoStock日历返回顺序，不自行排序、不增加周末/节假日规则。
- 新增 `tests/test_calendar_compatibility.py`，覆盖允许窗口、非交易日、截止日期、顺序保持、非法窗口和交易日不足。
- 该模块尚未接入旧入口；数据源和日期参数均未改变；测试未运行。


## 2026-12-03 — strategy-dev同步（PR #10、#11）

- PR #10已合并：股票池纯函数拆分及兼容性测试（merge commit `1e9e8edc43c2769e4172cc604a57562f9cad4570`）。
- PR #11已合并：交易日历纯函数拆分、股票池辅助模块和兼容性测试（merge commit `37f0578a6b5f476c3310f98e469d0c106743403f`）。
- strategy-dev只同步共享基础模块；没有启动策略开发、参数优化或回测。


## 2026-12-03 — A/B/C/D架构确认与全项目静态审计

### 用户确认的架构边界
- A层：数据准备，采集、校验、存储一体；数据验收发布后形成权威版本，B/C/D只读。
- B层：数据分析和结果推送；读取A层数据，接收C正式参数和D正式发布策略。
- C层：批量回测和动态模型优化；只读A层，优化产生候选参数，独立回测验收后才交付B。
- D层：策略开发；只读A层，代码/配置/测试/结果文件独立隔离，成熟后经release发布到B。

### 本轮只读审计
- 重新读取main、data、develop、strategy-dev四分支目录树及HEAD。
- 读取脚本资产清单、工作流清单、项目重构计划、数据契约、数据治理、日常自动化台账和主要工作流/脚本。
- 发现当前代码仍是providers/collectors/validation/storage/features/strategies/backtest/optimization/reporting平级骨架，尚未形成A/B/C/D。
- A层目前采集/校验/存储分散，5分钟采集混在扫描器中，日线入口兼顾日更和历史回补。
- B层旧扫描器混合采集、分析、评分、图表、CSV和SMTP；新B模块基本为空壳。
- C层回测和优化程序存在重复实现；研究workflow把回测、竞价采集、优化耦合；C→B正式参数包和独立验证通道未建立。
- D层缺少独立沙盒、专属产物目录和release门禁；strategy-dev当前主要承载研究/优化，不应直接等同D。
- 工作流存在跨分支调用和职责混合；当前仍全部暂停。

### 文档更新
- 新建`docs/ARCHITECTURE_ABCD.md`，作为用户确认的最高层架构规范。
- 更新`docs/REFACTOR_LEDGER.md`，将ABCD作为唯一架构边界和项目状态入口。
- 更新`docs/REFACTOR_PROGRESS.md`，登记当前差距和下一步。
- 本轮只提交文档；未移动/删除代码或数据，未调整workflow，未修改main/data，未运行pytest、采集、回测、优化或邮件。
- 本轮提交：架构规范 `1bff7391796fb545496b605fba0964ca3bc7e457`；台账 `7ae0c28606cc3afff0e7f1c8d86f9f46382e6c7e`；进度 `e2596ee9f0dda23c56c0aaffd47e01b6fe99deb1`。


## 2026-12-03 — A层数据范围收敛与集合竞价数据源调查

### 用户确认的数据范围
- 取消个股、行业、概念三个维度的资金流采集。
- 取消半年个股5分钟K线历史采集；只保留每日14:35–14:40采集并保存。历史回测使用每日收盘日线数据。
- 行业、概念成分股需要补齐：目标90个行业+375个概念。现有90份行业关系文件、126份概念关系文件，概念尚缺249份；历史逐日快照完整性待核。
- 个股集合竞价需要半年历史，先寻找免费来源；免费来源不满足时再比较低价收费方案。

### 公开数据源调查（尚未实测）
- AKShare：未找到可确认满足全市场半年历史竞价过程的免费接口。
- A股数据API：历史逐笔接口按股票和日期查询，专业版¥99/50万次；调用总量、覆盖率及历史完整性需实测。
- DataFlow：公开页面称2026年6月至11月Level-2数据¥9.9，但尚未核实是否包含完整09:15–09:25竞价过程及全股票/全交易日覆盖。
- Meoz：专业版¥990/年，公开说明支持近365天竞价逐笔文件；需实测已发布日期覆盖率。
- ZhunData：公开文档列出2013年至今约3秒间隔的集合竞价过程，价格未公开，需询价。
- 当前没有确认符合目标的永久免费全市场半年数据源。

### 本轮操作边界
- 仅更新develop上的docs/REFACTOR_LEDGER.md数据范围表及本变更记录。
- 未采集或修改任何成分股CSV/JSON；未修改data分支；未购买数据服务；未触发workflow；未执行回测或策略任务。


## 2026-12-03 — 集合竞价采集股票范围纠正

- 用户重申既有约定：只采集选股日的前一交易日收盘涨停股票的次日集合竞价，不做全市场集合竞价采集。
- 采集流程应先从A层日线CSV生成前一交易日收盘涨停名单，再对名单中的股票查询次日竞价数据，并建立日期关联。
- 之前按5032只股票×126交易日估算约63万次请求不适用，撤销该估算；实际请求量必须按历史逐日涨停名单统计后计算。
- 数据源验证口径改为指定股票+指定交易日的历史竞价数据可用性、字段、请求计费和速度。
- 仅更新develop台账与变更记录；未运行采集、未购买数据、未触发workflow、未改动data分支或已有CSV。


## 2026-12-03 — 每日集合竞价采集范围新增

- 用户最新确认：从现在起每日都要采集并保存集合竞价数据。
- 每日股票池限定为前一交易日收盘涨停的沪深主板股票；不附加A/B条件，不包括创业板/科创板。
- 历史回补仍遵守此前“前一交易日主板收盘涨停股→次日竞价”的目标范围，不按全市场股票估算。
- 发现参考脚本 `collect_historical_auction.py` 依赖回测候选CSV及A/B字段，不能直接作为每日采集入口；需要改为从A层日线CSV生成主板涨停名单。
- 首轮5只测试样本拟采用2026-12-02主板涨停股：600410、002197、002261、000158、002281；目标竞价日期2026-12-03，实际测试前须以A层日线CSV复核。测试需覆盖09:15–09:25完整集合竞价时段的逐分钟数据，重点核对09:21、09:22两分钟完整数据，并单独保存09:25最终撮合结果；不能只测09:20–09:24几个快照。
- 本次仅登记需求与测试样本；未调用Meoz API、未采集/保存竞价数据、未启用或触发workflow、未修改main/data及现有CSV。


## 2026-12-03 — 全时段集合竞价与无Key接口优先级修正
- 用户确认测试需覆盖09:15–09:25完整竞价时段，逐分钟保存，重点核验09:21、09:22，并单独校验09:25最终撮合。
- 纠正此前将Meoz API Key视为测试前提的错误：Meoz仅是旧历史回补脚本的可选来源。
- 登记AKShare `stock_zh_a_hist_pre_min_em` / 东方财富公开盘前分钟接口为首选无个人Key测试源；该接口当前交易日盘前分钟可用性有文档依据，但真实返回、字段完整性与请求限制仍待实测。
- 本次只更新develop文档；未调用API、未写数据、未触发workflow、未改动main/data。


## 2026-12-03 执行自主控制原则与清理审计

- 根据用户纠正，将“用户明确要求执行后由助手自主启动、停止、重试、检查，不要求用户点击Action”写入项目台账与进度。
- 重申暂停生产任务门禁，不允许以自主控制为由启动未授权的正式采集/选股/回测/邮件。
- 复核develop清单：19个YAML workflow、1个txt说明文件、32个根目录Python脚本。已有清单只属于初审，删除前仍需逐项核对全分支引用及替代入口。
- 未删除程序或workflow；未触发workflow或竞价采集；main/data未改动。


## 2026-12-03 — 撤销全局workflow暂停与竞价采集样本验证

- 恢复main、develop、strategy-dev、dev/phase、fix、run、test/afternoon、test/star、test/ths各分支暂停前的workflow触发配置；test/auction保留隔离PR自动测试。
- main恢复14:42四板块尾盘扫描和15:30四板块日更；四个单板块日更维持原先仅手动启动的配置。非main副本的star-5min push限制为main。
- 五只主板涨停样本竞价采集通过：AKShare和东方财富均5/5，09:15–09:25每只11条；09:21/09:22交叉一致；09:26最终撮合价格、成交量、成交额5/5完全一致。
- 修正东方财富普通交易时段数据误算竞价数据、Artifact命名、汇总统计类型错误；新增全量主板涨停池筛选模式，当前运行47107987539。
- 所有竞价测试数据只上传Artifact；未写data/main，未合并PR，未发正式邮件。


## 2026-12-03 — 全量竞价池测试入口纠正

- 关闭旧PR #12；run 47107987539因旧workflow定义仍执行5只样本模式，不作为全量池验收。
- 在develop新增全量池PR runner（commit 9582d6c79a344115664250ecdae9ede994139f49），新PR #13保持draft/open。
- 当前全量池run 47108599031，显式使用`--pool-mode full`；A层日线独立计算的目标池为73只（沪主板37、深主板36），最终结果以run artifact为准。
