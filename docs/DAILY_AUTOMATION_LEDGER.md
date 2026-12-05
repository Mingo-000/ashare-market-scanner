# 三条每日自动化任务待办台账

最后更新：2026-12-05（北京时间）

> 本台账记录用户已确认的每日三条任务及开发、验证事项。每项只有在代码、运行、数据、邮件和产物均有证据后，才可标记完成。状态：CONFIRMED_REQUIREMENT=已确认需求；TODO_OR_BLOCKED=待完成；IN_PROGRESS=实施中；VERIFIED_EXECUTION=有证据验收。

## 0. 统一约定

- 三条任务独立运行，一条失败不阻断其他任务；统一使用北京时间（UTC+8）。
- 邮件正文只展示通过买入条件的推荐股；未通过者保留在CSV附件，不进入正文推荐买入区。
- CSV覆盖完整股票池，记录原始指标、各评分项、总分、策略通过/未通过状态、具体失败条件/原因。数据缺失与策略未通过必须区分。
- 分数是初始排序指标，不代表成功概率；回测后再调整。不能改变既有A/B硬条件或参数来迁就评分。
- 修改前核对main与test/star-60session-100pct分支；提交、workflow绿色或SMTP接受均不能单独代表整项验收完成。

## 0.1 三个日常任务快捷编号（2026-12-04，北京时间）

以后用户只需说“运行 1 / 2 / 3”，按以下编号识别任务；原有 AUC/PM/CL 台账编号继续保留，避免丢失历史记录。

| 快捷编号 | 原台账编号 | 用途 | 当前定时（北京时间） | Workflow |
|---|---|---|---|---|
| **1** | AUC | 09:25竞价策略分析与推荐（完整链待建，当前暂停） | 信号时点09:25；数据可用时间待确认 | 尚无完整task1 workflow；09:27原始快照采集为独立辅助workflow |
| **2** | PM | 收盘前四板块尾盘扫描（目标数据截至14:40） | 14:42 | `.github/workflows/four-board-afternoon-scan.yml` |
| **3** | CL | 收盘后四板块日线采集及主板交集筛选 | 15:30 | `.github/workflows/four-board-daily-close.yml` |

### 云端 Runner 测试约定

- 本轮只在独立分支 `runner/cloud-smoke-test` 将上述三个 workflow 的 `runs-on` 指向 `[self-hosted, linux, x64]`，用于验证腾讯云 Runner；main 分支原定时工作流不因本次测试而切换运行环境。
- 三个测试 workflow 保留原有脚本和业务步骤，不复制或重写业务代码。
- **1号任务是09:25竞价策略分析与推荐，目前完整链尚未建立且保持暂停。** 主分支另有09:27原始快照采集辅助workflow；两者不能混为同一任务。
- **2号任务** checkout `test/star-60session-100pct`，会执行扫描、可能发送邮件，并将报告写回该测试分支。
- **3号任务**含四板块矩阵采集、分析及data分支持久化，具备邮件步骤；当前workflow设置 `ALLOW_INCOMPLETE_DAILY=true`，测试结果不得误称为100%覆盖验收。
- 目前腾讯云只有一个Runner；3号任务的矩阵作业会在同一Runner上排队执行，不会并行占用四台机器。
- 本轮测试未触发任务前，不得登记为已运行或验收通过；每次触发后记录Run ID、结果、产物及副作用。未经用户进一步确认，不改main分支定时任务、不恢复其他已暂停工作流。

## 1. 09:25 涨停次日竞价路径

### 已确认规则
- 股票池：前一交易日沪深主板收盘涨停股。
- 第一阶段以AKShare 09:26竞价结束后的成交价、成交量作为分析数据基础；09:15—09:25其他分钟行仅保留原始审计用途，不推算虚拟撮合或未匹配字段。
- 竞价结束涨幅>3%暂时放弃，不进入正文推荐；≤3%才进入后续买入条件判断。3%是初始回测基准。
- 两种策略均满足者置顶；仅满足涨停次日买入策略者放在分隔线后。
- 分析竞价变化、撮合量/金额、未匹配量及方向、行业/概念强弱和风险条件。
- 所有候选（含>3%、转弱、不满足条件、数据不完整）都保留CSV。

### 待办
- [ ] **AUC-01 P0** 建立独立09:25北京时间定时workflow；与14:40、15:30互不阻断。
- [ ] **AUC-02 P0** 实现前一日收盘涨停池读取；验证沪深主板范围、ST/退市/停牌和代码映射。
- [IN_PROGRESS] **AUC-03 P0** 已在现有`ashare/collectors/auction.py`中增加09:26结果标准化、原始时间/业务时点区分、价格一致性校验、全池状态记录和`YYYY-MM-DD_final.csv`持久化；未匹配量/方向及虚拟撮合字段标记不支持，不推算。待离线CI和源字段验证。
- [ ] **AUC-04 P0** 实现竞价分析与买入条件；严格执行>3%不推荐、≤3%继续判断。
- [ ] **AUC-05 P0** 设计竞价专属可解释评分；评分、通过状态、未通过原因进入CSV。
- [ ] **AUC-06 P0** 实现邮件：正文只列通过条件的股票；双策略通过置顶，单独次日策略通过者置于分隔线后；全池结果在CSV。
- [ ] **AUC-07 P1** 历史竞价回测比较2%、2.5%、3%、3.5%、4%等上限；综合样本数、成功率、平均/中位收益、盈亏比、最大回撤、不可成交率选阈值。
- [ ] **AUC-08 P1** 验证竞价数据源、API密钥/配额、超时与重试。现有collect_historical_auction.py是历史回补脚本，不是实时推送程序。
- [ ] **AUC-09 P0** 端到端验收：workflow、数据、评分、CSV、邮件正文、附件、日志和产物。

当前状态：**TODO_OR_BLOCKED**。09:27原始快照辅助采集workflow/collector已存在；task1完整策略workflow、买入条件、独立评分、报告和邮件程序尚未建立。历史Meoz回补脚本已在dev/phase-gated-afternoon-1440分支找到，默认关闭付费API。

## 2. 14:40 尾盘形态路径

### 已确认规则
- 目标数据为14:35—14:40这根5分钟K线及截至14:40累计成交量。
- 覆盖沪主板、深主板、创业板、科创板。
- 沿用已确认A/B策略参数与逻辑；涨停只作附加标签，不可单独成为候选。
- A或B通过者才进入正文推荐；未通过股票进入全市场CSV。
- 正文显示推荐分数；CSV记录全部股票、指标、评分项、筛选状态和原因。

### 待办
- [IN_PROGRESS] **PM-01 P0** 已确认分支职责：main保存定时workflow，workflow明确checkout test/star-60session-100pct读取脚本、配置和半年日线数据；后续继续保持这一显式映射并核对SHA，避免误以为main脚本就是运行版本。
- [IN_PROGRESS] **PM-02 P0** 静态配置已核验：main workflow在北京时间14:42触发并设置TARGET_TIME=14:40；实际checkout的test分支脚本默认也为14:40，按结束时间标签筛选14:35—14:40区间。已加入排除14:45数据的单元测试，尚待Actions实际执行。
- [ ] **PM-03 P0** 将当前evaluate()逐项与已验证A/B实现比对；确认近期弱势、缩量、整理区间、量比、MA5、影线等定义和参数完全一致。不得用近似新公式冒充原策略。
- [IN_PROGRESS] **PM-04 P0** 已在test分支实现初始100分评分：A/B形态30、成交量25、MA5位置20、K线质量15、价格位置10；分数只排序，不改变A/B硬门槛。待单元测试与实际运行验收。
- [IN_PROGRESS] **PM-05 P0** 已修改邮件正文：仅列A/B通过股票，按总分排序，显示总分及五项得分；待检查实际生成邮件。
- [IN_PROGRESS] **PM-06 P0** 已补充逐股CSV字段；目标K线/历史数据缺失与策略未通过分开，API请求失败也写入全量CSV。待用四板块实际股票池验证CSV行数等于股票池总数。
- [ ] **PM-07 P0** 核验日线图与推荐股、评分对应；确认图表截止日、邮件模板和CSV附件。
- [ ] **PM-08 P0** 用历史交易日回放，验证目标K线时间、四板块覆盖和A/B结果与原实现一致；涨停仅为标签。
- [ ] **PM-09 P0** 真实端到端运行，核验日志、CSV、图表、SMTP接受状态及报告。
- [ ] **PM-10 P1** 累积足够样本后按分数分层回测，优化权重并报告样本数、胜率、收益分布、盈亏比、回撤。

当前状态：**IN_PROGRESS**。分支职责和14:40窗口已静态核验；评分、正文/CSV改造已提交并编写测试，尚未实际执行测试；A/B策略黄金样本、历史回放和端到端邮件仍待验收。

### 14:40 数据有效性规则更新与独立测试（2026-12-03，北京时间）

- 用户最新确认：统一使用14:35—14:40这根5分钟K线的收盘价及截至14:40累计成交量；目标K线缺失率严格小于1%（覆盖率大于99%）即认定数据有效，允许进入下一步。每个板块分别计算缺失率，不能以其他板块的高覆盖率抵消某一板块缺失。
- 缺失率达到或超过1%时，阻止全部四板块推荐；缺失股票仍保留在全量CSV并标注数据状态。
- 新建独立测试分支 test/afternoon-1440-independent，基于原测试分支代码；加入原始5分钟数据快照归档、1%门槛和TEST_MODE跳过邮件发送。
- 独立测试workflow：.github/workflows/test-afternoon-1440-independent.yml；Run ID 47065558054，当前状态以Actions实际结果为准。测试交易日固定为2026-12-03，目标结束时间14:40。
- 本次运行若从行情源重新请求当天历史5分钟数据，必须标注为本次测试采集快照，不得说成此前已经归档的原始数据。
- Release仍须等待：单元测试和四板块实测通过、数据快照/CSV完整性核验、A/B策略与既有约定逐项核对。测试通过不自动证明A/B策略已完成历史收益验证。

### 14:40 独立实测准备检查（2026-12-03，北京时间）

- 用户要求另起独立测试workflow，读取当天已获得的5分钟数据，不触碰正式定时任务；测试通过后再固定release版本。
- 检查`test/star-60session-100pct/output/four_board_afternoon_report.json`（当前仓库保存的当天报告）发现：它保存的是派生后的逐股指标，不含可重放的原始5分钟bar；四板块`data/boards/<board>/intraday/`目录均不存在。
- 报告头部标记`target_interval=14:35-14:40`、`target_bar_end_time=14:40`，但逐股数据字段为`today_cum_volume_to_1445`，并存在“截至14:45”过滤原因。这说明当天报告由旧版本/错位逻辑生成，不能作为正确14:40数据集供新程序回放。
- 当天四板块目标K线覆盖：沪主板1633/1634（99.94%）、深主板1419/1420（99.93%）、创业板1370/1370（100%）、科创板607/608（99.84%）；总计5029/5032（99.94%），原报告全局门禁为`PARTIAL_OR_FAILED`并抑制推荐。
- 因原始5分钟bar没有被归档，当前不能诚实地声称已用当天原始数据完成独立回放测试。不得把派生报告冒充原始K线，也不得发布release。下一步需要取得当日原始5分钟bar（从原Actions artifact恢复；若无artifact，则经用户确认后单独补采一次并保存为测试输入），然后运行独立测试workflow。

### 14:40 实施记录（2026-12-03，北京时间）

- 运行链路已查明：main分支的`.github/workflows/four-board-afternoon-scan.yml`（SHA `0235fd3d...`）在14:42触发，checkout明确指向`test/star-60session-100pct`；该分支的实际扫描脚本SHA原为`48db4982...`。main上的同名脚本不是当前workflow执行的脚本，不能混用。
- 实际运行脚本原本已按`TARGET_TIME=14:40`筛选14:35—14:40，main workflow也设置14:40；之前在main上看到的14:45默认值来自未被该workflow执行的另一份脚本。已确认实际代码版本的A/B判断函数未因本次改动而改变，仅更正描述文字并新增评分/数据状态字段。
- 已提交扫描脚本更新：功能提交`f49d33facadeed2858f6e4de2f8f4cd235e912ff`，随后将所有残留的14:45诊断字段/文案统一修正为14:40，最终脚本blob SHA为`a2225cb8f22141ef757bb2d0d006bcaae0120aab`（更新commit `1f5a1ea6316a3e779e16a25631cf78e2e8a17961`）。初始分数分项为30/25/20/15/10，A+B同时通过30分、仅A 26分、仅B 24分；量比以2.0倍为峰值、MA5乖离以2.0%为峰值，K线质量和收盘位置按比例计分。候选按总分降序；邮件正文显示总分和分项；全量CSV增加请求失败行与数据/策略状态。
- 已添加单元测试：`tests/test_afternoon_scan.py`，提交`08c28cebbe3901059d8432a7ea9440d3607ac599`。测试覆盖100分权重、评分不改变A/B资格，以及14:35和14:40计入、14:45不计入。
- main workflow已加入`py_compile`和单元测试步骤，提交`ffd542d0e72b85c80123c429acaedd630350ec76`。尝试通过临时push触发验证，但当前连接器没有workflow_dispatch能力，push提交后也未检索到Actions Run；临时push触发和触发文件已清理（删除触发文件commit `d070a38655ee1ba0c222212c0d63dca48f76c18e`）。**因此代码已提交、测试已编写并接入workflow，但尚未实际执行测试，不能标记为验收通过。**
- A/B公式保留当前实际运行脚本中的历史逻辑；目前尚未找到独立的历史回测基准或黄金样本来证明该逻辑与用户最初确认的策略完全等价。PM-03仍未完成。


## 3. 15:30 收盘完整数据路径

### 已确认规则
- 四板块收盘数据采集并保存。
- 正文推荐池仅沪深主板，规则为**(A OR B) AND 当日收盘涨停**。
- 同时满足A/B及涨停的股票只列一次，保留全部标签。
- 另存沪深主板全部收盘涨停股，供次日09:25竞价池使用。
- 全部筛选结果进入CSV；正文只列交集推荐股。

### 待办
- [ ] **CL-01 P0** 复核four-board-daily-close.yml；今天16:30补跑用的临时cron必须在补跑后删除，避免每日重复触发。
- [ ] **CL-02 P0** 核对checkout分支、数据目录路径、四板块历史数据读取路径和持久化分支；避免读取错路径或覆盖历史。
- [ ] **CL-03 P0** 验证四板块收盘数据采集、异常记录及更新；数据缺失不能误标为策略未通过。
- [ ] **CL-04 P0** A/B判断与正式已验证实现对齐，严格验证(A OR B) AND收盘涨停交集。
- [ ] **CL-05 P0** 复用统一尾盘100分评分；评分不改变交集硬条件，正文推荐股展示分数。
- [ ] **CL-06 P0** 生成四板块全量CSV，含A/B标签、涨停标签、交集结果、分数、数据状态和失败原因。
- [ ] **CL-07 P0** 独立保存沪深主板全部收盘涨停股，供09:25任务读取；不能只保存AB+涨停交集。
- [ ] **CL-08 P0** 邮件正文仅列交集推荐股，按分数排序；其他股票只进CSV。
- [ ] **CL-09 P0** 验证报告、CSV、图表、邮件和data分支持久化；确认数据日期为当日。
- [ ] **CL-10 P0** 完成真实端到端验收，并核对临时16:30 cron已清除。

当前状态：**TODO_OR_BLOCKED**。工作流与扫描脚本雏形已创建，但路径/分支、逻辑、评分、邮件和真实运行尚未全部验收。

## 4. 初始评分方案（待回测）

### 尾盘14:40/15:30共用
| 维度 | 初始权重 |
|---|---:|
| A/B形态质量 | 30 |
| 成交量结构 | 25 |
| MA5位置 | 20 |
| K线质量 | 15 |
| 价格位置与走势 | 10 |
| **合计** | **100** |

- A/B及涨停硬条件决定是否进入正文；分数只用于通过者排序。
- 所有股票尽可能计算并记录分数；缺失数据导致无法评分时标记INCOMPLETE，不伪造分数。
- 行业/概念强度目前不能假定已接入；历史数据接入并验证后，再评估增加环境分值。
- 09:25竞价路径需独立评分，至少考虑涨幅变化、虚拟撮合量额、未匹配量/方向、竞价稳定性、前日涨停质量和板块环境。>3%硬门槛优先于分数。

## 5. 建议实施顺序
1. [ ] 修复14:40正式分支、14:35—14:40窗口和A/B一致性。
2. [ ] 建立统一尾盘评分及全量CSV schema，先接入14:40。
3. [ ] 修复15:30路径/分支/交集逻辑，接入同一评分和CSV schema。
4. [ ] 移除15:30临时16:30 cron；完成14:40、15:30真实端到端验收。
5. [ ] 建立09:25实时竞价采集、分析、评分、邮件和独立workflow。
6. [ ] 完成竞价历史回测，优化竞价阈值及权重；尾盘分数也在样本足够后优化。
7. [ ] 三条任务分别独立运行，分别记录成功/失败。

## 6. 每项完成时登记的验收证据
- 北京时间、目标交易日期、任务编号（AUC/PM/CL）
- 目标分支、执行前后HEAD、修改文件和commit SHA
- Actions workflow、Run ID、attempt、job状态/结论
- 实际采集时间窗口、股票池数、有效/缺失/异常数
- 全量CSV、推荐CSV、报告和图表路径
- 邮件SMTP状态及正文/附件核验
- 未完成项、风险和下一步

**总状态：三条任务需求及待办已登记；09:25实时竞价链未部署；14:40和15:30已有代码/工作流雏形，但均未达到端到端验收标准。**


---

## 项目级暂停与重构记录（2026-12-03，北京时间）

### 用户确认
用户要求暂停全部自动化，先基于现有数据、架构和程序进行项目级整理与重构；重构期间不得运行任何采集、回测、选股或邮件任务。

### 已执行并核验
- 盘点当前10个分支：main、data、dev/phase-gated-afternoon-1440、3个fix分支、1个run分支、3个test分支。
- 在9个包含工作流的代码/研发分支中，将全部154个YAML工作流触发声明调整为仅监听`repository_dispatch`。常规schedule、push、workflow_dispatch和workflow_run链均已暂停。
- data分支没有`.github/workflows`目录，无需改动。
- GitHub Actions状态复查：in_progress=0、queued=0。
- 本次只改工作流触发声明和项目文档；没有删除工作流文件、清理Actions历史、移动/覆盖/删除/重采任何数据。
- data分支HEAD仍为`ee3c2996a92e05941d923d076a19d4f63d903c6c`。
- 新增`docs/PROJECT_RESTRUCTURE_PLAN.md`，记录当前资产盘点、目标分支职责、代码模块结构、工作流收敛建议和实施顺序。
- 更新`PROJECT_STATUS.md`，将项目级暂停和重构状态置于状态首页。

### 当前数据基线摘要（来自data分支README与manifest）
- 四板块个股日线：504个CSV，2026-06-01至2026-12-02，共126个交易日；5,032只股票，634,032个股票-交易日网格；631,861条真实行情，2,171条上市前-1占位；报告标注100%覆盖。
- THS行业/概念日线：465个CSV（90行业、375概念），126个交易日。
- THS成分关系：216/465份JSON，46.45%，不完整且不是逐日完整快照。
- 资金流未采集；东方财富板块历史未验收。
- 以上数据只读盘点，尚未重新逐文件hash复核；不得据此扩大数据完备性声明。

### 未完成事项
- 32个Python脚本尚未逐个分类、去重和依赖分析。
- 19个main工作流及历史分支工作流尚未完成职责映射、依赖图和读写目标审计。
- 需定义日线、5分钟、竞价、板块行情/成分的统一schema、时间戳语义和成交量单位。
- 需比较历史分支差异，确定正式代码与历史档案的收敛方案。
- develop、strategy-dev等目标分支仅在方案确认后创建；旧分支不删除。
- 不恢复任何工作流，直到用户明确授权。


### 资产盘点进展补充

- 新增`docs/SCRIPT_INVENTORY.md`，对main中的32个Python脚本按数据采集、策略扫描、回测优化、数据源探测/诊断做了第一轮分类，并标注了待核对的重复入口。
- 工作流调用关系初步确认：四个单板块日更workflow重复调用`fetch_board_history.py`；半年回补workflow通过`workflow_run`接力；14:40 main workflow实际checkout `test/star-60session-100pct`，不是当前五阶段开发分支；15:30 workflow混合承担采集、分析、邮件和data持久化。
- 新增/更新文档：`docs/PROJECT_RESTRUCTURE_PLAN.md`、`docs/SCRIPT_INVENTORY.md`、`README.md`、`PROJECT_STATUS.md`、`docs/REPOSITORY_DATA_GOVERNANCE.md`。
- 第一轮分类仅基于脚本名、README和workflow调用；源代码逐行依赖、重复函数、输入输出路径和数据单位审查仍未完成。不得据此删除脚本或改变策略。


## 2026-12-03 用户确认的重构补充
- 用户同意移除经全仓依赖审计确认不再需要的脚本；删除前必须确认无workflow/import/subprocess/文档/跨分支引用，并保留替代入口及变更记录。
- 架构必须按单一职责拆分：采集只采集；校验只校验；分析只做特征/策略判断/评分/推荐；回测只验证；动态模型优化只产生候选参数；报告只格式化既有结果。
- 新增独立动态模型优化工作流，输出版本化候选参数，再由独立策略回测工作流使用固定data commit、代码commit和配置版本验证；优化器不得直接更新正式参数。
- 测试/研究/优化的CSV、图表、报告、参数和日志均写入独立产物区，按run_id/experiment_id隔离；不得写入data权威分支或触发正式邮件。
- 新功能/新策略使用独立开发分支和测试工作流；必须通过单元、集成、schema、历史回放/策略回测和release-gate人工批准后，才可进入main。
- 生产编排层只负责按顺序调用已发布模块，不包含采集/策略/评分业务逻辑。
- 当前仍处于项目级暂停；以上是已确认的目标架构，不代表已经完成代码迁移、脚本删除、工作流创建或测试验收。


## 2026-12-03 第二轮审计记录（北京时间）
- 审计main当前19个workflow，记录触发、checkout ref、执行脚本、SMTP、artifact和git写入目标，详见`docs/WORKFLOW_INVENTORY.md`。
- 审计main 32个Python脚本的imports、入口、文件IO和外部数据源，更新`docs/SCRIPT_INVENTORY.md`。
- 检查dev/test/fix/run主要分支Python文件列表及SHA；确认`pipeline_stages.py`、`collect_historical_auction.py`和单测未进入main，且各分支采集/扫描/回测脚本存在不同版本。
- 检查data分支真实CSV样本及DATA_MANIFEST；新增`docs/DATA_SCHEMA_AUDIT.md`。个股日线10列、THS板块日线7列；data分支无5分钟/竞价数据；市场上下文设计schema与THS实际数据schema不同。
- 已识别workflow写错分支、研究结果污染main/test、邮件耦合回测、14:40生产workflow checkout错位、测试产物缺少run_id隔离等问题。
- 已列出无workflow直接调用的旧scanner/供应商探测脚本退役候选；尚未删除任何脚本。
- 所有工作流仍暂停；本轮未触发任何workflow或repository_dispatch，未运行采集/选股/回测/优化/邮件，未修改data分支。
- 下一步：完成跨分支/文档/命令引用复核，产出旧→新模块和workflow迁移图、逐项删除清单；用户审阅后再创建develop/strategy-dev和实施代码迁移。


## 2026-12-03 迁移地图登记
新增`docs/REFACTOR_MIGRATION_MAP.md`，列明旧脚本迁移/退役候选、旧workflow合并方案、目标模块、分支模型、动态优化和独立回测门禁、测试/研究/release产物隔离及阶段验收标准。当前未开始代码迁移、脚本删除或分支创建。


## Four-board universe refresh and consumers (2026-12-05)

- **10:00 Beijing daily refresh:** `.github/workflows/universe-refresh-daily.yml`, cron `0 2 * * 1-5` UTC; cloud Runner; skips non-trading days. It fetches all four board lists, validates minimum counts/duplicates, stages all files, then updates the canonical files under cloud `data/boards/{board}/universe.csv`. Manual one-time initializer: `.github/workflows/universe-initialize-cloud.yml`.
- **Initial cloud pool verified:** as-of 2026-12-04; main_sh=1,633, main_sz=1,420, chinext=1,370, star=607, total=5,030; run [47414649329](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47414649329).
- **Consumers unified:** `fetch_board_history.py`, `scan_four_boards_afternoon.py`, `scan_four_boards_daily_close.py`, `scan_star_afternoon.py`, `repair_chinext_history_gaps.py`; historical replays inherit the scanner readers. Collector no longer replaces the canonical pool after daily-bar collection.
- **定时2:** 14:40 four-board scan still scheduled at 14:42 Beijing time; moved to cloud Runner and reads canonical cloud pool.
- **定时3:** 15:30 daily close still scheduled at 15:30 Beijing time; moved to cloud Runner and reads canonical cloud pool. Existing A/B and limit-up validation retained.
- **Four single-board daily update workflows:** use cloud Runner reusable bootstrap; collector reads canonical cloud pool. No GitHub data-branch writeback.
- Cloud results are written under `/var/lib/ashare-cloud-assets/runtime/results`; GitHub keeps code and workflow definitions only.
- Changes staged on `integrate/four-board-universe-to-main`; not yet merged into `main`. This branch contains selected universe integration only, not the full refactor branch.


- **补充更新（2026-12-05）：**创业板历史缺口修复程序现从云端 `data_root()/boards/chinext/universe.csv` 读取股票池，并把修复数据和报告留在云端；其工作流改为手动触发、云端 Runner，不再自动随代码推送执行，也不再写回 GitHub data/main 分支。科创板图表验证改用云端 Runner，最新验证 Run [47417576565](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47417576565) 成功。迁移期间由旧工作流触发的失败运行不代表新工作流失败；新工作流尚未执行实际修复任务。


- **定时2策略版本保护补充（2026-12-05）：**台账指定的14:40评分版扫描脚本不是main旧版。已从历史提交 `1f5a1ea6316a3e779e16a25631cf78e2e8a17961` 恢复独立策略代码分支 `task/afternoon-1440-strategy`（脚本原始blob `a2225cb8f22141ef757bb2d0d006bcaae0120aab`），保留14:40窗口、A/B资格逻辑及100分排序评分；仅增加 `storage_paths.universe_path` / `data_root` 读取和云端结果目录。main的定时2 workflow通过 `_cloud-code-bootstrap.yml` 的 `code_ref` 精确获取该分支最新SHA执行，不再误跑main上的旧扫描脚本。原引用 `test/star-60session-100pct` 已不在GitHub分支列表，因此不再依赖这个失效引用。


## 7. 当前有效任务边界补充（用户确认，2026-12-05）

本节优先于本台账中更早的历史迁移建议；旧记录保留作历史审计证据。

- 正式日常自动化以定时任务1、定时任务2、定时任务3为主，职责、参数、时刻和当前暂停/运行状态不因架构梳理而改变。
- 定时任务3统一负责四板块日常日线采集及其既定收盘分析链；不得另建重复的四板块日常日线采集schedule。
- 四板块历史日线回补仅为用户主动触发的维护任务；不属于日常任务，不得设为每日schedule，不得因push自动运行。
- 10:00四板块股票池刷新是支持性维护任务，只更新当前股票池，不等同于日线采集，不计作第四项策略任务。
- 科创板全日5分钟采集与Tencent时间戳对照是弃用的测试功能，不纳入正式任务、生产架构和新架构验收。该弃用不取消定时任务2自身14:35—14:40目标bar的数据需求；盘中时点快照也不自动弃用。
- 本台账中关于历史回补自动接力、四板块日更独立链路、STAR全日5分钟生产迁移等内容均为旧架构/历史审计记录，若与本节冲突，以本节及主台账为准。不得据此恢复或触发旧workflow。
- 当前任务调用链和实现验收状态仍须按AUC/PM/CL条目逐项核验；“职责归属已确认”不等于“完整端到端运行已验收”。
- 分析模块审计见 docs/ANALYSIS_MODULE_AUDIT.md；本次文档同步不改变三项任务的参数、时间或状态。

## 2026-12-05 报告层与09:25竞价链补充核对
- 14:40和15:30已有业务邮件正文、CSV、图表选择、JSON/Markdown及邮件状态逻辑，当前仍位于各自业务入口；后续拆分必须保留原候选口径和输出契约。
- 09:25竞价采集基础已存在于`ashare/collectors/auction.py`：读取当前日09:15–09:25快照、可保留09:26补充行，且在09:26后运行；这不是已完成的09:25定时分析/报告链，也不能将采集后取数时点误称为09:25实时触发。
- task1仍缺少完整的竞价分析/独立评分/推荐结果/失败原因/报告邮件/编排验收。竞价正文只展示通过者并显示竞价分数；涨幅>3%直接排除正文推荐，≤3%才进入后续判断；不合格及数据异常股票保留在CSV并标注原因。3%为初始基准，待历史回测校准。
- 竞价评分独立于14:40的100分体系。不得把14:40评分函数直接套用到竞价。
- task1保持暂停；本补充仅登记设计与现状，不启用workflow、不改变触发时间或采集行为。

## 09:25策略任务与09:27原始采集workflow的职责区分（2026-12-05）
- 主分支`daily-main-board-auction.yml`是北京时间09:27的当前日原始竞价快照采集与data归档，读取前一交易日沪深主板收盘涨停池，采集09:15–09:25（09:26可选补充行）；不做买入策略、独立评分或推荐邮件。
- 用户定义的task1 09:25竞价策略推荐是另一条尚未建立完整实现的业务链；不能把现有09:27 collector视为task1已完成。
- task1仍要求>3%排除正文、≤3%继续判断、独立评分、正文只列通过者并显示分数、全池CSV保留失败原因；task1保持暂停。
- 新增现状审计见`docs/AUCTION_0925_MODULE_AUDIT.md`。本次只记录，不改workflow或触发任务。

## 竞价历史数据与回测前置条件补充（2026-12-05）
- 当前data分支仅有2026-12-03一日竞价快照文件，且既有质量报告为部分采集（73只股票池中只有600130完整11个分钟快照）；没有历史竞价回补数据目录。
- 当前代码分支未找到`collect_historical_auction.py`，但test分支v3优化workflow仍引用该脚本；该引用需核实，不能当作现有可用历史回补程序。
- 因历史样本不足，>3%阈值的历史回测、竞价评分权重优化暂不可验收。先恢复/确认历史数据来源或通过日常采集积累样本，再做阈值回测。
- task1仍暂停，现有09:27辅助采集workflow不因本补充而变更。


## 2026-12-05 09:25竞价字段与股票池审计补充
- 历史Meoz回补脚本已在`dev/phase-gated-afternoon-1440`分支找到；它使用09:20–09:24虚拟撮合快照和独立09:25最终撮合接口，默认关闭付费API。
- 当前AKShare接口字段是盘前分钟行情型字段（时间、OHLC、成交量手、成交额、最新价），当前collector未标准化未匹配量/方向等Meoz字段；两者不可直接视为同一schema。
- 当前09:27采集池为前一交易日沪深主板全部收盘涨停股；历史Meoz脚本池来自回放候选CSV并筛选limit_up_close=true，来源范围不同。
- 主分支09:27辅助workflow当前GitHub状态为active，仍配置工作日schedule；这不等于task1策略链已启用。未修改或触发该workflow。请以实际workflow/API状态为准，不沿用旧工作流盘点中的过时“全体暂停”快照。
- data分支当前竞价样本严重不足，不具备3%阈值或竞价评分回测条件。task1的两种策略条件仍需有可追溯公式，不能自行补造。

## 竞价09:25/09:26字段语义风险（2026-12-05）
- 2026-12-03单日样本中09:25行量额为0、09:26补充行量额非零；不能直接认定所有日期一致，需多日验证。
- task1策略必须明确09:25信号时点与09:26补充字段的使用边界；不把供应商09:26取数描述成09:25实时已完成。
- 该日73只股票池仅1只完整，历史样本不足以做阈值/评分回测。

## 09:26竞价数据采集层实施状态（2026-12-05）

- 用户确认的数据基础：AKShare 09:26竞价结束后的成交价、成交量；业务时点标记09:25，供应商原始时间保留09:26，实际采集时间按运行时记录。
- 竞价采集仍归属于现有数据采集层\`ashare/collectors/auction.py\`，复用既有数据路径，不另建独立采集框架。
- 原始快照继续保存；新增标准化文件\`auction_daily/YYYY-MM-DD_final.csv\`，每只股票一条，包含完整/缺失/异常/未尝试状态。
- 标准化记录保存竞价价格、成交量、成交额原值、以前收盘价计算的涨幅、原始字段JSON。成交额单位目前标记UNVERIFIED。
- 09:26行的\`收盘\`与\`最新价\`需一致；冲突不静默选择，记录异常。
- 未匹配量/方向、虚拟撮合价量不属于AKShare当前已确认字段，留空并标记unsupported。
- 重试不得用缺失/异常结果覆盖已保存的完整标准化记录。
- 新增离线单元测试，尚待CI执行；本次不触发正式workflow、真实行情、邮件或data分支写入。
- task1保持暂停；本次只推进AUC-03采集层，AUC-04至AUC-09仍按各自前置条件待办。

## 09:26主数据完整性门槛补充（2026-12-05）

- AUC-03采集成功门槛以09:26标准化结果全池覆盖为准；09:15—09:25分钟行只作补充审计，不能阻断完整09:26结果。
- 源错误、缺失、异常、未尝试任一项都会使最终结果采集为PARTIAL。
- 原始快照空响应不得清空已有文件；完整标准化结果不能被不完整重试降级覆盖。
- 报告分别登记09:26主数据状态和分钟快照状态。
