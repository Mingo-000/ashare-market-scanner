> **ARCHIVED / 历史归档：** 本文件仅用于追溯旧记录。所有现行规则、状态和操作指令均以 `docs/MASTER_LEDGER.md` 及其索引的当前专项文档为准。不得将本文件中的旧分支、旧workflow、旧触发器或旧执行步骤当作当前指令。

# 工作流依赖审计（2026-12-03）

状态：历史审计快照（2026-12-03）；其中旧工作流清单、数量和触发状态不代表当前main。当前快照见第8节。

> **当前状态覆盖（2026-12-07，北京时间）：** 本文前半部分是2026-12-03的历史工作流审计快照（19个workflow），不得用于推断当前数量、触发器或启停状态。当前正式workflow只以main/.github/workflows/中的实际文件为准；所有正式workflow必须使用main业务代码，旧开发/测试分支的workflow YAML已清理。data和reports分别保持数据资产与报告归档职责。旧分支历史内容只作审计，不得作为主要业务执行来源。

## 1. 2026-12-03历史工作流清单与问题

| 当前工作流 | 当前职责/实际行为 | 主要问题 | 目标处理 |
|---|---|---|---|
| `chinext-daily-update.yml` | 单独采集创业板日线；checkout main代码和data数据分支；追加到data | 与其他三个单板块日更重复 | 合并进唯一四板块日更采集编排，板块采集可并行、统一单写入 |
| `main_sh-daily-update.yml` | 单独采集沪市主板日线并追加data | 同上 | 同上 |
| `main_sz-daily-update.yml` | 单独采集深市主板日线并追加data | 同上 | 同上 |
| `star-daily-update.yml` | 单独采集科创板日线并追加data | 同上 | 同上 |
| `half-year-star.yml` | 半年科创板回补；checkout test/star；删除该分支目标目录后重采并写回测试分支 | 破坏性清理；测试分支混合代码/数据；与其他回补工作流重复 | 合并成单一手动历史回补入口；临时工作区；显式日期/板块参数；只写隔离回补区，验收后申请data追加 |
| `half-year-main_sh.yml` | 半年沪市主板回补；由workflow_run条件串接 | 同上；串接链依赖不清晰 | 同上 |
| `half-year-main_sz.yml` | 半年深市主板回补；由push/workflow_run条件触发 | 同上；push可能触发意外链路 | 同上 |
| `half-year-chinext.yml` | 半年创业板回补；由workflow_run条件触发 | 同上 | 同上 |
| `four-board-afternoon-scan.yml` | checkout test/star；运行编译/单测，然后直接运行扫描脚本；扫描脚本本身采集5m、分析、打分、制图、发邮件；再将报告push回test/star | 工作流与脚本重复承担采集/分析/报告/邮件；正式收件人凭据进入测试分支执行；原始输入/测试报告未形成独立run目录 | 拆成collect-intraday、validate、analyze-score、report；TEST_MODE默认强制，测试工作流不注入正式SMTP secrets |
| `four-board-daily-close.yml` | 先做合成样本校验；四板块matrix采集；artifact汇总；运行15:30策略和邮件；最后写入data | 已有分阶段雏形，但采集/分析/邮件/持久化仍耦合；一个job使用always路径时需防止不完整数据进入分析/写入 | 保留为编排思路，拆为独立复用工作流；单独校验数据门禁；报告与邮件分开；data单写入 |
| `hybrid-daily-v2-replay.yml` | 运行日线回测并把研究结果commit到main | 研究产物污染正式代码分支 | 改为strategy-dev手动回测；结果放artifacts/research或实验存储 |
| `hybrid-daily-v3-optimization.yml` | checkout test/star；依次回测、采集历史竞价、参数优化；把回测/优化/竞价数据写回test/star | 多职责混合；数据采集与优化耦合；研究产物和数据混放；未形成候选参数→独立回测验证的门禁 | 拆为dynamic-model-optimization与strategy-backtest；优化只输出候选参数；回测读取固定版本独立验证 |
| `market-context-history-backfill.yml` | checkout test/star；运行市场上下文采集；写入股票/板块数据及报告到test/star | 把采集数据写入代码测试分支；脚本涵盖多个数据集和来源 | 按行业/概念行情、成分快照、资金流分别采集；统一data manifest；手动回补 |
| `market-context-source-audit.yml` | 已于2026-12-06从开发分支删除；东方财富只读审计已废弃 | 与已切换至THS的生产数据源不再相关 | 已删除workflow、审计模块、根目录入口及专属测试；保留历史诊断产物和Git历史 |
| `star-5min-baostock-daily.yml` | 运行诊断+科创板5分钟归档脚本；脚本内比较来源、保存数据、发邮件；写回main | 采集/源对比/邮件耦合；5分钟归档写入代码分支；邮件在always路径执行 | 采集模块只写隔离原始数据；来源审计独立；正式归档经数据门禁写data；报告单独生成 |
| `star-chart-validation.yml` | 合成日线数据图表验证并上传artifact | 验证脚本import scan_star_afternoon，耦合生产扫描模块 | 保留测试目的；图表函数迁到reporting/charts，测试不依赖完整策略脚本 |
| `ths-board-akshare-only.yml` | checkout test/ths-source-failover；单源采集并写回测试分支 | 数据采集与代码分支混合 | 保留来源验证证据；经schema/覆盖验收后再写data |
| `ths-board-source-failover.yml` | checkout test/ths-source-failover；来源1失败后尝试来源2；写回测试分支 | 同上；两条THS工作流重复 | 合并成一个source adapter/failover collector；测试与正式数据分离 |

## 2. 2026-12-03静态审计发现（历史）

1. main的14:40 workflow checkout的是`test/star-60session-100pct`，不是main，也不是`dev/phase-gated-afternoon-1440`。
2. main分支的`scan_four_boards_afternoon.py`默认TARGET_TIME为14:45、MIN_COVERAGE为0.98；test/star版本默认14:40，且策略脚本本身仍包含采集、策略、评分、图表和SMTP。main workflow注入TARGET_TIME=14:40，因此运行行为受checkout分支代码控制，不能根据main同名脚本推断。
3. `pipeline_stages.py`仅存在于`dev/phase-gated-afternoon-1440`，未被main的14:40 workflow调用。该模块有五阶段编排、14:35–14:40快照、严格小于1%缺失门禁、测试邮件抑制与输出验收，但仍import `scan_four_boards_afternoon.py`；raw snapshots和报告写在`output/`，还没有run_id级别的正式产物隔离。TEST_MODE必须显式设为1才抑制邮件，不能把默认运行视为安全测试。
4. `tests/test_afternoon_pipeline.py`和`tests/test_afternoon_scan.py`存在于dev/test分支，不存在于当前main树。workflow在test/star checkout上运行测试，不能说明main代码已通过测试。
5. `collect_historical_auction.py`存在于dev/test分支，不在main当前树；v3 workflow checkout test/star因此能找到，但不能把该脚本当成main已发布模块。
6. `hybrid-daily-v2-replay.yml`将研究结果写回main；`hybrid-daily-v3-optimization.yml`将研究结果和竞价数据写入test/star；两者都不符合研究产物隔离原则。
7. `chinext-history-gap-repair.yml`把修复后的数据和报告写回main，而不是data权威分支。
8. 目前四个单板块日更工作流是少数已经采用“main代码 + data分支数据”的分离模式；应保留这个边界并改为单写入者。

## 3. 当时提出的目标工作流拓扑（历史方案）

日常数据链：
`collect-daily-data` → `validate-dataset` → `append-to-data`

14:40链：
`collect-intraday-5m` → `validate-dataset`（所有板块采集结束后仅计算一次覆盖率）→ `analyze-and-score` → `generate-report` → `production-email`（仅正式环境）

15:30链：
`collect-daily-data` → `validate-dataset` → `analyze-close-limitup` → `generate-report` → `production-email` → `append-to-data`

09:25链：
`collect-auction` → `validate-dataset` → `analyze-auction` → `generate-report` → `production-email`

研究链：
`dynamic-model-optimization` → 候选参数版本 → `strategy-backtest`（固定data commit、策略commit、参数版本）→ 样本外验收 → 待发布PR

开发发布链：
`feature/*` → `ci-validation` → `develop`/ `strategy-dev` → 集成回归和历史回放 → `release-gate` → 人工批准 → `main`

编排工作流只负责依赖顺序，不包含采集、策略、评分、回测或邮件业务逻辑。测试/研究工作流不得取得正式SMTP secrets或写data/main。

## 4. 2026-12-03暂停状态与边界（历史快照）

- main当前19个YAML工作流均为`on: repository_dispatch`。
- 其他含工作流的代码/实验分支也处于同类触发暂停；data分支无workflow目录。
- 本审计没有触发任何workflow、没有发送repository_dispatch、没有采集数据、没有回测、没有选股或邮件。
- 当前只更新文档。删除旧workflow、创建新workflow、恢复任何触发器，均在后续迁移计划审查后逐项实施。


## 5. 用户最新确认的日常任务边界（2026-12-05）

本文件前述工作流审计记录的是历史代码结构和调用关系，不应直接作为当前任务规划。当前有效边界如下：

- 正式日常自动化以定时任务1/2/3为主；任务3统一承担四板块日常日线采集及其既定收盘分析链。
- 四板块历史日线回补仅由用户主动触发，不属于每日自动化；不得由schedule或代码push触发。
- 10:00股票池刷新是支持性维护任务，不等同于日线采集，也不是第四项策略任务。
- 科创板全日5分钟采集和Tencent时间戳对照已弃用。旧workflow记录仅用于历史审计；不得新建、恢复、触发或纳入生产验收。定时任务2的14:35—14:40目标bar仍属独立正式业务需求。
- 本文件所列的旧四板块单板块日更、历史回补workflow_run接力、STAR 5分钟workflow等是待治理的历史工作流资产，不代表当前架构应继续沿用。工作流状态和触发器不得因本次文档同步而改变。
- 定时任务的真实入口、checkout ref、调用脚本、读写路径及当前暂停状态，后续须逐项核对；职责归属确认不等于运行验收。

## 报告业务与09:25链路补充核对（2026-12-05）
- 当前日竞价采集模块`ashare/collectors/auction.py`读取AKShare当前日09:15–09:25数据，并在09:26后运行；它只覆盖采集和质量诊断，不包含竞价策略、独立评分、报告或task1完整编排。
- 09:25链仍需单独设计/核实采集触发时点、策略分析、评分、CSV/邮件及workflow调用；不得把当前日采集模块直接等同于task1已完成。
- 14:40与15:30报告逻辑仍分别在扫描业务入口；研究回放/优化报告仍在各自main流程。共享reporting模块目前承载技术原语，不代表业务报告拆分完成。
- 本补充为静态审计记录；不触发workflow、不发送邮件、不更改任何触发器或任务状态。

## 数据层兼容入口与caller审计补充（2026-12-05）
- `fetch_board_history.py`已是`ashare.collectors.daily`兼容入口；被云端单板块复用workflow、15:30收盘workflow及半年回补workflow调用。
- `collect_daily_auction.py`已是`ashare.collectors.auction`兼容入口；当前日竞价workflow执行09:15–09:25快照采集并保存data分支，不含竞价策略评分/推荐报告。
- `refresh_four_board_universe.py`已是`ashare.universe.refresh`兼容入口；股票池刷新/初始化workflow调用。
- `collect_market_context_history.py`仍为旧混合实现；市场上下文回补workflow仍执行旧脚本并checkout测试分支，新collector和历史回补编排尚未接入。
- `fetch_intraday_snapshot.py`对应新盘中快照模块，本轮已审阅workflow未发现直接调用。
- 14:40 workflow仍指定`task/afternoon-1440-strategy`；15:30 workflow仍执行旧兼容入口组合。以上均不代表本次已迁移正式调用方。
- 本补充仅静态核对，未修改或触发任何workflow。

## 09:25竞价策略与09:27采集workflow区分（2026-12-05）
- 主分支`daily-main-board-auction.yml`定义北京时间09:27当前日竞价快照采集，读取09:15–09:25数据并允许09:26补充行，写入data分支。
- 该workflow不做策略分析/评分/推荐邮件；用户定义的task1 09:25策略链仍未部署。
- 现状和待办见`docs/AUCTION_0925_MODULE_AUDIT.md`；本次未修改或触发workflow。


## 6. 09:27竞价辅助采集workflow状态复核（2026-12-05）

- 主分支`.github/workflows/daily-main-board-auction.yml`实际仍定义工作日schedule：`27 1 * * 1-5` UTC（北京时间09:27）。
- GitHub Actions Workflow API返回该workflow为`active`，ID `439664293`。这是辅助原始竞价采集与data归档，不包含task1策略分析、评分或推荐邮件。
- 因此第4节“main当前19个YAML工作流均为on: repository_dispatch”只是较早审计快照，不能作为当前所有workflow的状态结论；至少09:27辅助workflow仍是active+schedule。
- 本次只读复核，没有禁用、修改或触发workflow。task1策略链仍未部署并保持暂停。后续若要统一暂停状态，必须由用户明确确认是否也暂停这条辅助原始数据采集workflow。

## 09:25竞价历史回补旧入口核查（2026-12-05）
- 当前main/refactor/test/strategy-dev/analysis分支未找到`collect_historical_auction.py`；但test分支`hybrid-daily-v3-optimization.yml`仍在compile和运行步骤引用该脚本。此workflow属于待核实的历史研究链，不可触发。
- data分支目前仅有2026-12-03一日且不完整的`auction_daily`采集结果；没有`auction_history`目录。该样本不能用于3%阈值或竞价评分回测。
- 当前09:27辅助workflow只采集原始快照并归档，不等同task1策略分析/报告。
- 详见`docs/AUCTION_0925_MODULE_AUDIT.md`；未修改或运行该workflow。

## 2026-12-06：Sina双任务代码清理更新（开发分支）

- 当前开发分支已删除THS采集实现及其两个mixins、THS专属测试、THS来源工作流和THS迁移文档；对应Git历史及历史数据资产保留。
- `market_context.py`不再把历史回补委托给THS；`historical_backfill.py`已收敛为股票日线历史回补，不再混合市场板块采集。
- 旧市场上下文历史回补workflow改为股票日线历史回补workflow，避免继续以市场上下文名义运行旧数据源。
- 成分股周度任务目前仅允许手动调用；由于尚无已验证的新浪原生成分变更流，周度全量重扫在代码中阻断。不得把本地diff称为源端增量。
- 市场行情仍按0926/1440/1530独立保存；15:30由既有四板块收盘workflow调用。
- 本次仅修改开发分支代码和文档；未合并main、未修改data分支、未删除任何历史数据、未触发workflow或云端采集。


## 7. 开发分支当前市场环境工作流状态（2026-12-06，北京时间）

第1节工作流表格是历史静态审计快照，不应作为当前开发分支的活动文件清单。当前开发分支已经完成以下调整：

- 删除THS专属工作流`ths-board-akshare-only.yml`、`ths-board-source-failover.yml`及其采集实现/专属测试；旧名称只保留在本文件历史审计记录中。
- 删除旧市场上下文混合回补workflow，替换为股票日线专用回补入口；市场环境不再由该历史回补链采集。
- 当前市场环境由新浪独立工作流负责：成分股基准单独入口；09:26/14:40行情独立入口；15:30行情仍由四板块收盘workflow中的独立job调用。
- 成分股weekly模式在未验证原生变更feed前明确阻断；不安排自动全量重扫，不以本地diff伪装原生增量。
- 本轮清理只作用于`refactor/ashare-business-system`开发分支；不代表已合并main，也不改变main/data分支及其workflow状态。


## 2026-12-07 main-only分支治理核验

- 正式执行分支：`main`，当前保留14个GitHub Actions workflow文件。
- 报告存档分支：`reports`，不保留业务workflow。
- 其余26个分支：22个分支共删除443个 `.yml/.yaml` workflow文件；4个分支原本无workflow。复核后所有非main分支均无workflow文件。
- 本次只删除workflow文件；不删除分支、提交历史、数据、历史输出、报告、代码或非workflow辅助文件。
- 14:40/15:30报告workflow已配置归档写权限及token；15:30显式注入SMTP Secrets。
- 报告层测试workflow仍仅由repository_dispatch触发；截至本次记录没有测试Run。


### reports分支补充核验（2026-12-07）
- reports分支创建时继承main的12个workflow文件；本轮已删除这12个workflow，确保reports只承担报告归档。
- 当前reports分支workflow数量为0。main保留14个workflow；其他所有分支workflow数量均为0。


### reports分支内容收敛补充
- reports分支仅保留 `docs/REPORT_ARCHIVE.md` 归档规范文件，不保留业务代码、配置、依赖文件或workflow。
- 后续只追加报告及附件到 `reports/{daily,auction,research,test}/...`。
- 从reports分支移除的27个通用重复文件仍完整保留在main。


## 2026-12-07 main唯一代码源与全量离线测试入口

- 正式业务代码和workflow入口唯一在main；所有当前正式workflow通过main代码bootstrap。bootstrap已拒绝任何非main的code_ref。
- 新增 .github/workflows/main-offline-full-validation.yml，唯一触发器为workflow_dispatch；运行全量离线编译和unittest discover，不注入SMTP或报告归档凭据，所有测试数据写Run级临时目录。
- 报告层定向测试 workflow reporting-layer-tests.yml 仍保持 repository_dispatch only；未修改其原触发约束。
- 旧分支workflow YAML已清理；本文件前文旧workflow表格属于历史审计快照，不是当前入口清单。当前执行以main/.github/workflows实际文件为准。
- 该全量测试工作流尚无有效测试Run；最初两个提交对应的失败Run没有job证据，后续触发键已修正为引号形式。

## 8. main当前工作流与触发器核验（2026-12-07，北京时间）

本节来自main当前Git树及GitHub Actions Workflow API的只读核验；不更改任何工作流启停状态或触发器。

- main当前共有 **16个workflow YAML文件**：1个可复用bootstrap和15个可调用workflow。
- GitHub Workflow API返回这16个workflow均为 `active`（已启用）。`active`只表示workflow未被禁用，不表示当前正在运行，也不代表用户此前的暂停意图已被取消。
- 当前业务workflow通过共享bootstrap的调用方均显式传入 `code_ref: main`；bootstrap自身固定main并拒绝其他业务代码分支。
- 研究层没有独立V2/V3执行workflow。全量离线测试入口是手动触发的 `main-offline-full-validation.yml`，它只编译和运行测试，不做历史回放或参数优化。

| 当前main文件 | 触发器（北京时间） | 核验状态/说明 |
|---|---|---|
| `_cloud-code-bootstrap.yml` | `workflow_call` | 可复用代码bootstrap，不独立调度 |
| `auction-analysis.yml` | 手动；工作日09:30 | active；生产竞价采集/分析入口 |
| `cloud-migration.yml` | 手动；push仅限该workflow文件路径 | active；涉及数据迁移，未触发 |
| `cloud-migration-resume.yml` | push仅限该workflow文件路径 | active；迁移恢复入口，未触发 |
| `four-board-1440-collection.yml` | 手动；工作日14:41 | active；14:40五分钟行情采集 |
| `four-board-afternoon-scan.yml` | 手动；工作日14:46 | active；14:40策略扫描及报告入口 |
| `four-board-daily-close-analysis.yml` | 手动；工作日17:10 | active；15:30收盘分析报告入口 |
| `four-board-daily-close.yml` | 手动；工作日15:30 | active；四板块收盘采集编排 |
| `main-offline-full-validation.yml` | 仅手动 `workflow_dispatch` | active；修正job级临时路径表达式后，尚无新的有效验证Run |
| `market-constituents-sina-baseline.yml` | 仅手动 | active；成分股基准采集 |
| `market-constituents-sina-weekly.yml` | 工作日16:00；手动 | active；代码内部限制为交易周最后交易日执行 |
| `market-indices-sina.yml` | 工作日09:26、14:40、15:30；手动 | active；三时点市场行情快照 |
| `reporting-layer-tests.yml` | `repository_dispatch: reporting-layer-tests` | active；报告层定向测试入口 |
| `sina-sector-history-backfill.yml` | 仅手动 | active；历史板块日线回补入口 |
| `storage-layer-tests.yml` | push，限存储代码、存储测试、存储规范及相关workflow路径 | active；存储测试与Runner只读审计 |
| `universe-initialize-cloud.yml` | 仅手动 | active；一次性云端股票池初始化 |

### 8.1 失败Run定位
- 原Run `47751835969` 无Job记录，原因定位为job级 `env` 使用了不适用的 `${{ runner.temp }}` 上下文；已改为 `${{ github.workspace }}` 下的Run独立临时目录，手动触发约束不变。
- 修复后Run `47755290182` 成功完成bootstrap和旧分支引用审计，但 `compileall` 在 `ashare/reporting/auction.py:99` 失败：双引号f-string内部又使用双引号 `ZoneInfo("Asia/Shanghai")`，产生 `SyntaxError: f-string: unmatched '('`。unittest步骤因此被跳过。
- 该语法错误属于Reporting层；R-07当前明确暂缓Reporting修改，因此本轮没有改该文件。Run使用SHA `1615b8830b0d6f4a57f80676834838a3d3b4e1f6`，早于最后的测试文件语法清理提交，不是最新main的最终验收证据。
- 当前完整离线验证workflow本身已能正常创建Job；但在Reporting错误修复或获准建立隔离Research测试入口前，不能取得全仓库绿色验收。触发器仍为手动，没有增加push或schedule。

### 8.2 边界
- 本轮只读核对触发器和enabled状态；未启用/禁用任何workflow，未修改生产schedule。
- 旧工作流名称仍出现在第1至7节，是历史审计记录，不是当前main入口。不得根据历史表格恢复旧workflow。

