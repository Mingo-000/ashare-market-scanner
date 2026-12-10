# 项目当前状态与新对话交接

更新时间：2026-12-10（北京时间）
仓库：`Mingo-000/ashare-market-scanner`
目标：用户准备在新对话从头梳理并继续开发；本文提供当前真实基线、已经确认的业务规则、各任务状态、风险和推荐开发顺序。

> **重要：本文件不是“所有任务均已通过”的声明。** 代码存在、离线测试通过、某个子任务产出文件、整个业务闭环通过是不同状态。没有Run证据的项目一律标为待核验。

## 1. 一页结论

项目已具备较完整的分层业务代码、四板块采集入口、三时点任务框架、报告模板和云Runner基础设施；但目前不应视为三个任务全部真实E2E通过。

当前最紧急的问题是15:30 Run #28：新浪市场行情子任务失败，清理指定失效快照的步骤被跳过；四板块日线子任务在最后一次读取时仍有任务运行中，且部分板块完整快照门禁失败。因此本次15:30尚未验收，不能认定12月9日涨停池可用。后续09:26和14:40必须等待前置数据真实可用并分别验收。

## 2. GitHub代码基线

- 仓库：`Mingo-000/ashare-market-scanner`
- 正式分支：`main`
- 2026-12-10本轮15:30 Run #28触发SHA：`9c3ffd60cddcdeb9403282df05ccc40a03425602`。
- Run #28由PR #33合并提交触发；workflow：`.github/workflows/four-board-daily-close.yml`。
- 新对话必须重新读取main HEAD；本文SHA仅用于追溯Run #28，不保证仍为最新。
- 开发/测试先在独立分支，完成验证和diff审查后，用户明确确认才合并main。
- 旧分支清理：旧台账记录曾发现21个分支，其中保留main/data/reports，另18个待清理；此为2026-12-10之前的列表快照，必须重新分页读取GitHub分支列表，不能直接照旧名单删。用户已有清理授权，但不得删除main/data/reports。

## 3. 15:30 收盘任务：当前失败与证据

### 3.1 Run信息

- Run #28：`48511841046`
- URL：https://github.com/Mingo-000/ashare-market-scanner/actions/runs/48511841046
- workflow：`15:30 收盘行情采集与分析`
- 交易日：2026-12-09（运行日志中输入曾显示`12-9`，程序规范化为`2026-12-09`）
- 分支：main
- 代码SHA：`9c3ffd60cddcdeb9403282df05ccc40a03425602`
- Runner：market-context在`tencent-cloud-runner-2`运行，Python 3.11.18。
- 最近读取状态：market-context已FAIL；SH、CY仍在运行，SZ和STAR已失败；Run总状态当时仍为in_progress。用户反馈该轮结果为FAIL。新对话应重新拉取最终Run状态与所有job，不得把本次中间快照当最终结论。

### 3.2 新浪市场行情失败（已定位）

目标文件：
`/var/lib/ashare-cloud-assets/current/branch-assets/current/data/data/market_context/sina_sectors/daily/2026-12-09_1530.csv`

market-context job：
- 预编译及46项相关单测通过。
- 步骤“Remove only the explicitly authorized invalid 2026-12-09 Sina snapshot”结果为 **SKIPPED**。
- 随后“Collect all-market industry and concept context”失败。
- 诊断：`existing_snapshot_invalid: Existing Sina snapshot was not collected on its trade date`。
- HTTP请求次数：0。
- manifest/receipt报告路径：`/var/lib/ashare-cloud-assets/runtime/diagnostics/48511841046/market-indices-sina/2026-12-09_1530_48511841046.json`。
- 这证明新浪采集器没有重新请求新浪；旧文件仍阻止重采。不是新浪本轮HTTP接口请求后返回错误。
- PR #33合并提交SHA为Run触发SHA；清理步骤为何SKIPPED必须从workflow的if条件、workflow_dispatch input实际值、job环境变量逐项核查。不得仅凭用户授权推断输入开关已传true。

### 3.3 四板块日线job（最后一次可见进度）

- STAR：日线采集步骤完成；“Require complete board snapshot before refreshing the auction pool”失败。
- SZ：日线采集步骤完成；完整快照门禁失败。
- SH：当时日线采集步骤仍in_progress。
- CY：当时日线采集步骤仍in_progress。
- 股票池刷新job为SKIPPED。
- 必须重新获取Run #28最终jobs及日志，确认SH/CY最终状态、每板块采集数、BaoStock错误、快照文件及manifest。不可仅凭采集step标为success就判断完整日线成功。
- 前一轮Run #27（48510475979）曾出现BaoStock login网络接收错误，四板块processed_stocks=0；这是前一轮证据，不可直接认定Run #28也是同一根因。
- 12月9日涨停池是否生成：当前没有通过证据，状态PENDING/FAIL待Run最终核验。

### 3.4 本次15:30的验收结论

- 新浪行业/概念行情：FAIL。
- 四板块日线：至少SZ、STAR完整快照门禁FAIL；SH/CY最终状态待复核。
- 涨停池刷新：SKIPPED。
- 收盘分析、邮件、归档：需核实最终job依赖状态；不得宣称已完成。
- 正式邮件：本轮按测试要求应关闭；需检查实际workflow inputs和日志确认，不能只看默认值。
- 结论：15:30任务未通过真实E2E。

## 4. 09:26竞价任务

目标验收日期：2026-12-10；前置交易日：2026-12-09。

业务依赖：
- 必须使用15:30任务成功生成的前一交易日涨停池。
- 不允许用手工拼造/旧快照代替12/9本次收盘结果。
- 用户不需要独立09:27任务。
- 竞价涨幅是连续特征，不设置固定3%硬门槛；高开仍需结合市场、行业/概念、个股地位和强度评估。
- 竞价策略若买入条件/风险条件/评分尚未由用户确认，不得自动输出买入建议；仅可执行已经明确的资格校验。
- 09:26任务必须核验竞价行情采集、市场行情0926版本、前序涨停池匹配、分析、报告、图表、通知状态。
- 目前缺少本轮12/10真实业务Run及结果证据；状态：PENDING，且被12/9涨停池未验收阻塞。
- 先核对workflow实际inputs、触发/调度状态和最近Run，不要擅自触发正式竞价或邮件。

## 5. 14:40尾盘任务

目标验收日期：2026-12-09；数据时段：14:35–14:40目标5分钟K线。

### 已有代码/离线验证记录
- workflow：`.github/workflows/four-board-afternoon-scan.yml`
- E2E模拟workflow：`.github/workflows/four-board-1440-e2e-simulation.yml`
- 独立采集workflow：`.github/workflows/four-board-1440-collection.yml`
- 编排入口：`ashare/orchestration/afternoon_1440_task.py`
- collector：`ashare/collectors/afternoon_1440.py`
- analysis：`ashare/analysis/afternoon_1440.py`
- reporting：`ashare/reporting/afternoon_1440.py`及模板目录。
- 已有一轮最终离线验证：SHA `b93ac8b6a37a2e0c669df347d6729cfbef956015`；全仓单测334/334通过（Run 48074240516）；报告层31/31及隔离reports归档回读SHA通过（Run 48074240110）。这属于当时SHA的离线/报告归档验证，不代表当前main SHA或真实业务E2E通过。
- 14:40单一Pipeline Job，`board_selection=ALL`默认，支持SH/SZ/CY/STAR及组合。
- 图表默认配额12:12:8:8，硬上限40；无80分门槛；只记录成功生成图表的股票代码/名称/评分。
- 邮件模板已由用户确认，新增的市场/采集情况表格及个股图表布局应复用固定模板，不要每次重画。

### 最新规则变更与待验证
- 14:40目标K线请求失败/目标bar缺失：首次请求后最多3次重试（总请求最多4次），已在后续main提交中实现；需以当前main SHA的测试/Run复核。
- 归档SHA14字节差异根因：归档前报告`archive_status=DISPATCHED_IN_PARALLEL`，归档后本地改写为`ARCHIVED`，导致本地和远端报告不同。已调整为冻结归档报告正文，最终投递状态写run_summary/manifest/receipt；当前SHA下真实归档验收仍需复核。
- GitHub Contents API读取>1MB文件返回空正文的问题已用Git Blobs API fallback修复；不可跳过解压后SHA核验。
- 停牌/退市/未上市/无成交/接口失败/异常数据的统一状态语义仍需审查并同步到09:26、15:30，不能假定三任务已一致。

### 当前真实业务验收
- 未有足够证据证明12/9真实数据采集、策略分析、图表生成、邮件和正式归档完整E2E通过。
- 测试邮件需与正式收件人隔离；不能直接运行仍使用原始EMAIL_TO的旧E2E workflow。
- 状态：离线实现曾通过；当前SHA的全量回归与真实业务E2E均需重新核验。

## 6. 市场数据与成分股

- 当前指定市场数据源：新浪，不使用Eastmoney或THS替代。
- 采集范围：行业/概念板块目录、成员关系、板块行情；资金流当前不纳入日常任务。
- 成分关系采用完整基线和每周最后交易日全量更新；必须检查每个板块完整分页、成员数量、重复、缺失、manifest、日期和SHA。
- 板块行情按0926、1440、1530分别存储，文件版本不能互相覆盖。
- 用户最近要求先对新浪市场行业/概念数据做只读审计：最新日期、manifest、覆盖率、缺失/重复/异常。专项只读审计workflow：`.github/workflows/market-data-readonly-audit.yml`；脚本：`ashare/diagnostics/market_data_readonly_audit.py`。此前记录为已实现、待真实Runner执行/复核。
- 旧THS历史数据不因新浪采集整改自动删除；删除行业行情或成分快照前须核实确切路径、内容和可恢复性，分别授权。

## 7. 报告与邮件

- 邮件格式已固定：前置采集/市场状态做清晰表格；采集情况表格紧凑；数据异常以中文图片/清晰形式呈现（用户已要求不要做得过大）；首只个股及其日线图之前新增“图表股票列表”表格，便于东方财富图片导入股票列表。
- 14:40邮件模板已由用户确认“完美”；其他任务复用同一视觉规范，按任务数据填充，不重新设计。
- 报告与图表追加归档到reports分支；必须核验压缩包、manifest、远端回读和SHA256。
- 测试期间禁止向正式收件人发送。SMTP状态和实际收件箱到达是两项不同验收。

## 8. 云端基础设施与存储

- 腾讯云Lighthouse：Ubuntu 24.04.4，上海区，4 vCPU，约3.6 GiB RAM，40GB磁盘。
- 两套自托管Runner：`tencent-cloud-runner`、`tencent-cloud-runner-2`；Python 3.11.18。
- 云资产根目录：`/var/lib/ashare-cloud-assets`；数据目录：`current/branch-assets/current/data/data`；results/research/diagnostics分别独立。
- 历史只读存储审计Run 47761819616：58个候选根级.git元数据目录，理论文件块可回收约1.55GiB，1566 inode，未见硬链接/活动进程引用；**当时没有删除任何资产**。不能据此认为当前磁盘容量或文件状态仍相同。
- COS bucket：`ashare-research-archive-1550066518`，上海、私有。连接验证Run 48123599128曾通过上传/HEAD/列表/下载SHA检查，删除被403拒绝符合权限保护。正式COS storage backend尚未实现，当前仍filesystem；无数据迁移。
- 数据保护：不删除/覆盖原始数据、报告、缓存或代码快照；除非先有精确清单和明确授权。

## 9. 策略/研究层

- 六层架构及策略层注册、参数版本、标准输入输出、策略执行器等已有实现记录。
- 09:26竞价策略仍有规则未确认部分；不得自行补齐买入条件、风险控制或权重。
- 14:40、15:30已确认策略硬条件和评分不可因开发而变更；动态竞价涨幅不使用固定3%硬门槛。
- Research层已有不可变推荐快照、前向跟踪、MFE/MAE、退出代理、评价、归因、Formal/Candidate/Shadow比较、漂移及反馈提案等代码记录；但生产调用方接入、历史数据覆盖、点时行业概念覆盖和真实回测/Shadow验收未完成。
- 不允许研究优化自动写回正式参数；研究定时workflow未获准前不创建/启用。

## 10. 旧分支与工作流清理

- 历史记录：曾读取到21个分支，保留main/data/reports，另18个旧分支待用户清理。该数量必须重新核验。
- 用户授权范围为除main/data/reports外的旧分支；需确认实际列表并逐项删除，之后分页核验。
- 旧临时邮件预览workflow和7个一次性诊断/探测脚本在main中曾被删除；需从当前tree核实，不引用历史状态作为当前事实。
- 不删除GitHub Actions历史Run，不清理云端资产，不改外部cron/systemd。

## 11. 新对话建议执行顺序

**第一阶段：只读建立真实基线**
1. 读取main HEAD SHA、分支列表、PR状态、workflow清单、当前所有运行中的Actions。
2. 获取15:30 Run #28最终状态及每个job完整日志；确认输入参数、清理步骤为何SKIPPED、四板块文件和涨停池状态。
3. 只读审计新浪成员快照和板块行情最新数据，核对manifest、日期、覆盖率、重复/缺失/异常。
4. 只读核对云端当前数据目录、磁盘空间、Runner服务状态；不删除、不覆盖。

**第二阶段：完成15:30**
1. 在开发分支修复清理步骤条件/输入参数传递问题；清理只允许精确目标文件，执行前打印路径、大小、SHA、trade_date，执行后验证不存在。
2. 先离线测试清理条件（true/false、目标日期、文件缺失、错误日期、路径越界）。
3. 用户确认后执行隔离历史任务：trade_date=2026-12-09，市场行情开启，日线开启，ALL板块，邮件关闭。
4. 验证新浪真实请求与新快照日期；验证四板块完整日线；验证涨停池刷新；分析/邮件/归档必须符合授权。
5. 修复完成、测试和diff审查通过后，用户确认合并main。

**第三阶段：09:26**
1. 先确认12/9涨停池存在且来源为已验收的Run。
2. 使用12/10数据独立测试09:26采集/分析/报告；邮件保持关闭或隔离。
3. 核验前序池匹配、竞价行情日期/时间、市场0926版本、报告与图表。

**第四阶段：14:40**
1. 使用12/9历史数据，核验对应股票池及目标5分钟K线。
2. 确认每股重试/停牌状态/FAIL隔离、市场1440版本、图表配额和固定邮件模板。
3. 隔离测试报告/归档；专用测试收件人需用户确认后才可发信。

**第五阶段：项目收尾**
- 三任务真实E2E逐项验收通过后，整理生产定时状态、数据保留策略、文档和项目结构。
- 任何清理都先列清单，不做全目录/通配符删除。
- 新对话每个workflow由一个对话独占编辑，避免并行修改同一文件。

## 12. 新对话开场话术（可直接复制）

请先完整阅读仓库 `Mingo-000/ashare-market-scanner` 的 `docs/MASTER_LEDGER.md` 和 `docs/PROJECT_CURRENT_STATE.md`，然后重新读取GitHub main最新HEAD SHA、PR/分支列表和当前运行中的Actions，不要直接相信文档里的旧SHA或旧Run状态。

本项目准备从头梳理并继续开发，但不是推倒重写。先只读盘点当前main真实代码、workflow、数据目录和运行结果，建立准确基线；不要先改代码、不要启动任务、不要发邮件、不要删除或覆盖数据。

当前最高优先级是完成15:30 Run #28（48511841046）的最终验收：新浪清理步骤被SKIPPED，市场行情job因旧快照日期错误失败，四板块日线job当时部分失败/仍运行中，涨停池刷新被跳过。先拉取最终job和日志，确认12/9涨停池是否真实生成。之后按顺序完成15:30、09:26、14:40三任务的真实E2E测试。所有开发先在分支，验收后再经我确认合并main。测试邮件关闭或使用专用隔离收件人，不得发送到正式收件人。

必须遵守台账中的数据源、时间、架构、数据保护、Run ID/attempt/代码SHA和文件SHA核验规则。只报告真实证据，不猜测，不重复已完成工作。