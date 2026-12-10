# 主台账（唯一执行入口）

最后更新：2026-12-09（北京时间）
仓库：`Mingo-000/ashare-market-scanner`

> 本文件只记录当前有效规则、当前状态和未完成任务。详细技术设计放在对应专项文档；历史过程统一归档，不在本文件连续堆叠。

## 1. 当前唯一代码与资产分工

| 分支 | 唯一职责 | 保护规则 |
|---|---|---|
| `main` | 正式业务代码、配置、依赖、文档执行约定及全部正式业务工作流 | 唯一业务代码源，不从旧开发分支检出或执行业务代码 |
| `data` | 权威原始行情及数据资产 | 保留，不删除、不覆盖、不重置 |
| `reports` | 报告、图表和附件追加归档 | 保留，不放业务代码或workflow |
| 其他分支 | 历史开发、测试、诊断、实验或一次性运行 | 已纳入用户于2026-12-07明确授权的清理范围；由用户在GitHub网页端手动删除 |

**本轮清理授权的明确范围：**删除除 `main`、`data`、`reports` 外的全部旧分支及其分支文件树。此项是对旧版“保留所有开发分支历史资产”规则的最新、明确例外。不得扩大到三个保留分支、GitHub Actions历史记录、云端资产或其他未指定资源。

当前待用户删除的分支清单和入口见 [项目状态看板](../PROJECT_STATUS.md)。分支删除后由助手重新核验，未核验前不得标记清理完成。

## 2. 不可违反的运行规则

1. 所有正式业务代码和业务workflow统一以 `main` 为准。共享Bootstrap固定解析 `main`，拒绝其他业务代码分支；每次运行记录实际下载的代码SHA。
2. `data` 是权威数据来源；`reports` 是报告归档目标。报告/研究/诊断产物不得写入业务代码目录或权威原始数据目录。
3. 默认使用腾讯云自托管Runner，标签为 `[self-hosted, tencent-cloud, Linux, X64]`。用户只有iPhone，操作指导必须适合手机。
4. 所有日期、时间和计划均使用北京时间（UTC+8）。单只股票最多读取2次（首次+1次重试）；两次仍读不到即记为FAIL并导出失败代码CSV，不因停牌等原因豁免。
5. 用户已确认的策略硬条件、数据口径、任务时间、层级职责和正式配置不得在重构时顺手改变。
6. 采集、分析、策略、回测/优化、报告、通知和存储按职责分层。测试/研究输出必须隔离；研究层不得自动修改正式策略参数或触发生产任务。
7. 不把提交代码、workflow启用、Run创建、Runner启动、workflow绿色或邮件被SMTP接受单独当成业务验收完成；结论必须有对应执行证据。
8. 未经单独授权，不启动正式采集、扫描、竞价、正式邮件、历史回补、回测、参数优化、数据迁移或云端清理。
9. **生产主线保护与分支开发/发布门禁（最高优先级）**：`main`仅承载已验收、可稳定运行的正式生产代码、配置和工作流。任何涉及新数据源、新功能、新模块，以及既有采集、分析、策略、编排、报告、通知、存储、依赖或workflow的程序改动，必须先在独立开发分支实施；禁止未经分支开发和验证直接修改`main`。
10. **开发前基线核验**：每项任务开始前重新读取`main`最新HEAD SHA及相关文件，记录基线SHA、目标、影响范围和保护边界；分支必须从明确的最新基线创建。若`main`在开发期间前进，合并前必须重新审查并同步差异，不能以旧基线直接发布。
11. **分支隔离**：开发、单元测试、集成测试、数据源连通性测试、回测和E2E均在隔离分支/隔离数据路径/隔离收件人中进行。不得让分支测试调用正式定时任务、覆盖正式数据、写入正式归档或向正式收件人发送测试邮件；任何可能触达生产资源的测试必须先明确隔离并取得必要授权。
12. **验证通过才可发布**：按改动风险完成代码审查、编译、相关单元测试、全量回归、数据完整性与SHA256/归档回读、隔离真实业务E2E及必要的兼容性/性能验证。每项结果必须绑定实际执行的代码SHA和Run证据。未执行、无法执行、失败或证据对应旧SHA的项目一律标记PENDING/FAIL，不得宣称通过；不得用静态审查代替动态验证。
13. **发布门禁**：分支验证全部通过后，先审查分支相对最新`main`的完整diff、生产配置影响、数据/schema兼容性、权限/凭据、回滚方案及发布后核验步骤；形成发布说明/Release候选。只有用户明确确认后，才允许创建正式PR并合并/Release进入`main`。不得自动合并、自动启用正式schedule或擅自启动正式任务。
14. **发布后验收与回滚**：发布后核对`main`最终SHA、工作流引用的代码SHA、正式配置和关键业务健康状态；需要生产运行验收时，先说明影响并取得授权。若出现回归，按预先审查的方案回滚，不得以未经验证的热修直接绕过分支门禁。
15. **main稳定性优先**：当用户要求“先保证main正式程序正常运行”时，优先只读审计生产主线及现有定时/工作流状态；新功能和整改与生产保障分开排期。不得为了开发便利将未完成代码、临时测试配置或实验性数据源放入`main`。

## 3. 已确认的顶层架构

六个业务模块：
1. **数据采集**：按数据业务类型组织完整采集流程；每个采集模块内部包含获取、标准化、校验和存储。
2. **数据分析**：数据读取、指标计算、特征提取、市场环境及板块分析；不负责采集和交易决策。
3. **量化策略**：硬条件、候选筛选、评分和排序；评分不能替代或放宽硬条件。
4. **回测与模型优化**：固定代码/数据/参数版本，区分训练、验证和样本外；优化只生成候选参数。
5. **报告与通知**：Reporting生成报告和邮件草稿；Notifications负责MIME封装、凭据和发送。
6. **运行编排**：只负责触发、调用顺序、运行参数和状态，不复制业务逻辑。

存储、schema、数据源连接、manifest、校验工具属于跨模块公共技术能力，不因此拆成额外业务模块。

## 4. 当前验收与待办

### A. main离线全量验证
- 历史状态：`IMPLEMENTED_PENDING_NEW_RUN`；已由Run #47覆盖。当前完整测试状态及Run #47之后的代码SHA验证边界见第11.5节。
- Run #43：[47758273672](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47758273672)因生产依赖AKShare/lxml安装失败，未进入compileall和unittest。
- Run #44：[47760688278](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47760688278)，执行SHA `828ed4a29e71055be1331fcc452ffa6a67166a29`；Bootstrap、测试依赖、旧分支引用检查、全仓compileall及清理步骤通过；282项单测中2项失败、15项错误。
- Run #44失败不是删除旧分支导致main代码缺失。主要是迁移后测试仍引用旧模块/旧接口、错误的mock路径和测试数据夹具；另有报告重建调用参数顺序的真实缺陷及过期断言。
- 已按当前main架构修复：14:40测试不再引用已移交Reporting的数据图表采集函数；Reporting/Notifications测试改用邮件草稿接口；竞价池mock改为当前preparation模块；09:26编排测试改为采集专责边界；股票池调度测试改为当前入口并使用离线BaoStock stub；SMTP和board_for测试改为当前模块；竞价报告断言更新为现行文案。
- 修复了真实生产缺陷：`ashare/reporting/rebuild.py`调用15:30 `build_email_draft`时参数顺序错误，现按当前Reporting函数签名传参。修正报告重建测试的临时目录断言位置。
- 修复提交包含：`c60e549`、`51a3380`、`4eeda39`、`26be189`、`50d4f92`、`f593f13`、`2364e95`、`1c92cf1`、`98e7f61`、`0f2a792`、`a738566`、`94a7396`、`08dc039`、`596b9c4`、`6682ba2`、`e5e1cd8`、`b0f1969`。原14:40日线API旧测试改为验证Reporting从持久化日线生成图表、排除未来K线，保持图表功能覆盖而非删减测试。另修复`ashare/universe/refresh.py`对已迁移采集模块的错误导入，并恢复离线测试对该CLI facade的导入验证。
- Bootstrap现校验触发ref必须为`refs/heads/main`，并使用本次workflow事件的不可变`github.sha`下载代码，不再运行中查询main分支最新HEAD；修复可避免工作流启动与实际测试代码SHA漂移。
- 最新业务代码修复提交：`6682ba2f33ccbab6f2c41f20799bbf29b20cff3b`；后续测试校验提交：`e5e1cd8a732f8fda730e85f51af2e39d33e1e309`。其后为台账同步提交。所有改动均提交main；未恢复旧分支，未启动生产任务。
- **当前结论：**Run #47已在其执行代码SHA上完成289/289全量通过；Run #47之后Reporting归档路径修复已由独立报告层Run 47774699744覆盖验证，但尚未在该后续SHA重新运行289项完整套件，详见第11.5节。
- 该workflow只执行离线验证，不采集行情、不扫描、不运行竞价、不发送正式邮件。
 
### B. main-only架构核验
- 静态核验：`main`当前16个workflow文件；13个调用共享Bootstrap并显式传入`code_ref: main`；2个云端迁移workflow为main内自包含脚本，不从其他分支获取业务代码。
- Bootstrap固定业务代码来源为main，拒绝非main输入；现进一步要求调用workflow必须由`refs/heads/main`触发，并使用事件SHA固定快照。
- 全量验证workflow中的旧分支字符串仅为静态审计搜索模式，审计步骤排除自身文件，不是运行依赖。
- 当前main-only静态架构检查已完成；动态全量测试等待最新main SHA的新Run验收。旧分支清理状态另见C节。
 
### C. 旧分支清理
- 状态：`IN_PROGRESS_USER_ACTION_REQUIRED`。
- 2026-12-10重新读取GitHub分支列表，实际发现21个分支：保留 `data`、`main`、`reports`，另有18个旧开发/测试/实验分支仍存在。
- 台账已授权删除除三个保留分支外的全部旧分支；当前连接仅提供分支读取/创建/更新能力，没有删除分支操作，需用户在GitHub网页端删除。删除后由助手重新读取全部分页核验。
- 本轮已删除main中的临时14:40邮件预览workflow及7个一次性诊断/探测脚本；未清理Actions历史、云端资产或data/reports内容。

### D. 台账治理
- 本轮已将旧版详细台账整体保存到 `archive/`，避免丢失历史。
- 当前主台账、项目状态看板、工作流清单和每日任务看板改为短版现行文档。
- 后续只在对应专项技术文档维护设计细节；历史Run、旧分支和过期执行说明进入归档，不再复制到多个当前台账。

### E. Strategy Performance & Feedback

- 设计与模块框架已写入 \`docs/STRATEGY_PERFORMANCE_FEEDBACK.md\`、\`docs/RESEARCH_LAYER_IMPLEMENTATION.md\`；测试矩阵：\`docs/STRATEGY_PERFORMANCE_FEEDBACK_TEST_PLAN.md\`。
- Research代码已包含不可变推荐快照、策略结果适配、日线结果跟踪、MFE/MAE、执行/退出代理、表现评价、归因、Formal/Candidate/Shadow比较、漂移和反馈提案门禁。
- 最新代码包含本轮静态审查修复：快照哈希验证；按冻结决策价计算盘后结果；交易日历校验；未成熟退出周期不得提前TIME_EXIT；停牌/退市/公司行动阻断成交或退出；周期到期必须使用交易所日历边界。
- 验证Run #44：[47760688278](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47760688278)。workflow事件SHA为`ada93eb4dd3a26bc2b7934ada7033418ce60f927`，当时Bootstrap又查询main分支并实际下载`828ed4a29e71055be1331fcc452ffa6a67166a29`，因此该Run暴露了取码SHA漂移问题；已在A节修复为事件SHA锁定。282项单测中2项失败、15项错误；Strategy Performance反馈专项12项及Research foundation测试通过。失败主要为迁移后遗留测试接口/模块/夹具不匹配、Reporting重建参数错误和过期文案断言；已按当前main架构修复，完整回归仍待新Run。
- 下一步在最新main HEAD重新运行完整离线工作流；若仍有失败，按新日志继续修复，不跳过测试、不缩小范围，也不把旧Run失败当作最新代码的最终结论。
- 三个生产调用方 \`daily_close_task.py\`、\`afternoon_1440_task.py\`、\`auction_analysis_task.py\` 尚未接入快照捕获。修改它们属于编排/生产边界，必须先取得本阶段单独明确授权；不得在未授权时写入生产流程。
- 历史推荐快照覆盖率、历史数据复权/停牌/退市语义、点时行业概念覆盖尚未核验。小样本只读验收、历史回溯和Shadow比较均未启动。
- 尚未创建或启用研究周期workflow；不得在事件接入、数据契约和小样本验收前建立定时任务。没有触发生产扫描、采集、正式邮件、历史回补或优化。

## 5. 状态标签

- `CONFIRMED_REQUIREMENT`：用户已确认的要求。
- `IMPLEMENTED`：代码或配置已提交，尚无执行验收证据。
- `TRIGGERED`：GitHub已创建Run。
- `PENDING`：Run已创建但等待执行。
- `IN_PROGRESS`：有证据显示正在执行。
- `VERIFIED_EXECUTION`：执行、产物及验收证据均已核对。
- `TODO_OR_BLOCKED`：待完成或存在阻塞。
- `ARCHIVED`：仅供追溯，不是当前操作指令。

## 6. 专项文档索引

- 工作流现行清单：`WORKFLOW_INVENTORY.md`
- 采集层：`COLLECTION_LAYER_INVENTORY.md`
- 策略层：`STRATEGY_LAYER_REFACTOR.md`
- 研究层架构：`RESEARCH_LAYER_ARCHITECTURE.md`
- 研究层实施与测试进度：`RESEARCH_LAYER_IMPLEMENTATION.md`
- 策略表现监测与反馈设计：`STRATEGY_PERFORMANCE_FEEDBACK.md`
- 策略表现监测与反馈测试矩阵：`STRATEGY_PERFORMANCE_FEEDBACK_TEST_PLAN.md`
- 报告层：`REPORTING_LAYER_REFACTOR.md`
- 特征公式登记：`FEATURE_FORMULA_REGISTRY.md`
- 历史决策档案：`PROJECT_HISTORY.md`（仅追溯，不作为当前执行指令）
- 旧版台账快照：`archive/`

---

每次继续项目先读本文件，再读当前任务对应的专项文档。发现文档冲突时，按用户最新明确确认和可复核的main代码/Run证据处理；不得把归档内容当作现行指令。

## 7. 旧代码快照空间优化审计（阶段一）

最终只读审计时间：2026-12-07 14:12:23（北京时间）
审计执行Run：[47761819616](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47761819616)，结论`success`。
审计执行代码SHA：`8c6047d6141fa752c6de235ae8755fb3be2569a5`。
台账更新时观察到main最新HEAD：`4eeda394603d250d179e09cf661c3548ee532ee0`；审计程序、测试、工作流在该HEAD仍存在，分别核验blob：`4488e080b80064f443ff8a209b149f74a0bdcfd3`、`69154612bbd33e47e8f7389baa4b5ea21ba7eb93`、`a84d6fc443158de00e4a70ab654bb7e5a2280809`。

### 7.1 完成状态

- 阶段一五项未完成内容已完成：58个候选目录完整清单、inode属性、跨目录硬链接、活动进程引用、真实分配块估算及逐目录风险报告均已由云端只读Run执行。
- 审计程序已增强：逐文件记录`st_dev/st_ino/st_nlink/st_size/st_blocks`；扫描整个云端资产根目录定位候选inode的全部硬链接；读取`/proc`中的进程cwd/exe/fd，识别候选快照活动引用；输出全部快照及58个候选目录的完整JSON。
- 存储测试共23项，全部通过（Run 47761819616，`Ran 23 tests`）。
- 初次完整测试发现硬链接测试断言字段错误，已修复；最终Run 47761819616通过全部23项测试并完成只读审计。不得引用前一次失败Run 47761450072作为最终验收。

### 7.2 云端审计结果

完整报告（云端权威诊断文件，不回传GitHub）：
`/var/lib/ashare-cloud-assets/runtime/diagnostics/runner-storage-audit-47761819616/runner-storage-audit.json`

| 指标 | 最终结果 |
|---|---:|
| 代码快照目录总数 | 94 |
| 通过原候选规则的根级Git元数据目录 | 58 |
| 58个候选根级`.git`逻辑字节 | 1,661,128,157 bytes |
| 候选元数据实际分配文件块 | 1,665,933,312 bytes（约1.55 GiB） |
| 候选元数据文件inode数 | 1,566 |
| 存在硬链接的候选inode | 0 |
| 候选目录外共享链接 | 0 |
| 资产根目录之外未解析链接 | 0 |
| 有活动进程引用的候选目录 | 0 |
| 因活动引用阻止回收的inode | 0 |
| 文件数据块可回收估算（仅限58个根级`.git`元数据） | 1,665,933,312 bytes |

核算口径：按唯一`(st_dev, st_ino)`去重，物理分配量使用`st_blocks × 512`；只有当资产根目录观察到的链接数等于`st_nlink`、全部链接均位于58个候选根级`.git`目录内、且没有活动进程引用时，才计入可回收估算。此次1566个候选inode均满足条件，且均无硬链接；未发现资产根目录之外未解析链接。

**解释限制：**1,665,933,312 bytes是理论上移除这58个根级`.git`元数据目录后可释放的文件数据块，不代表删除整个58个代码快照目录的空间，也不包含文件系统内部元数据开销。所有快照源代码文件仍然保留。

### 7.3 逐目录清单与风险

58个候选目录逐项包含：SHA目录名、绝对路径、逻辑元数据字节、实际分配字节、候选inode数、硬链接风险数、外部/共享链接数、活动进程引用数及风险分类。完整58项及每个文件的inode明细均保存在上述云端JSON的`code_snapshots.all_snapshots`、`code_snapshots.inode_audit.inode_records`和`per_candidate`字段中。

最终58项均为：活动进程引用0、硬链接风险inode 0、外部/共享链接inode 0；分类为`NO_ACTIVE_OR_EXTERNAL_LINK_OBSERVED_REVIEW_REQUIRED`。这表示本次扫描未发现运行引用或硬链接阻碍，不代表自动获得删除许可。

### 7.4 Runner、工作流与保护边界

- 两套Runner服务均为`ActiveState=active`、`SubState=running`；两个Listener均存在，审计时另观察到Runner 1的Worker。没有停用、重启或修改Runner。
- GitHub Actions审计Run结束时成功；本次审计程序只读云端资产并写入新的diagnostics报告目录。
- 没有删除、移动、覆盖任何现存快照、Git元数据、缓存、原始数据、正式结果或归档；`deletions_performed=0`、`services_changed=0`。
- 没有配置COS、购买或挂载独立云硬盘，也没有迁移数据。
- **阶段一状态：`VERIFIED_EXECUTION`。**五项只读审计工作全部完成。

### 7.5 后续门禁

本节只完成审计，不授权清理。尽管理论文件数据块可回收量约1.55 GiB，58个快照的`.git`元数据仍受现行存储规范保护。任何删除Git元数据、快照或其他资产的操作，必须另行提交逐项路径、影响范围、回滚方案并取得用户单独授权；在授权前全部原样保留。



## 8. Main离线全量验证最新进展（2026-12-07）

- 用户已明确：后续正式业务代码和正式业务工作流统一在 `main` 内开发、维护和运行。本次修复及文档同步均只提交到 `main`。
- Run #45：[47762525221](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47762525221)，执行SHA `494129394fefc2d25639e174ac5ef1307df8f4f6`。Bootstrap、main-only旧分支引用审计、全仓compileall通过；288项测试中287通过、1项错误。12项Strategy Performance & Feedback专项测试通过。
- 唯一错误是 `tests/unit/test_afternoon_1440_reporting.py::test_missing_secrets_does_not_attempt_smtp` 使用过期调用 `send_email(report, paths, out_dir)`。当前Notifications契约为 `send_email(draft)`，邮件草稿必须先由Reporting生成。
- 已修复该测试：先调用 `build_email_draft(report, paths, self.out)`，再调用 `send_email(draft)`；保留缺少SMTP凭据时 `send_mime_message` 不得调用的断言。
- 修复提交：`47d6e0eba148200fcc61a0ca9283b12f9e6bd7f8`。仅修改测试，不修改生产通知、编排、策略或Research运行代码。
- 测试计划与Research实施文档已同步记录Run #45结果及修复状态。
- **当前状态：修复已提交，最新Runner验证待执行。** 不得将287/288写成全量通过。需在GitHub Actions手动触发Main Offline Full-System Validation，选择main；通过标准是该次Run使用包含修复的代码SHA，完整unittest全部通过，且清理步骤成功。
- 本次及后续全量离线验证不触发生产采集、扫描、竞价、正式邮件、历史回补或策略优化。

## 9. 代码快照源代码保留与Git元数据占用优化专项

- 状态：`RESEARCH_PLAN_RECORDED / NEXT_STAGE_READ_ONLY_AUDIT_PENDING`。方案研究已记录，尚未授权实施。
- 专项方案文档：`docs/CODE_SNAPSHOT_GIT_METADATA_OPTIMIZATION.md`。
- 目标：保留所有代码快照源代码和SHA版本隔离，减少重复Git元数据占用；确保正式业务main-only运行机制不受影响。
- 当前Bootstrap已固定main触发、事件SHA锁定，并按 `runtime/code/<commit-sha>` 下载/复用快照；新快照写入 `.source_sha`。旧快照缺少标记时仍可能依赖目录内 `.git`，因此不得直接移除元数据。
- 推荐方向：方案A（纯源代码快照 + SHA身份标记/内容manifest）为主；确实需要独立Git历史的少数快照再评估方案C（独立元数据归档）；方案B（共享Git对象库/Git alternates）暂不作为默认方案。
- 阶段一只读深度核验待办：逐一核验58个候选及其他快照的SHA/标记/Git HEAD一致性、GitHub提交可追溯性、源代码文件清单和内容差异、Git tree之外文件、权限/符号链接、LFS/submodule/特殊文件、运行时代码对本地Git元数据的依赖、活动引用和逐目录真实分配空间。
- 阶段一输出逐目录分类：可转纯源代码快照、需补身份标记/manifest、必须保留或归档Git历史、内容不一致/用途不明/活动引用而禁止处理；同时提供风险和可节省空间估算。
- **当前只授权研究方案记录，不授权云端快照或Git元数据操作。**阶段一必须只读；完成后停止汇报，不自动进入后续阶段。
- 禁止事项：不删除、移动、覆盖、压缩归档或改写任何快照；不改正式workflow、触发器、业务代码来源、事件SHA、数据/结果路径；不改变Runner；不启动生产业务任务；不配置COS、不迁移数据。任何实施须另行提交精确路径、影响、备份及回滚方案并取得用户单独授权。
- 新对话启动指令和完整实施门禁见专项方案文档第9节。


## 9. Main离线全量验证后续修复（2026-12-07）

- Run #46：[47763288891](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47763288891)，执行SHA `96401e9085d3075d2fc9b30f6c377f419fe4498b`。Bootstrap、依赖安装、main-only审计、compileall和临时目录清理通过；289项测试中288通过、1项错误。
- 上一轮SMTP缺少凭据测试已通过。本轮唯一错误为14:40候选图表标题从错误对象读取股票代码/名称（`KeyError: 'code'`），属于Reporting生产代码缺陷。
- 已修正 `ashare/reporting/afternoon_1440.py`：标题使用 `stock["code"]`、`stock["name"]`；不改变历史行情过滤、图表数据、均线或策略逻辑。
- 修复提交：`1050441ce6edfd9cf4cde1410ff410f8e80873f2`，仅在main。测试计划和Research实施文档同步记录。
- **当前状态：Reporting缺陷已修复，等待最新main全量Runner复验。** 不得将288/289记为通过。下一次全量验证需使用包含该修复的main代码SHA。

## 10. 多对话并行操作互斥规则（2026-12-07新增）

**状态：CONFIRMED_REQUIREMENT；立即生效，长期硬性规则。**

1. 同一时间，一个GitHub Actions工作流只能由一个对话负责操作，包括修改其workflow文件、配置或触发/重跑该工作流。
2. 同一时间，一个代码文件只能由一个对话负责修改。不得由两个对话并行编辑、提交或覆盖同一个代码文件。
3. 其他对话可以只读查看代码、工作流、日志和Run结果，可以提出分析或补丁建议；未经当前负责人完成交接，不得对该工作流或代码文件执行写入、触发、重跑等操作。
4. 同一任务涉及多个文件时，负责对话应明确本次负责的文件清单；文件负责人不得隐式扩展到其他对话已负责的文件。发现文件归属不清或存在并行修改时，先停止写操作并核对GitHub最新版本及提交记录。
5. 交接前，原负责人必须停止操作并记录：工作流名称/路径或代码文件路径、当前分支（正式业务统一为main）、最新提交SHA、相关Run ID及状态、已完成和未完成事项；明确释放操作权后，新对话方可接手。
6. 不得仅凭对话标题或用户在另一对话中的口头描述推定操作权已转移；必须有明确交接记录。发生冲突时，以GitHub实际提交和Run记录为准，先只读核验，再决定后续操作。
7. 本规则不禁止多个对话同时进行只读审查；但只读审查不得暗中写文件、提交、启停或触发工作流。

**执行要求：**每次开始GitHub代码或工作流操作前，先确认该目标当前是否已有其他对话负责人；若负责人/交接状态无法确认，暂停写操作并向用户说明，不得冒险并行操作。



## 11. 报告层独立验收与归档验证（2026-12-07，北京时间）

**本节为报告层当前状态的权威更新；与第4节中较早的报告层待验收描述冲突时，以本节及专项文档第11节为准。**

### 11.1 独立报告层测试

- 工作流：.github/workflows/reporting-layer-tests.yml。已补充 workflow_dispatch、限定报告层代码/测试路径的push触发，以及既有repository_dispatch入口；加入并发互斥和隔离归档验证。
- 最终成功Run：[47774699744](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47774699744)，执行SHA：5f899343265e8d5f6eeffdd069210182bb5178a。
- Bootstrap、Reporting/Notifications compileall、报告层定向测试、隔离reports归档和临时缓存清理全部成功。
- 报告层定向单测：10项全部通过（10/10）。

### 11.2 reports归档端到端验证

- 首次归档测试发现 ashare/reporting/lifecycle.py 将reports/重复拼接进分支内路径；已修复为直接使用daily/、auction/、research/或test/作为reports分支根目录。
- 首次失败Run产生的错误嵌套测试目录已通过reports分支追加清理提交 a35bf5b70c20b88798cf764361acb314747db61c 移除；未改写历史提交。
- 最终归档验证Run：47774699744；reports分支测试目录：test/reporting-test-47774699744/。
- 归档内容commit：2c81d3dcb29b25d479ce6fdbf889f67caf6cde02；Manifest回执commit：f095a05136adec2d695bd8eb619ba97ee70d4e7f。
- report.md：168 bytes；SHA256：9d35a41489f36df0f25ac7c388f1312b56276cde0cddb9adb5f08472f9012a39。已从reports分支重新读取产物，SHA256与Manifest记录一致。
- Manifest远端回读确认：quality=PASS、archive.status=ARCHIVED、branch=reports、path和content commit SHA一致；notification_status=NOT_SENT。
- 这证明隔离测试报告的真实GitHub归档、两阶段提交、Manifest回写和产物SHA256回读链路通过；不代表正式14:40/15:30生产报告已完成归档实测。

### 11.3 SMTP投递测试门禁

- 已新增 .github/workflows/reporting-smtp-delivery-test.yml。仅workflow_dispatch手动触发；confirm_send默认为no，只有选择yes才会向EMAIL_TO Secrets中配置的收件人发送一封无附件、无行情数据的SMTP测试邮件。
- 未将SMTP凭据写入代码、日志或Manifest。
- **SMTP测试邮件已实际发送并由用户确认QQ收件箱收到。** Run 47776963095，执行SHA 50e87924d5b8071ee2de07631d73838c2f7134f7；日志记录SMTP_ACCEPTED，收件人数1、附件0。该测试不含行情数据，不是正式报告；SMTP服务端接受约1秒，整个workflow约2分钟，耗时不能全部归因于Python初始化。

### 11.4 报告层当前状态

- 报告层模块结构、定向单测和隔离reports归档链路：VERIFIED。
- 正式14:40/15:30报告归档生产运行：未触发，未验证；不得将测试归档结果等同于生产日报归档验收。
- 独立SMTP测试投递：Run 47776963095成功，且用户确认QQ收件箱收到；仅验证测试邮件链路，不代表正式14:40/15:30报告生产投递已验收。
- 当前报告层状态：CORE_REPORTING_AND_ARCHIVE_INTEGRATION_VERIFIED; SMTP_TEST_DELIVERY_VERIFIED; FORMAL_REPORT_DELIVERY_PENDING。
- 本轮未启动生产采集、策略扫描、竞价、正式日报、正式邮件、历史回补或研究回测/优化。

### 11.5 全量离线测试记录校正

- Main Offline Full-System Validation Run #47：[47763850224](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47763850224)，执行代码SHA d9988043b7c2947c7a4e45094da12ae78df04218；Bootstrap实际下载SHA与事件SHA一致。
- Run #47全仓compileall、main-only引用审计、依赖准备和临时目录清理通过；289项单元测试全部通过（289/289）。
- Run #47之后，报告归档路径修复提交5b0fd6c310b9ee49d2d2ab46f1ae35be8a5c8c25已由独立报告层Run #15覆盖测试；完整全系统289项测试尚未在该后续SHA重新运行。因此，289/289是Run #47代码SHA的全量通过证据，不应表述为5f899343之后的最新main全系统回归结果。


## 12. 报告测试Manifest状态语义补强（2026-12-07，北京时间）

- Run 47774699744已完成10/10定向测试和reports归档SHA256端到端验证，详见第11节。
- 后续复核发现隔离测试报告顶层Manifest status会被写为FORMAL，虽report_type=test且路径位于test/，仍存在语义歧义。
- 已修复 ashare/reporting/lifecycle.py：质量通过的report_type=test改为Manifest status=TEST；正式报告维持FORMAL，质量失败维持DIAGNOSTIC_NOT_FORMAL。
- 新增单元测试，验证测试报告Manifest不能标为FORMAL；独立报告工作流增加远端Manifest status=TEST断言。
- 相关提交：代码a498b0131a4075df8e7ec195f9444901c3cb400e；测试10937f18214d7bd28eefe96415878bce1b6787d2；工作流e9c87aba1c7cd6e0fcc651f4e2c87f3b186bde1f。
- 当前Run状态：47775871160 IN_PROGRESS（Bootstrap尚未出现步骤）；47775890830 CANCELLED；包含最终Manifest断言的47775909602 PENDING。
- **状态：IMPLEMENTED_PENDING_RUN_VERIFICATION。** 在最新Run成功且远端Manifest status=TEST之前，不得把本项标记为完成。之前已通过的归档链路SHA验证仍有效，但其Manifest顶层status=FORMAL是修复前行为。


## 13. 云端常备Python运行环境（2026-12-07，北京时间）

**用户已授权本对话一次性完成本专项9项任务；本对话负责本专项新增环境文件、共享Bootstrap相关核对及受影响workflow接入。**

### 13.1 只读盘点结论

- 历史只读Runner审计Run：47761819616；Runner服务均为active/running，Listener分别位于`/opt/actions-runner`和`/opt/actions-runner-2`。
- Runner名称：`tencent-cloud-runner`、`tencent-cloud-runner-2`；两者日志均显示主机名`VM-0-16-ubuntu`，即同一台云主机上的两个独立Runner安装。
- 两个Runner分别使用独立Actions工具缓存路径：`/opt/actions-runner/_work/_tool/Python/3.11.18/x64`及`/opt/actions-runner-2/_work/_tool/Python/3.11.18/x64`；历史运行均成功设置CPython 3.11.18。
- 两个Runner使用同一云端资产根目录`/var/lib/ashare-cloud-assets`。共享虚拟环境方案可行性仍需通过本专项Provision workflow核验实际服务账户、目录权限及双Runner读写。
- 历史SMTP workflow Run 47776963095在Runner 2执行；SMTP接受并由用户确认QQ收件箱收到。该Run仅为既有一次性SMTP测试，不是本专项的测试授权。
- 代码快照缓存与Python虚拟环境是不同资产；虚拟环境不得放进`runtime/code/<commit-sha>`。

### 13.2 已提交的代码与配置

- 新增`requirements-cloud.txt`，统一requests、pandas、akshare、baostock、matplotlib运行依赖。
- 新增`scripts/activate_cloud_python.sh`：检查固定虚拟环境、Python 3.11及核心依赖，随后把虚拟环境加入当前Job的PATH。
- 新增手动workflow `.github/workflows/cloud-python-runtime.yml`：首次创建/验证固定虚拟环境，并通过两个并行Runner Job验证Runner 1与Runner 2。
- 常备虚拟环境目标路径：`/var/lib/ashare-cloud-assets/runtime/python/py311-cloud-v1`；安装后记录`runtime-manifest.json`和`requirements-installed.txt`。
- 已将15个常规业务/测试workflow切换为统一激活脚本，删除其`actions/setup-python@v5`和临时pip安装步骤。唯一保留setup-python的是一次性环境维护workflow；Bootstrap仍使用云端系统自带`python3`完成代码快照下载。
- 代码提交：`d94e57ea23ec459a8ea0865f134d9a9da7bdfb2f`（新增运行时及15个workflow接入）；`81943da39907a38bf1042008605a866eb52baeac`（补齐Sina历史回补workflow接入）；工作流清单同步提交：`cf6ffa57796bf4b7f863f1f0a376bff4bb8d8ea6`。
- GitHub已识别新workflow `Cloud Python Runtime Provision and Verify`，状态active，触发方式仅workflow_dispatch。

### 13.3 初版共享环境方案（已由13.4取代）

- 本小节记录初版共享环境方案的历史待办；该方案因Run 47781070001暴露动态库跨Runner问题而被13.4的双环境方案取代。
- 下一步由用户在GitHub Actions手动运行`Cloud Python Runtime Provision and Verify`，选择main。该workflow不运行行情采集、分析、扫描、报告、正式邮件、SMTP测试、回测或数据迁移。
- Provision Job将核验Runner身份、服务账户、资产目录权限；使用CPython 3.11创建虚拟环境并安装统一依赖。
- 随后的双Runner并行Job必须分别留下`tencent-cloud-runner.txt`与`tencent-cloud-runner-2.txt`，最终Job检查两份记录后才可标记双Runner通过。
- 如果目录权限、共享解释器路径或双Runner验证失败，停止，不修改Runner服务、不提升权限、不使用sudo、不删除既有目录；先报告需要用户在云端执行的最小命令，再暂停等待用户操作。
- 首次Provision成功后，仍需运行离线全量验证及受影响workflow的静态/定向检查；确认所有15个常规workflow不再使用setup-python/pip安装，并验证常备环境实际调用成功。
- 本专项不承诺单靠Python环境配置即可保证14:40开始后5分钟内收到邮件。Runner排队、Bootstrap、数据采集、分析报告和邮件投递耗时须另行测量。
- 未启动任何生产业务任务或测试邮件；未修改原始数据、业务策略、采集口径、数据路径和云端既有快照。



### 13.4 首次Provision失败原因及方案调整（2026-12-07，北京时间）

- 首次手动运行：Run [47781070001](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47781070001)。Bootstrap成功；首次共享虚拟环境创建及依赖安装成功；双Runner执行验证失败。
- 两个Runner执行共享环境时均报动态库加载错误：libpython3.11.so.1.0: cannot open shared object file。故障不是共享资产目录权限或pip依赖冲突，而是共享虚拟环境的Python解释器依赖创建Runner工具缓存中的动态库，无法作为跨Runner共享解释器。
- 首次共享路径 /var/lib/ashare-cloud-assets/runtime/python/py311-cloud-v1 不再作为正式运行目标；现存目录保留，不删除、不覆盖、不迁移，也不作为常规业务workflow的默认解释器。
- 用户明确同意改为两个Runner各自安装一套Python。采用Runner身份隔离路径：
  - Runner 1：/var/lib/ashare-cloud-assets/runtime/python/tencent-cloud-runner/py311-cloud-v1
  - Runner 2：/var/lib/ashare-cloud-assets/runtime/python/tencent-cloud-runner-2/py311-cloud-v1
- 每个Runner分别通过自己的 actions/setup-python@v5 工具缓存创建venv并安装同一份 requirements-cloud.txt；各自执行核心依赖导入与 pip check，保存独立版本清单。这样虚拟环境解释器与动态库依赖保持在同一Runner安装上下文内。
- Provision workflow改为两个并行Runner Job；每个Job记录实际RUNNER_NAME、主机、服务用户、Python版本及对应环境路径。最终覆盖检查要求两个Job分别由两个不同Runner身份完成，并检查两套环境及其依赖。
- 激活脚本现在按RUNNER_NAME严格选择对应环境；未知Runner身份直接失败，不回退到共享解释器。日常激活仅检查Python版本和distribution元数据，不重复pip安装、不运行完整依赖导入或 pip check，避免给14:40流程增加不必要初始化耗时。
- 新实现提交：
  - Provision workflow：873a547bb9310729351c331d5b77701014c4dabd
  - Runner身份选择激活脚本：7bc22c1799a3c475d7b9274fedf8efd4ba994444
  - 轻量化激活检查：c404fab49a421cb27eeecf4076f368f958f3eee6
  - Workflow inventory更新：dd67a39a669b1cdeb3f926c7e91e8d074eaaf5c0
- 对main当前19个workflow YAML进行只读静态审计：15个常规业务/测试workflow均至少调用一次激活脚本；这15个workflow中 actions/setup-python 数量为0、pip install 数量为0。Provision维护workflow保留setup-python和pip install，属于唯一预期例外；Bootstrap使用系统python3；两个云端迁移workflow是专用工具，不纳入15个常规业务/测试workflow统计。
- 其中 auction-analysis.yml 调用激活脚本2次，four-board-daily-close.yml 调用4次，符合多Job/步骤结构；并非重复安装。
- **当前状态：IMPLEMENTED_PENDING_NEW_CLOUD_PROVISION_AND_REGRESSION。** 代码和文档已更新；新双环境尚未在云端安装和验证。不能把本专项标记为完成。
- 下一步必须手动运行 Cloud Python Runtime Provision and Verify（main）。成功标准：两个不同Runner身份分别创建/复用本机环境；两份记录显示不同Runner；两套环境均能导入requests、pandas、matplotlib、baostock、akshare；两套 pip check 通过；实际磁盘占用被记录。
- Provision成功后，必须手动运行 Main Offline Full-System Validation，并检查最新main SHA的compileall、全量unittest和清理步骤。另需核对15个常规workflow激活脚本的接入位置和路径；不运行生产业务任务，不发送任何邮件。
- 若双Runner Job没有分配到两个不同Runner，或任一环境缺少动态库/权限/依赖，停止并报告，不删除旧共享环境，不修改Runner服务、不提权、不使用sudo；只有确实需要用户操作时才给出最小云端命令。


### 13.5 双Runner并发分配门禁与最终验证修正（2026-12-07，北京时间）

- 复核Provision workflow后补强双Runner分配：两个matrix Job在安装前分别写入slot身份标记，并等待两个Job同时到位；只有runner-a与runner-b的RUNNER_NAME不同，才继续安装。等待上限为6分钟，避免两个任务先后落到同一Runner而造成假覆盖。
- 每个matrix Job在创建环境的同一Runner上下文内执行激活脚本、核心依赖导入及pip check，并分别记录slot、Runner身份、主机、服务用户、Python版本和独立环境路径。
- 最终覆盖Job只读取两份验证记录、两个环境的manifest/依赖清单并统计目录大小；不再尝试从单个Runner跨执行另一个Runner工具缓存依赖的Python解释器。这避免容器/挂载隔离场景下由最终Job再次触发跨Runner动态库问题。
- 激活脚本现在显式export ASHARE_PYTHON_ENV，既写入GitHub后续步骤环境，也供当前验证步骤读取并记录实际路径。
- 补强提交：Provision并发分配门禁及manifest-only最终核验 b4b71fe64e28f386d0c51fc7d7af7758a82d17f5；激活路径导出 4f5edf138d32a5751e284fe2d688de23cec805bf。
- 以上是代码级修正，尚未通过新的云端Run验证；仍以13.4列出的成功标准为准。


### 13.6 Provision安全性与版本一致性补强（2026-12-07，北京时间）

- Runner并发门禁身份标记改为不依赖转义换行的纯文本写入；最终身份校验使用明确的Runner名称白名单。
- 环境创建的临时目录按Run ID和Run Attempt唯一命名；若目录已存在则停止并保留现场，不再自动删除临时目录。
- 最终覆盖Job比较两个Runner的 requirements-installed.txt，要求完整pip freeze结果一致；不一致则失败，避免两套独立环境悄悄漂移。
- 最终Job只读检查两个环境的Manifest、依赖清单和磁盘占用，不跨Runner执行Python解释器。
- 对应提交：d02cd6bc462523485e750f1661237d0e65fd2448（身份标记及白名单）；ddf863c776656497d0a0121bd431288bb892339e（保留staging现场及版本清单一致性检查）。
- 当前仍为代码实施完成、等待用户在GitHub Actions手动触发Provision workflow；Provision与Main Offline Full-System Validation两个云端验收Run均尚未执行。


### 13.7 单次手动触发完成Provision与离线回归（2026-12-07，北京时间）

- 为减少用户操作次数，Provision workflow新增 main-offline-regression Job；依赖双Runner独立环境验证成功后才执行。
- 该Job使用实际分配Runner的本机Python环境，依次执行：轻量激活、五项核心依赖真实导入、15个常规业务/测试workflow静态接入审计、全仓compileall、完整unittest discover。
- 回归环境设置独立临时数据/结果/研究/诊断目录，SMTP与归档凭据为空；不发送邮件、不访问或修改正式行情数据、不触发生产业务任务。测试结束后仅清理本次Run专用临时目录。
- 因此用户只需手动触发一次 Cloud Python Runtime Provision and Verify：同一Run先创建并验证两套Runner环境，再执行全量离线回归；无需再单独手动触发Main Offline Full-System Validation。
- 该扩展提交：bfe848d86b84286cc6a2917d9d14491ccd7e089f；工作流清单更新：c451273ce3e731ef28ac15b7f87c180023b8b6fb。
- **当前状态仍为IMPLEMENTED_PENDING_CLOUD_RUN。** GitHub代码已提交；尚未运行新Provision workflow。下一步唯一用户操作是在GitHub Actions手动运行该workflow并选择main。运行后由本对话读取全部Job日志、双Runner身份记录、环境大小、pip freeze一致性、静态审计、compileall和单元测试结果；只有全部通过才能把九项专项任务标记为完成。


- Provision workflow的Runner并发身份标记格式已修正为纯Runner名称文本，提交：32c915102d0302a41d80811c170dd3ad9a47579f。


### 13.8 Run 2结果及当前步骤环境变量修复（2026-12-07，北京时间）

- 用户触发Run 47784043158（main SHA 2ab032c62e23b88f40f0b2ce954ad4628ca7e976）。Bootstrap成功；两个Runner matrix Job确实分别分配到tencent-cloud-runner-2（runner-b）与tencent-cloud-runner（runner-a）。
- 两个Runner均已在自己的路径成功创建独立Python 3.11.18环境，五项核心依赖全部安装成功，pip check均输出“No broken requirements found.”；两边依赖版本完全一致：requests 2.34.2、pandas 3.1.2、matplotlib 3.11.2、baostock 0.9.4、akshare 1.20.74。
- 两边失败在验证步骤写入Runner验证记录时，日志均显示ASHARE_PYTHON_ENV: unbound variable。根因：脚本仅写GITHUB_ENV/GITHUB_PATH文件，GitHub只会在后续步骤加载，不会改变当前shell进程环境。
- 已修复 scripts/activate_cloud_python.sh：除写入GITHUB_ENV/GITHUB_PATH外，当前进程立即export ASHARE_PYTHON_ENV，并将本机venv/bin前置到当前PATH，确保当前步骤及后续步骤都使用对应Runner自己的Python。
- 修复提交：f6663396a8b5c74de881da6a4b2564b86b4781bb。
- 本次Run未执行verify-runner-coverage及main-offline-regression；因此双环境最终门禁、环境磁盘大小、全量compileall和unittest尚未完成验收。
- **当前状态：两套环境已安装且核心依赖/pip check通过；等待在最新main SHA f6663396a8b5c74de881da6a4b2564b86b4781bb重新触发Cloud Python Runtime Provision and Verify，验证激活步骤、双Runner覆盖、版本一致性和完整离线回归。**



### 13.9 双Runner常备Python环境与main离线回归最终验收（2026-12-07，北京时间）

- **最终验收Run：** [47787864086](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47787864086)，Run #6，workflow `Cloud Python Runtime Provision and Verify`，结论SUCCESS；触发事件代码SHA及Bootstrap实际检出SHA均为 `66ac3178f247392dad31002e7ff5f42e1893911b`。
- 本次Run全部5个Job通过：Bootstrap、两个Runner Provision matrix Job、verify-runner-coverage、main-offline-regression。两个matrix Job实际分别分配到 `tencent-cloud-runner` 与 `tencent-cloud-runner-2`，同机名 `VM-0-16-ubuntu`，服务用户均为 `actions`；覆盖门禁再次核验身份不同。
- 两套独立持久环境均为Python 3.11.18，路径分别为：
  - `/var/lib/ashare-cloud-assets/runtime/python/tencent-cloud-runner/py311-cloud-v1`
  - `/var/lib/ashare-cloud-assets/runtime/python/tencent-cloud-runner-2/py311-cloud-v1`
- 两边均显示 `PERSISTENT_ENVIRONMENT=ALREADY_PRESENT_AND_VALID`，本次未重装依赖。两边成功激活并加载本Runner自己的libpython动态库；`LD_LIBRARY_PATH`分别指向各自 `/opt/actions-runner/_work/_tool/Python/3.11.18/x64/lib` 与 `/opt/actions-runner-2/_work/_tool/Python/3.11.18/x64/lib`。两边依赖导入及 `pip check` 均通过，版本一致：requests 2.34.2、pandas 3.1.2、matplotlib 3.11.2、baostock 0.9.4、akshare 1.20.74。
- 双环境Manifest与依赖清单均存在，`requirements-installed.txt`逐字节一致；本次实测磁盘占用各约450M。验证记录保存在 `runtime/python/verification/47787864086/`。
- main离线回归Job通过：常规业务/测试workflow激活脚本静态审计通过，全仓应用与测试模块compileall通过；完整unittest结果为 **296 tests / 296 passed / 0 failures / 0 errors / 0 skipped**（日志：`Ran 296 tests in 0.707s`、`OK`）。此前唯一失败的 `test_reads_sina_baseline_and_maps_stock_to_industry_and_concept` 已在本次执行中通过。
- 本轮代码修复：
  - `1e9aa4a2b773422a5db1c585538d03d2f2f0be00`：修复 `scripts/activate_cloud_python.sh`，按Runner自身Python home补齐 `LD_LIBRARY_PATH`，使无 `setup-python` 的独立Job可加载libpython。
  - `66ac3178f247392dad31002e7ff5f42e1893911b`：只修正 `tests/unit/test_market_context_analysis.py` 测试夹具，在模拟完整成员快照manifest中补上 `status: PASS`；没有放宽或修改生产侧完整性判断。
- 离线回归使用本次Run独立临时data/results/research/diagnostics目录；SMTP与邮件收件人配置为空，归档写入凭据为空。临时验证目录清理步骤成功。未触发正式采集、扫描、竞价、回测、优化或正式邮件；未改动原始行情、历史快照、生产结果、旧共享Python环境或其他持久资产。
- **专项状态：VERIFIED_EXECUTION。** 常备Python双Runner环境、动态库激活、依赖验证、15个常规workflow静态接入审计、全仓compileall及main离线全量单测均已取得云端执行证据。后续如变更运行时依赖或激活脚本，须重新执行本workflow验收。


## 14. 14:40深市异常、14:46入口及邮件/归档失败修复（2026-12-07，北京时间）

- 历史深市无候选问题：Run [47771505553](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47771505553) 四板块K线采集均100%且请求错误为0；深市分析整板失败并输出0候选。根因是个别股票前序日线不足5日，旧分析路径未逐股排除，导致板块任务整体中断。后续分析代码已将其按单股 `insufficient_prior_daily_history` 排除，不再中断整板。
- 修复后正式运行 [47793220022](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47793220022)：沪主板1633/1633、深主板1420/1420、创业板1370/1370、科创板607/607，四板块覆盖100%，请求错误0；候选数分别39、20、6、1，合计66。
- 14:46独立定时入口已从正式定时链路移除，统一由 `.github/workflows/four-board-afternoon-scan.yml` 工作日14:40单一入口负责。当前 `four-board-1440-collection.yml` 仅保留手动诊断/补采，无schedule/cron。
- Run 47793220022 的邮件状态为 `SMTPServerDisconnected('Server not connected')`，归档为 `URLError(TimeoutError('The write operation timed out'))`。只读诊断发现原MIME邮件17,302,622 bytes，含66张内嵌PNG（8,335,719 bytes）及2个CSV附件（4,437,610 bytes）；报告JSON为91,009,309 bytes，全部归档文件合计约103.8MB。诊断未发送邮件、未写正式归档。
- 修复提交 [e7caa8d07c8582e3fafce0b63f9fad2aeaf55a0a](https://github.com/Mingo-000/ashare-market-scanner/commit/e7caa8d07c8582e3fafce0b63f9fad2aeaf55a0a)：邮件仅对内嵌副本做1400px/128色PNG优化，不改本地原始图表；SMTP超时由25秒提高到120秒，按服务端SIZE能力检查大小，遇到连接状态不明时不盲目自动重发；归档对超过8MiB且gzip确有收益的文件生成归档专用.gz副本，原始本地文件不变，manifest记录原/压缩路径及双SHA256；GitHub API超时提高到120秒；增加相同Run、相同文件哈希的归档幂等恢复，并在ref更新超时后回读确认。
- 报告层验证Run [47798236301](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47798236301) 使用SHA e7caa8d...，全部成功：编译通过，18项测试全部通过；隔离归档集成测试将13,000,014字节JSON压缩为31,609字节，reports/test路径写入、manifest和gzip解压回读SHA256全部通过。测试归档为 `test/reporting-test-47798236301/`，不是正式报告。
- 生产报告只读诊断Run [47798572701](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47798572701) 使用优化后的代码重建MIME但没有发送邮件：66张图仍全部内嵌；MIME总大小由17,302,622降至9,243,571 bytes（减少约46.6%）；内嵌图像由8,335,719降至2,369,917 bytes；两个CSV附件保持原样。此结果证明邮件载荷明显缩小，但不等于SMTP已接受正式邮件。
- **当前状态：代码修复已提交；报告层18项测试和隔离归档远端回读通过；生产报告邮件载荷诊断通过。正式SMTP接受、正式报告归档及正式归档回读仍须下一次真实14:40工作流执行验证。** 不得把本次测试归档或只读诊断标记为正式交付成功。


### 14.1 邮件减负、低分候选制图策略与并行交付（2026-12-07，北京时间）

- 用户明确确认：移除邮件中的「全市场逐股筛选结果.csv」附件，但不删除该CSV；它仍由14:40报告层生成、参加质量检查，并保留在云端结果和GitHub reports归档。邮件只附「候选股票明细.csv」。
- 评分小于80分的股票仍然属于A/B策略候选，继续显示在邮件正文及候选CSV；仅跳过日线图生成和邮件内嵌。评分80分及以上仍要求图表。该80分线仅用于控制图表/邮件载荷，不是选股、买入或剔除阈值；后续需依据回测收益率、成功率再校准。
- GitHub reports归档不上传14:40报告的charts目录图片，manifest记录排除的图片路径；其余报告、全市场CSV、候选CSV、邮件正文快照和运行清单继续归档。云端图表原件保留。
- 14:40采集、分析、评分、报告生成只执行一次。质量门禁通过后，使用同一份报告产物并行执行SMTP邮件发送与GitHub归档，不启动第二套策略程序。两条交付通道分别记录最终状态。
- 代码修改涉及：邮件模板、报告呈现、报告质量门禁/归档文件选择、14:40编排及对应单元测试。main提交序列：b3e302b5d515aff7e0563a900c3206c22fa3ab89、71bc4ae2d3cb863d869495a538e0a50d6e67698d、8c641951509241bf837369adecedc45344a27562、7729a06a53aeca87a449b4900924b83c3348fb19、21574866691bed73def2ea72bba358d3a22f0376、dd59ed0548b0d183836d2ab8db04f0ed05de8908、57047e0d8245cb6c251d6e5329bc13bd08a1daef、0ee86856ffc0b49113ee1880f8b64ae9920462aa。
- 当前状态：代码已推送main；报告层测试工作流由main push触发，等待云端结果核验。尚未进行真实14:40运行；正式邮件SMTP接受、正式归档commit及远端回读仍须实测。


### 14.2 14:40并行交付改动的云端回归验收（2026-12-07，北京时间）

- 最新main SHA：fdf35cc7c1aace403d6d1be66fd552a23ea6e940。
- 最终验收Run [47805149401](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47805149401)，workflow：Reporting Layer Unit, Contract and Archive Tests，结论SUCCESS。
- Bootstrap成功；常备Python 3.11.18环境激活成功；reporting/notifications compileall通过；新增14:40 orchestrator py_compile通过；报告、通知及归档相关 **23项单元测试全部通过**。
- 隔离GitHub归档集成测试通过：reports分支测试路径 test/reporting-test-47805149401；内容commit e743281b092dc904bbfbf5940eaacc648cd43cb3；receipt commit 33acc437d23238233142872ddc7b1ec539acb1d1；报告文件SHA256回读一致；13,000,014字节JSON压缩为31,609字节并成功解压及SHA256校验。该Run不发送正式邮件、不触发正式14:40业务扫描。
- 中间两次CI失败均为测试夹具/断言仍沿用旧的双CSV邮件契约；已将模板测试改为传入正式候选CSV文件名并核对全市场CSV不作为邮件附件。最终Run全部通过。未恢复全市场CSV邮件附件。
- 当前实现：全市场逐股CSV继续生成、质量检查并归档；邮件只附候选CSV。评分低于80分候选保留在候选名单/CSV，但跳过图表生成和邮件内嵌；80分及以上仍要求图表。80分只控制图表展示，不改变策略候选资格。
- GitHub reports归档排除14:40报告的charts目录图像，manifest列出排除文件；云端图表原件不删除。报告Markdown不再生成指向未归档图表的断链。
- 14:40采集、分析、评分和报告只运行一次；质量门禁通过后，通过同一Python进程中的两个并行交付任务分别执行邮件发送和GitHub归档，不启动第二套策略扫描。
- 本次只完成代码、单元测试、编排编译及隔离归档验收。**正式14:40生产运行尚未执行；SMTP_ACCEPTED、正式reports归档回读、邮件与归档并行耗时均未验收。**

## 15. 三时点业务闭环与调度收敛（2026-12-08，北京时间）

**用户授权：** 一次性处理业务代码与任务编排，统一09:26、14:40、15:30的采集/分析依赖，消除重复采集和旧日期数据误读；09:30与17:10不再作为独立业务调度。遵守此前“生产调度暂时停止、先优化代码”的要求，本轮不恢复任何三时点Cron，不触发正式采集或正式邮件。

### 15.1 09:26竞价闭环

- `.github/workflows/auction-analysis.yml` 保留一个手动入口，内部按collect→analyze顺序执行；collect阶段同时采集09:26市场环境及竞价源记录，analyze阶段只读取本次交易日持久化输入，不再重新采集。
- `.github/workflows/market-indices-sina.yml` 移除09:26/15:30独立Cron，保留手动诊断入口；消除市场快照与业务主流程重复调度。
- `ashare/reporting/auction.py` 先生成邮件草稿并完成报告质量检查，不再在报告构建函数内提前归档。
- `ashare/orchestration/auction_analysis_task.py` 仅在输入状态为AVAILABLE且报告质量PASS时发送竞价邮件；邮件后更新报告与Manifest通知状态，再归档同一份报告。输入不完整、质量失败或SMTP未接受时返回失败，不将PARTIAL标记为正式交付。
- 竞价通知及归档凭据仅注入analyze Job，不注入collect Job。

### 15.2 14:40盘中闭环

- `.github/workflows/four-board-afternoon-scan.yml` 保留唯一14:40业务入口（当前仅手动）；依次采集市场环境、四板块14:35–14:40 K线，再执行分析、评分、图表、报告、质量门禁、邮件和归档。
- `ashare/orchestration/afternoon_1440_task.py` 的正式交付门禁现在同时要求报告质量PASS及`overall_status == PASS`。市场环境或任一板块输入不完整时，只允许保留诊断结果，不允许正式邮件和归档。
- `four-board-1440-collection.yml` 继续仅用于手动诊断/补采，不增加第二个定时入口。

### 15.3 15:30收盘闭环

- `.github/workflows/four-board-daily-close.yml` 新增`close-analysis` Job，依赖市场环境采集和`auction-pool`完成；`auction-pool`依赖四板块日线采集完成。因此完整顺序为市场环境、股票池更新、四板块日线、涨停池冻结、收盘分析、报告、邮件、归档。
- `ashare/orchestration/daily_close_task.py` 读取日线时限定`end_date=trade_date`，并要求四板块每只当前股票均有该交易日K线；任一板块日期落后、股票缺失或市场环境不完整即阻断分析交付，不再用历史旧K线补位。
- 收盘报告质量检查先于邮件发送；质量通过后发送邮件、更新Manifest通知状态，再归档。邮件和归档状态分别核验。
- `four-board-daily-close-analysis.yml` 保留人工恢复入口，但移除17:10 Cron，不再作为正常业务接续入口。

### 15.4 调度状态与周期任务

- 09:30、17:10独立Cron已移除；09:26、14:40、15:30三个主业务Cron及市场快照独立Cron当前均暂停，等待最新代码回归和隔离端到端模拟验收后再单独恢复。
- 当前主业务入口均保留workflow_dispatch，便于受控诊断；本轮没有触发任何生产业务入口。
- 每周最后一个交易日16:00的成分股快照任务不属于三条主业务闭环，本轮未调整。
- 任务入口统一使用main代码、同一Run ID和交易日期；各业务分析阶段只读取其前序采集产物，不在分析阶段重新采集。

### 15.5 代码提交与验证

- 主要业务代码提交：`10f93052`、`08013d9d`、`4fd138b1`、`fc37cc2e`、`4517e100`、`339ac3a0`、`46d906ff`、`ac2be55b`、`56d9c455`、`09033b39`、`5935c519`、`55b9b808`、`c25a54e5`、`ec607edd`、`16f290a3`、`326a74e0`。
- 主要Workflow提交：`0f392f54`、`0fe3f9ad`、`5e907a99`、`9470c186`、`78b493e5`、`38d6e1aa`、`27774a64`、`4995c8d1`、`d4b28e6a`、`d4611e4e`、`3e1bf615`、`8d3e7da2`、`03e2551e`、`b58c2c0e`。
- 新增/更新回归：`test_auction_analysis_orchestration.py`断言不完整输入阻断正式邮件、归档并在Manifest记录阻断状态；`test_reporting_auction.py`核对草稿生成与归档顺序；新增`test_daily_close_orchestration.py`覆盖旧交易日K线拒绝及当日数据接受。
- Reporting/Orchestration隔离回归Run [47865099996](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47865099996)，执行SHA `3e1bf61594eb1ffdf9ee6512aaa016336455f47f`，Bootstrap、Python环境激活、编译、**27项定向单测**、隔离reports归档及SHA256回读均SUCCESS。
- 后续Run [47865423195](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47865423195)、[47865562265](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47865562265)、[47865823342](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47865823342) 均完成定向编译、27项单测及隔离归档回读，结论SUCCESS。
- **最新业务代码验收Run [47866798773](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47866798773)**，执行SHA `326a74e0c7d7cf0e10d5889ba9ee8a99a0e4cfd1`；Bootstrap、Python激活、相关模块编译、**27项定向单测**、隔离reports归档及SHA256回读全部SUCCESS。新增加的竞价Manifest阻断状态断言通过；报告Manifest状态为TEST，压缩文件解压SHA256核验通过。
- **尚未完成的验收：** 最新main SHA的全仓compileall及296项全量单测尚未重新执行；三个时点完整隔离端到端模拟尚未完成；正式生产SMTP接受、正式报告归档回读尚未实测。不得据此恢复生产Cron。
- 本轮仅执行代码/文档提交及隔离测试工作流；未触发竞价、行情采集、策略生产扫描、正式邮件、回测、历史回补或生产数据清理。

## 16. Strategy Performance & Feedback — Phase 1 event-contract audit (2026-12-08)

- 本轮从main最新基线 `02ae77d7f1f232c0ff10e93671fcc3fb450e34b1`开始核对。用户指定的 `docs/MASTER_LEDGER.md` 第 `9.128` 节在当前main文件中不存在；已按当前有效主台账第12–15节及其后续内容核对，没有引用旧分支或旧版本替代。
- 已完整复读 `docs/STRATEGY_PERFORMANCE_FEEDBACK.md`、`docs/RESEARCH_LAYER_ARCHITECTURE.md`、`docs/RESEARCH_LAYER_IMPLEMENTATION.md` 和专项测试计划。
- 已检查 `strategy_result_v1`、Strategy Engine/Registry/Parameters/Scoring，以及三个实际调用方：`daily_close_task.py`、`afternoon_1440_task.py`、`auction_analysis_task.py`。当前结果Envelope的rank仍为null；14:40在解包后另行排序；竞价信号日期可能与09:26决策日期不同；三个调用方均未接入Research快照持久化。
- Research-only代码增强：`ashare/research/events/recommendations.py` 增加独立signal_date/decision_date、decision_timestamp与occurrence identity、身份精度标签、opportunity_series_id，以及价格/上下文/lineage缺失状态；适配器保留竞价源signal_date。没有把series key冒充独立交易机会episode。
- 新增五项事件契约专项单测（含日期/决策语义、事件发生标识、机会序列键、无效价格及旧快照兼容）；同步更新设计文档、实施文档和测试矩阵。文件级提交：`4f50f9ca5fab08be44d00a048813702a1437f763`（Research事件契约）、`6c1aaea1323e4de3ed17feba7499bd780ebbe51b`（事件契约测试）、`f93f1d028c1b1b84cb44abf0cf2335970a52f82f`（实施文档）、`72b2f1104135d02a166ded4bd556f6cd379476ac`（专项设计文档）、`d52aa675076477417ff7768e6ca362a0d0216c9b`（测试矩阵）、`b0be50917ac0e99a284c8150e39b9a20d1fc76d3`（正价格校验）、`d138f5d5275aa8fa3c1348b26818cf8e3836daf3`（无效价格及旧快照兼容测试）、`a63a28a1c17e55b8486039cbd0875897736ffba2`、`b99a7f2d6dd299daf8e88be1544e69a4263d9a21`、`22eecd5b3dd49d922b20011f3c95aa0e475f9b8e`（文档台账同步）。
- **当前状态：`PHASE_1_RESEARCH_CONTRACT_IMPLEMENTED_PENDING_RUNNER_TEST`；Phase 1整体尚未验收完成。** 当前改动未在Runner执行测试。历史快照覆盖、云端点时数据覆盖和实际价格语义尚未完成只读核验。
- 三个生产调用方的自动快照接入属于编排/生产边界，未修改；必须另行提交精确接入点、参数/时间/价格/上下文来源及失败隔离方案，并取得用户二次确认。未创建Research workflow或Cron，未触发生产采集、扫描、邮件、历史回补、回测、Shadow或优化。
- 下一步：先在精确最新main SHA执行Research专项测试及离线全量回归并保留Run证据；补齐无效价格与旧快照兼容测试；再提交三个调用方的独立接入审批方案。Phase 1通过前不得进入Phase 2。


## 17. 三时点历史输入只读预检（2026-12-08，北京时间）

- 用户指定历史基准日：2026-12-07；目标时点：09:26、14:40、15:30。
- 已核对main：此前09:26 Run 47873623864未执行历史回放，因实时09:26时间门禁失败；此前14:40/15:30失败Run也不构成历史数据可用性结论。
- 现有14:40 E2E workflow会执行采集并读取正式SMTP配置，不能直接用于本次历史回放；本轮不触发该workflow。
- 新增只读手动workflow：`.github/workflows/historical-three-timepoint-preflight.yml`，只读检查09:26竞价最终记录/前序涨停池/市场快照，14:40冻结Manifest及四板块K线快照，15:30四板块日线及市场快照。没有写入数据、报告或归档，不发送邮件、不进行实时采集。
- workflow inventory已同步。代码提交：`4d9e73ff89da481171fbfd6cc95821e3c1806107`；清单提交：`f4328ef0063f59e801f245f30c936e848444998a`。
- 当前只读预检workflow已被GitHub识别为active；尚未运行。当前连接未提供Actions workflow_dispatch触发能力，需用户在GitHub Actions页面手动触发，输入日期保持`2026-12-07`。
- 预检成功后，依据真实快照可用性再确定三个时点的隔离分析/报告/邮件MIME/归档回读测试路径；不以测试夹具冒充真实历史表现。生产Cron继续暂停。


## 18. 12月4日收盘涨停池补建（2026-12-08，北京时间）

- 只读预检Run [47877057470](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47877057470) 的原始日志确认：09:26前序信号日期解析为2026-12-04；唯一缺失的前序涨停池文件为 `data/auction_daily/2026-12-04_pool.csv`。四板块日线历史文件的最新日期均为2026-12-04；12月7日当天日线尚未采集是另一个日期问题，不影响构建12月4日涨停池。
- `ashare/collectors/preparation/auction_pool.py` 的 `build_prior_limit_up_pool_snapshot("2026-12-04")` 会读取截至12月4日的四板块日线，提取沪深主板收盘涨停记录，并写入 `auction_daily/2026-12-04_pool.csv`；文件不可变，内容一致时幂等返回 `ALREADY_EXISTS`。
- 为避免重复采集日线、覆盖当前股票池或触发15:30收盘分析/正式邮件/正式归档，新增独立手动workflow `.github/workflows/historical-auction-pool-rebuild.yml`，只调用既有 `auction-pool` 任务，使用云端常备Python；无SMTP、无归档写入、无日线采集。
- workflow提交：`eec7c1fd87f118da244061645e8aa1857c7606bb`；workflow inventory同步提交：`4c2124e6ee3415c411d83c2566fd032fe7e5679c`。
- **待执行：** 当前GitHub连接未提供Actions workflow_dispatch触发能力，需用户在Actions中手动启动该workflow，`trade_date=2026-12-04`。启动后再核对Run日志和云端目标文件；成功前不得宣称涨停池已生成。生产Cron继续暂停。


## 19. 历史日期任务兼容调整（2026-12-08，北京时间）

- 用户确认：09:26日期输入留空默认当天；14:40不增加额外功能；15:30历史任务复用已有canonical股票池，不刷新当前股票池；生产Cron继续暂停。
- 09:26：.github/workflows/auction-analysis.yml 已有可选 trade_date 字符串输入，留空时由采集器默认北京时间当天。当前主数据源AKShare stock_zh_a_hist_pre_min_em 是当日竞价接口，ashare/collectors/auction.py 明确限制 trade_date 必须等于北京时间当天。未删除该限制、未切换新浪、未伪造历史竞价记录。**因此日期输入控件已存在，但任意历史日期的真实竞价数据采集仍不支持；需要具备历史竞价数据能力的原数据源接口/供应商后，才能安全开放历史采集。**
- 14:40：按用户确认“不用增加”，本轮不修改14:40采集、快照复用或分析代码，也不触发14:40 workflow。
- 15:30：更新 .github/workflows/four-board-daily-close.yml，移除会刷新当前股票池的 universe-refresh Job；daily-boards 直接依赖Bootstrap并复用云端已有canonical股票池。保留历史 trade_date 传递、四板块日线采集、涨停池冻结、市场环境采集、收盘分析、报告、邮件和归档依赖顺序。完整业务入口仍需选择 collection_mode=all。
- Workflow inventory已同步说明15:30复用股票池、不执行刷新。
- 修改提交：15:30 workflow d80f4ed7c2dbab9b88f982353575deaed7999efc；workflow inventory b0683c64fc35010eede87f44f394ed0f4606c956。
- 静态核对：股票池刷新Job已不存在；四板块日线仍依赖Bootstrap；涨停池仍依赖日线完成；收盘分析仍依赖市场环境和涨停池；历史日期仍传入采集与分析；workflow无schedule触发器。
- 未触发任何workflow、云端采集、正式邮件或归档；未恢复Cron。当前连接没有可用的Actions workflow_dispatch调用工具，因此尚无Runner测试Run、双Runner结果或端到端验收Run ID。不得将代码提交或静态核对标记为业务验收完成。


## 2026-12-08 14:40与15:30链路补充核验

- 用户要求：完成14:40完整业务链路实际运行及数据/报告/邮件/归档验收；每日股票池更新代码放在15:30采集层之前；09:26竞价暂不测试；生产Cron继续暂停。
- 14:40既有失败Run：[47888036044](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47888036044)，执行SHA `c2bab0c08782a867d76aeff72659e4b7af8a265c`。Bootstrap成功，37项专项单测通过；实际输入`TRADE_DATE=12/7`未规范化，市场环境BaoStock交易日历收到非法日期，审计目录写入亦因日期斜杠失败；随后市场K线采集因`Invalid trade_date: '12/7'`退出。分析Job跳过，未形成正式报告、邮件或归档验收。不得把该Run视为成功。
- 已在14:40 workflow增加交易日期规范化：接受`YYYY-MM-DD`及当前年份的`M/D`、`M-D`，拒绝未来日期；规范化结果写入后续步骤环境。修改提交：`c1a637d08785051aafbb6d1a368b1cd45ff61913`；换行写入修正提交：`6ee55885890bc2197e4ca1a89baf354f65eef6dd`。
- 已在15:30 workflow的四板块日线采集之前增加独立`universe-refresh` Job，直接调用`python -m ashare.collectors.preparation.universe`。当日运行（未指定trade_date）先刷新BaoStock canonical四板块股票池；显式指定历史日期时跳过刷新，复用既有股票池，避免以当前成员替代历史成员。四板块日线Job依赖该Job；历史模式允许该Job为skipped。提交：`a4e1c9ecb0672953a8df90e9ce5999d512790baf`。
- Workflow inventory同步提交：`bf89b99b99bc3bdfe8d84a810540bf23909dc7fa`。
- 当前状态：代码与文档已提交main；**尚未触发新的14:40/15:30生产Run**，因为当前连接没有workflow_dispatch启动能力。故四板块真实采集完整率、新旧数据复用结果、正式分析/评分/图表/报告、SMTP真实发送、reports归档写入及回读均尚未验收；不得虚构Run编号或标记完成。
- 生产Cron保持暂停；09:26不测试；未执行正式采集、正式邮件或云端数据覆盖。


### 14:40既有Run #42补充核验

- Run #42：[47793220022](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47793220022)，执行SHA `1b60b0d9f00c2969cd9e32e5efb69f4a9e6ddb13`。四板块目标K线采集全部PASS：沪主板1633/1633、深主板1420/1420、创业板1370/1370、科创板607/607，总计5030/5030（100%）；市场环境PASS；策略分析生成66个候选；报告质量门禁PASS。
- 该Run实际补采发生于北京时间17:47左右，不是14:40准点采集。分析报告最终状态显示`email_status=ERROR: SMTPServerDisconnected('Server not connected')`，`REPORT_ARCHIVE_STATUS=FAILED`；因此没有邮件成功投递证据，也没有归档成功/回读证据。Run结论为failure，不能作为完整闭环验收通过。
- 当前`market_kline_task.py`按trade_date/run_id写入独立immutable Manifest；`afternoon_1440_task.py`按本次`ASHARE_COLLECTION_RUN_ID`读取精确Manifest。代码未实现跨Run新旧四板块快照内容比较、相同数据复用旧Run、差异留档并丢弃新生成数据。因此新旧数据复用规则**尚未实现/验收**；本轮未擅自触发重复采集或删除新旧数据。


## 20. 14:40历史补采正式Run验收结果（2026-12-08，北京时间）

- 实际Run：[47939841289](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47939841289)，Run #45，workflow_dispatch，trade_date规范化为`2026-12-07`，执行代码SHA `9d321c66165dd0b9878a92b2b9f5c38193aac531`；Run结论SUCCESS。北京时间执行区间07:00:00–07:04:34。
- 37项14:40专项回归测试全部通过；市场环境快照状态PASS，已有当日板块日快照正确识别为SKIPPED_ALREADY_COLLECTED。
- 四板块5分钟K线新采集：沪主板1633/1633、深主板1420/1420、创业板1370/1370、科创板607/607，合计5030/5030，覆盖率100%，bad rows=0，request errors=0。各板块新快照SHA：`c09f9b12c7bf1b7d80dc21a084ea92e2dfa3709b5dc2ac401dbd7361691748a1`、`3346663e51c39555cbae119b496be1f042a7685b18b76fbad015813aeac52ef7`、`d206d0cd7061c309c3f8d4b72d536b35b9e5658a6737fb490db3e5ee2475d558`、`5b60d540d5c8c320758b92a5022fd9c2b1498e1812f1de338d04c19a7984f00c`。
- 分析四板块均PASS，候选数：沪主板39、深主板20、创业板6、科创板1，合计66；overall_status PASS。报告质量PASS，生成图表，29张日线图内嵌邮件。
- SMTP日志：`SMTP_ACCEPTED_INLINE_DAILY_CHARTS:29`，表示SMTP服务器接受发送，不等于收件人最终投递/阅读回执。
- 归档成功：reports分支路径`daily/2026/2026-12-07/1440/47939841289`；归档Commit `34ad03cedae161047de8284817507e44d08f9280`，receipt Commit `64216b7e567456c76415d97fa6381934cfb689d9`。随后重新读取`email_body.html`（blob SHA `030337de12aa8fcd821562d551aba4c4a7f562ed`）和`manifest.json`（blob SHA `43ab41515b14084b2e813744a41a04245ddb4ce5`）成功；manifest status=FORMAL、archive.status=ARCHIVED，7个归档文件均有大小和SHA256记录。归档回读通过。
- 14:40日内补采、分析/评分/图表/报告、SMTP接受、归档回读，本次Run验收通过。此为北京时间12月8日07:00对12月7日14:40数据的历史补采，不是12月7日14:40准点运行。
- 新旧数据规则：旧Run `47793220022` 与新Run `47939841289` 分别保留独立immutable Manifest；四板块SHA不同，说明本次新建了新快照。当前代码/本次日志没有跨Run逐行比较并复用旧快照的证据，因此“内容一致时自动复用旧数据”尚未验收。未删除、未覆盖旧Run快照。
- 15:30每日股票池更新：当前main工作流静态核对显示`universe-refresh`位于`daily-boards`之前；本次Run不是15:30工作流，故股票池更新Job尚无本轮实际Runner验收。生产Cron仍保持暂停；09:26竞价仍按用户要求不测试。


## 21. 15:30历史补采失败修复与重跑准备（2026-12-08，北京时间）

- 15:30历史补采Run [47945109480](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47945109480)（Run #7，目标日期2026-12-07）失败。日志确认两个独立缺陷：①工作流将`12/7`原样传入市场环境与日线采集，导致BaoStock交易日历收到非法日期，市场环境审计路径也因斜杠被拆成子目录；②`ashare/collectors/daily.py`第250行`missing_by_stock={}`多缩进，造成`IndentationError`，四板块均在导入阶段退出。`universe-refresh`正确跳过；`auction-pool`及`close-analysis`因前置失败跳过。没有四板块日线、涨停池、收盘分析、正式邮件或归档成功证据。
- 修复：`daily.py`第250行缩进归位（提交`0bee80f53ee35a48ef221a51b6393bcffbe198fa`）；`collection_task.py`新增北京时间交易日期规范化，支持`YYYY-MM-DD`、当前年份`M/D`及`M-D`，拒绝非法/未来日期（提交`e50cf62acca2e3a4828357aa1cbd7f28d0a78d80`）；`runner.py`在所有任务分派前统一规范化CLI参数或`TRADE_DATE`环境变量，确保15:30市场环境、四板块日线、涨停池和收盘分析接收同一ISO日期（提交`ab83409e2210ece06e153c7844aaec549ebf2a40`）。
- 新增日期规范化单测：短日期转ISO、ISO保持不变、非法日期和未来日期拒绝（测试文件提交`baddd164130185e8d9436b7f50111b7935566a02`，测试清理提交`ea06db56b3a5b6264ade4953df2ae026f77ae8f7`）。
- `.github/workflows/four-board-daily-close.yml`在市场环境采集前增加`market_context_sina.py`、`collection_task.py`、`runner.py`编译及市场环境/日期单测；在每个板块日线写入前增加`daily.py`、编排模块编译和日线导入测试。任一预检失败都会阻断对应采集，避免再次出现运行到业务阶段才暴露语法错误。Workflow提交`464fad6295ec275f9793858a7a9aad648558e1cf`；`docs/WORKFLOW_INVENTORY.md`同步提交`8deb7ede0b875549719d64aa7180c7583e48c5d7`。
- 当前代码与文档已提交`main`。本次没有执行测试Run或15:30业务Run；尚无新的编译/单测Runner结果，也没有新的采集、报告、邮件、归档验收Run ID。需要从GitHub Actions手动触发`Four Board - 15:30 Independent Collection (1+4)`，参数`collection_mode=all`、`trade_date=2026-12-07`。该Run按正常正式业务链路执行，质量门禁通过后会发送正式邮件并归档。
- 生产Cron继续暂停；09:26竞价不测试；历史日期继续复用既有canonical股票池，不刷新当前股票池。未恢复调度，未执行本次重跑，未确认或声称正式业务闭环完成。


## 22. 15:30下游Job跳过修复与四板块日线并行提速（2026-12-08，北京时间）

- Run [47947336137](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47947336137)（Run #8，目标日期2026-12-07）表面结论SUCCESS，但仅Bootstrap、市场环境和四板块日线Job执行成功；auction-pool、close-analysis被跳过，未生成本次涨停池、收盘分析/评分、报告、邮件及归档。
- 根因定位：daily-boards依赖历史日期时按设计跳过的universe-refresh，其Job自身通过always()允许继续；但下游auction-pool、close-analysis未显式覆盖GitHub Actions默认的隐式success()状态检查。上游存在被跳过的祖先Job时，下游可能因此被隐式跳过。现已将两个下游Job改为always()并显式要求其直接业务依赖结果为success：auction-pool要求Bootstrap和四板块日线成功；close-analysis要求Bootstrap、市场环境、涨停池均成功。这样既允许历史股票池刷新Job按规则跳过，也不允许任何真实采集失败时继续正式分析/交付。
- Run #8四板块日线真实耗时：沪主板约38分35秒（1633/1633）、深主板约29分（1420/1420）、创业板约31分15秒（1370/1370）、科创板约20分59秒（607/607）；均为100%覆盖、0 API/处理错误。市场环境采集15秒，305/305行业概念快照，覆盖率100%。两台Runner各自串行承接两个板块，整段日线阶段约67分钟。采集器原实现对每只股票逐个串行调用BaoStock，单股请求约1.2–2秒；瓶颈是串行网络往返，不是数据校验或图表/报告阶段。
- 提速实现：ashare/collectors/daily.py改为使用ProcessPoolExecutor和spawn进程上下文，每个子进程独立登录BaoStock、独立持有会话，不在线程间共享BaoStock socket/session；默认每板块3个工作进程，允许1–4范围配置。15:30 workflow设置DAILY_FETCH_WORKERS=3。原有逐股数据校验、停牌字段规则、缺失/重复/无效数据统计、持久化冲突保护及严格PASS_100_PERCENT_COVERAGE门禁均保留；请求失败仍重试，未放宽完整率要求。每个请求返回独立耗时，避免并行后诊断耗时统计失真。
- Workflow及代码提交：bf496f20dc3ba19f7a4d7ae55ea547d44fa33bf4（并行采集初版）、6d6dae8104707f2e8f3c99ef6f9660efc532d025（15:30下游Job条件修复）、9d758d3b31d8191f5e5c1256d197bfc5e63e05d7（并行循环缩进修正）、9ccb34005329c57aff1f6816f2929602fa9f757e（保留单股请求耗时）、beba8fa1bc603b67af065406243b4c3dfefff9f3（并行度配置单测）。
- 当前状态：修改已提交main；尚未取得最新代码的Runner编译/单测结果，也未执行新15:30正式业务Run。并行提速幅度、BaoStock多进程会话稳定性、四板块100%数据完整率，以及涨停池/收盘分析/邮件/归档完整闭环，均须由下一次真实云端Run验证。若并行请求触发数据源限流或覆盖率失败，应降低DAILY_FETCH_WORKERS，不得降低数据质量门槛。
- Runner分配：本次Run #8实际分配为Runner 1执行沪主板、深主板，Runner 2执行创业板、科创板；与用户已确认的沪主板＋科创板 / 深主板＋创业板分组不同。此次修改保留现有双Runner和四个matrix Job，不额外拆Job；固定物理Runner分组尚未实现，后续须基于实际Runner标签/调度能力单独解决，不把当前分配描述为已固定。
- 生产Cron继续暂停；本次修改未触发正式采集、邮件、归档或恢复Cron。下一步在GitHub Actions手动触发15:30 workflow，选择collection_mode=all、trade_date=2026-12-07，核对预检、双Runner、每板块耗时与100%覆盖、涨停池、收盘分析、正式邮件SMTP接受、归档写入及回读。

## 23. 10:45隔离复制14:40端到端任务（2026-12-08，北京时间）

- 用户将原计划的10:30测试时点调整为10:45，准备在北京时间10:45手动启动。
- 当前工作流：`.github/workflows/four-board-1045-e2e-simulation.yml`；目标K线10:40–10:45；保留14:40 E2E完整步骤，包括输入暂存、依赖/回归检查、市场行业概念快照、四板块K线采集与冻结、分析评分、报告图表、质量门禁、SMTP邮件、test归档和远端回读。
- 独立隔离路径：`runtime/test-data/four-board-1045/<github.run_id>`；运行ID `test-1045-<github.run_id>`；测试结果、研究和诊断均走测试根目录；报告归档模式test。正式数据与14:40工作流不应被覆盖。
- 共享代码已支持10:45：市场环境版本1045已加入采集器和分析读取允许列表；runner/collection_task注册`market-context-1045`；分析阶段按目标时间动态读取市场快照版本；`TARGET_TIME=10:45`驱动10:40–10:45目标K线。
- 本次工作流尚未运行。用户将于北京时间10:45点击启动；启动后需核对四板块100%目标bar覆盖、市场快照、分析/评分、报告图表、SMTP接受、测试归档及远端回读。策略条件和参数沿用14:40版本，仅验证链路，不视为10:45策略已完成独立优化。
- 邮件副作用：质量门禁通过后沿用原SMTP和EMAIL_TO收件人发送。若不希望测试邮件发送，需在运行前明确调整并确认。
- 旧10:30工作流将移除，避免入口混淆；正式14:40工作流保持原样，Cron不变。


## 24. 10:45失败修复与下游时间解耦（2026-12-08，北京时间）

- 上次10:45隔离E2E Run [47973326131](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47973326131) 的真实结果：市场行业/概念快照PASS（1,119类、行情/成分快照覆盖率100%）；四板块目标K线沪主板1,632/1,633（99.94%）、深主板1,420/1,420、创业板1,370/1,370、科创板607/607；无请求错误、无解析坏行。分析层四板块均失败，根因是输入契约强制要求snapshot_version='1440'，拒绝采集层合法生成的'1045'。质量门禁因此阻断邮件和归档。
- 分析/策略输入契约修复：`DataVersion`的decision_time仅作采集来源元数据，不再要求固定时间；`Intraday1440Input`、`DailyCloseInput`、`AuctionInput`不再校验固定snapshot_version或decision_time；策略输入适配器不再按strategy_id绑定'1440'/'1530'/'daily'版本；市场环境分析及市场快照路径解析移除固定版本白名单，只接受安全的非空采集版本标识，仍严格读取同日期、同版本文件，不做跨版本回退。
- 14:40分析编排改为先读取本次不可变采集Manifest，再从Manifest获取target_time、target_interval和snapshot_version；逐股分析输入、市场环境读取、报告与run summary均使用采集层提供的元数据。分析Job不再通过TARGET_TIME环境变量自行定义时点。10:45 E2E Workflow已将TARGET_TIME收窄到唯一的K线采集步骤；报告/市场环境/summary验收均与采集Manifest比对，不再写死10:45或1045。采集步骤仍负责验证实际目标时间为10:45。
- 沪主板缺失目标K线修复：采集器在首轮请求后，只对目标bar缺失或请求失败的股票执行最多3次有界重试，退避0.25/0.50/0.75秒；恢复成功会清除已恢复的请求错误。最终仍缺bar的股票代码及逐股重试次数写入采集产物和Manifest。未放宽100%覆盖、0请求错误、0坏行的正式质量门槛。
- 回归测试更新：输入契约覆盖10:45/1045、任意采集版本；市场快照解析覆盖动态版本和路径安全；策略适配器覆盖1045；新增缺失目标bar重试恢复测试。10:45 Workflow定向测试列表已纳入输入契约和市场快照解析测试。
- 主要提交：`fa0186b8`（通用输入契约）、`a417d4bb`（策略输入适配）、`d394908c`（契约测试）、`34ed8a3c`/`0a066006`（市场快照动态版本）、`db403044`/`4deba2aa`（缺失bar重试）、`bd436076`（采集Manifest版本及诊断）、`5190eab8`（读取Manifest元数据）、`c346aba9`（分析编排读取采集Manifest）、`a53ca696`/`f2fd20d9`/`644c80fb`（10:45 E2E Workflow时间配置与动态断言）、`fe910314`/`2372901f`/`4f6b98a3`（回归测试）、`f58cbf3a`/`03118ebb`（竞价分析/策略移除固定时间门禁）、`3d699dcd`（输入契约文档）。
- **验收状态：代码和测试已提交main，尚未在云Runner执行本轮编译/单测，也尚未重跑10:45 E2E。** 因此不能宣称沪主板缺失bar已在真实数据源重试后恢复，不能宣称完整分析/评分/图表/邮件/测试归档回读已通过。需要触发新的10:45隔离E2E Run核验。
- 本轮未触发生产采集、正式邮件、正式归档或生产Cron；生产Cron继续暂停。10:45 E2E只有质量门禁通过后才会沿用原测试SMTP配置发送测试邮件并归档到test路径。

- 10:45 E2E预检门禁进一步扩展：对本轮涉及的contracts、strategy adapter、auction analysis/strategy、market-context resolver及盘中编排模块执行py_compile；定向单测增加strategy layer architecture、auction input contracts及auction strategy覆盖。Workflow更新提交：`d8cb9a12e973cf240c9168452919b0a60b40a7e2`。
- 竞价策略专项回归同步调整：源记录类型仍由采集层契约校验，但策略层不再因business_signal_time或source_timestamp的具体时钟标签拒绝数据；新增非固定时间标签仍可进入策略评估的单测。测试提交：`ab5e6375fce4d69ca9540cf19ac222a83e2ebfbe`。


## 25. 11:10隔离E2E版本与市场行情覆盖口径核验（2026-12-08，北京时间）

- 新增独立手动工作流 `.github/workflows/four-board-1110-e2e-simulation.yml`，以14:40完整E2E流程为基准，目标K线为11:05–11:10。采集步骤单独设置`TARGET_TIME=11:10`；市场环境通过采集任务`market-context-1110`生成1110版本；分析、策略、报告继续从本次采集Manifest读取时间、区间和版本，不在下游另设时间门禁。
- 11:10运行使用独立目录`runtime/test-data/four-board-1110/<github.run_id>`、独立结果/研究/诊断运行ID及test归档模式，不覆盖正式业务数据或14:40流程。工作流仅workflow_dispatch手动触发；本次未触发，待用户在北京时间11:10手动启动。质量门禁通过后会沿用原测试SMTP配置发送测试报告，并归档至reports/test。
- 11:10市场环境版本已加入采集层版本集合、runner任务入口和collection_task路由；工作流增加相关模块编译检查，并要求板块指数行情覆盖率与成分关系覆盖率均为100%。
- 10:45 Run [47973326131](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47973326131)市场数据口径复核：1119是成分关系主表中的全部行业/概念板块；305是主表中标记有板块指数行情来源的板块；814是只有成分关系、没有板块指数行情的板块。该Run的305/305指数行情全部采集成功，sector_daily_coverage=100%，成分关系覆盖率=100%，没有缺失/额外/重复/无效行情记录。接口3次请求均HTTP 200。故1119与305的差值不是采集漏数，而是数据源可提供指数行情的板块范围不同。报告应分别展示“全部板块”“有指数行情板块”“仅成分关系板块”，避免将814误解为行情采集失败。
- 该Run的板块行情记录中`volume_change_pct`和`volume_increase_ratio`为null；这是缺少可用的前一时点/成交量变化比较值，不代表当日板块指数行情没有采集。需另行审查前一时点快照匹配和成交量字段定义，不得把它与305/305行情覆盖率混为一谈。
- **撤销错误重试方案：**用户明确指出增加重试次数不能解决根因。已从`ashare/collectors/afternoon_1440.py`撤销目标bar缺失后的三轮重试及重试统计字段；从`ashare/orchestration/market_kline_task.py`撤销Manifest重试字段；移除重试恢复测试，改为验证缺失bar在首轮结果中被如实记录且不重试。保留`missing_target_codes`和100%覆盖门槛。沪主板目标bar缺失的首次请求根因仍未确定，不得声称已修复。
- 主要提交：撤销重试逻辑及测试（`934a486c`、`eb8eef66`、`0c832918`）；新增11:10市场环境版本及任务入口（`6ed7537d`、`9ede6e14`、`1360c49d`）；新增11:10 E2E工作流（`069dd5ae`，后续完善提交`0ee1e50d`）。
- **验收状态：**11:10工作流及代码已提交main，但尚未由Runner执行本次编译/单测，也未执行11:10 E2E。不得宣称11:10链路已通过。生产Cron继续暂停；未触发正式采集、正式邮件或正式归档。


### 24.1 盘中下游层时间配置彻底收敛（2026-12-08，北京时间）

- 用户明确要求：除采集层外，分析、策略评分、报告和归档层不再自行定义具体时间。已将生产14:40入口、14:40 E2E入口、10:45 E2E入口的`TARGET_TIME`全部收窄到对应K线采集步骤；市场环境采集仍由其采集任务自身指定版本。下游编排从run-scoped collection Manifest读取target_time、target_interval和snapshot_version。
- 分析层`extract_intraday_features`不再有14:40默认值；若调用方未提供采集Manifest/截止点，则返回`missing_collection_cutoff`，不根据可见K线最大时间自行推断，防止未来数据泄漏。特征字段`today_cum_volume_to_1440`改为通用`today_cum_volume_to_cutoff`。
- 策略层和报告/邮件模板移除14:40默认时间，仅展示采集Manifest提供的真实截止时间；如果没有则显示通用“采集截止”。
- 报告生命周期由盘中专用时间标签`daily_1440`切换为通用`intraday` report type。质量门禁、候选图表校验、图表归档排除规则继续保留；新正式归档路径为`daily/<year>/<date>/intraday/<run_id>`，隔离测试路径为`test/intraday/<year>/<date>/<run_id>`。旧`daily_1440`仍保留读取/重建兼容，不再由新盘中主流程调用。
- `reporting.rebuild`支持通用`intraday`类型；E2E验收不再要求分析/summary固定等于14:40或10:45，而是核对其与采集Manifest一致。14:40和10:45的绝对时间仅在对应采集步骤的配置/验证中出现。
- 新增单测：未提供采集截止点时，分析不得从K线数据自行推断截止时间；更新盘中分析、策略、报告、归档及重建测试为通用字段/类型。10:45 E2E预检已扩展compileall覆盖相关分析/策略/报告/模板/重建模块，并运行上述定向回归。
- 本阶段主要提交：`1b930006`（通用盘中分析截止字段）、`4dd90097`（策略标签）、`48c3bffd`（报告和图表字段）、`21f1b053`/`b0a3802f`（盘中编排改用intraday生命周期）、`aa6d416a`/`fcb6f453`（通用归档类型/路径）、`7c849d6f`（不推断截止点）、`74e7b0b0`（邮件模板）、`6343c5c3`（10:45回归扩展）、`0f673607`（14:40 E2E采集时间收窄）、`6a469c4f`（生产14:40采集时间收窄）、`878d9424`/`3644296d`/`6b161dd8`/`0270f9e7`/`cb7f1088`（测试）。
- **仍待云Runner验证：** 上述改动已提交main，但尚未执行新10:45 E2E Runner测试；因此缺失bar重试效果、完整四板块100%覆盖、分析/评分/报告、SMTP接受、intraday测试归档和远端回读均未验收。生产Cron继续暂停，未触发生产采集/正式邮件/正式归档。

- 最终复核发现前一轮并发更新后采集器文件未保留目标bar重试逻辑，已基于main当前文件重新落地并复核：仅对缺失目标bar/请求失败股票最多重试3次；返回与Manifest均含逐股重试次数；测试覆盖重试恢复、3次耗尽仍失败、正确使用data_root临时目录。最新重试代码提交`1465897ec2b47e2aa3ce3258d2fd3a7d33f06632`，Manifest提交`2fddc885b7c792782dd917e6333b33795d5a3daf`，测试提交`6f976f32af5472cf8c6420e3f0602538cc674ceb`。这项重试修复以当前main文件为准。


## 14:40北京时间定时启动验证（2026-12-08）

- 已新增独立工作流：`.github/workflows/four-board-1440-clock-validation.yml`。
- 调度：GitHub Actions UTC `06:40`，对应北京时间工作日 `14:40`（UTC+8）；另保留手动触发入口。
- 仅运行云端Runner启动检查，记录Runner名称、UTC/北京时间及主机NTP同步状态；若无法确认NTP同步则明确失败，不自动修改主机系统时钟。
- 不调用Bootstrap或任何业务任务，不读取/采集行情，不运行分析、策略、报告、邮件、归档，不触碰业务数据。
- 该验证Cron不等于恢复14:40正式生产Cron；正式生产调度仍保持暂停，需另行验收和授权。
- 首次定时执行尚未发生，状态为 `IMPLEMENTED_PENDING_SCHEDULED_RUN`。

## 2026-12-08 14:40任务异常隔离、结果保留与图片容量规则（用户已确认需求，架构评估待完成）

### 1. 本次问题基准

- 正式14:40 Run #55：[48004138717](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/48004138717)。
- 当次四板块目标K线覆盖：科创板607/607、创业板1370/1370、深市主板1420/1420、沪市主板1632/1633；沪主板缺失股票为603778，用户确认该股当时停牌。
- 当前失败暴露两类问题：①停牌股未被公共识别/处理机制正确识别；②单股或单板块异常可能使整条14:40任务无法交付，并导致其他已成功板块结果不能及时保留。
- 正常交易股票的数据完整性门槛不变：仍要求100%有效覆盖。容错只负责隔离异常、保留可用结果和输出真实状态，不得把PARTIAL伪装为PASS，也不得以容错名义放宽数据质量标准。

### 2. 用户已确认的异常分级机制

1. **一级：单股异常**——记录该股票异常并继续处理其他股票；不得因单只股票失败直接终止整个板块。
2. **二级：板块部分异常**——保留该板块成功处理的结果，状态标记为PARTIAL，并继续其他板块。
3. **三级：板块整体失败**——隔离失败板块，其他板块继续执行并保留结果。
4. **四级：系统级故障**——尽可能保留此前已经生成/上传的结果，停止存在风险的后续操作。

每一级均须留下足以排障的最简状态和错误记录。若异常涉及正常交易股票的必需数据缺失，该板块/整体不得标记为完整PASS；最终报告应如实区分PASS、PARTIAL、FAILED。

### 3. 结果保存与交付约束

- 用户明确不接受云端持久化输出目录，原因是云端空间不足；不得将新增的板块结果长期保存在云端持久化结果目录。
- 用户允许将本次运行结果保存到GitHub。优先评估GitHub Actions Artifacts作为运行附件，而不是把运行结果提交到业务代码分支。
- 最小保存目标：每个板块完成后尽早形成独立结果并上传/保存，使其他板块失败时，已成功板块的结果仍可恢复；不能等四板块全部结束后才统一保存。
- 可使用Runner临时workspace作为短暂生成/打包区，但不得依赖云端持久化输出目录。
- Actions Artifacts的保留期限、容量/配额、单个artifact限制及仓库当前设置尚未核实；实施前必须查证并说明限制。Artifacts并非永久存储。
- 应分别保留各板块成功结果及状态/Manifest，最终汇总层读取已成功上传的板块结果；失败板块不得阻断其他板块结果的恢复。
- 运行结果不作为常规提交写入main代码分支；原始行情数据和既有数据资产保护规则不变。

### 4. Action Log输出规则

- Action Log不输出全市场候选名单、逐股处理流水或大量中间细节。
- 只输出最终实际生成图表的股票，最多40只。
- 每只股票仅显示三个字段：**股票代码、股票名称、评分**。
- 另保留最简必要的运行状态、板块状态和异常错误摘要，以便判断PASS/PARTIAL/FAILED及排查故障；不得扩展为逐股全量日志。

### 5. 图片选择与名额分配（用户已确认）

- 图片总量上限：40张。
- 初始板块配额：沪市主板12、深市主板12、创业板8、科创板8，即**12:12:8:8**。
- 配额必须配置化，未来可依据回测结果调整；当前比例是初始配置，不是永久固定值。
- **不设置评分门槛**。评分仅用于板块内候选排序，以及板块名额释放后的跨板块补位排序。
- 各板块先按本板块评分由高到低使用自己的配额；某板块候选不足时，释放未使用名额。其他板块未入选候选再按评分由高到低补位。
- 某板块候选过多时，不得挤占其他板块的初始配额；只有其他板块候选不足、释放名额后，才允许补位。
- 不重复选择同一股票；最终展示数量不得超过40。总候选少于40时，展示实际可选数量，不人为补足。
- 图片数量限制只影响图表/邮件展示，不得删减完整候选结果；全部候选仍须完整保留在候选CSV及相应结果数据中。

### 6. 四板块执行架构：待评估，不视为已定案

用户要求先评估，不直接决定“四板块各自全流程并行”或“按流程阶段划分”。

当前main静态代码结构（本次核对）：
- .github/workflows/four-board-afternoon-scan.yml 当前为单一pipeline Job，运行于self-hosted、tencent-cloud、Linux、X64标签；流程包括公共准备、市场环境采集、四板块K线采集、分析/评分/报告/质量门禁。
- ashare/orchestration/market_kline_task.py 当前四板块采集按顺序调用collect_board()；每个板块内部使用ThreadPoolExecutor(max_workers=12)。
- ashare/orchestration/afternoon_1440_task.py 当前四板块分析使用ThreadPoolExecutor(max_workers=4)并行。
- 当前不是四板块各自全流程并行；实际形态是采集阶段板块串行、板块内部多线程，分析阶段四板块并行。
- 采集层已有板块级时间戳JSON产物，但总Manifest在全部板块结束后统一生成；分析层板块结果主要暂存在内存中，缺少板块完成后立即独立保存/上传的机制。
- 当前采集质量状态和分析质量门禁仍可能因一个缺失目标bar阻断最终交付；单股异常隔离与结果保存需要进一步改造。
- 历史股票池规模参考：沪主板1633、深主板1420、创业板1370、科创板607，共5030只；该规模是工作量参考，不是耗时实测。
- 15:30历史Run #8曾在两台Runner上分配四板块日线任务，实际分组与用户预期不同；不能据此假定14:40四个独立Job可同时获得四个Runner。当前14:40可用Runner数量、标签调度、并发限制、CPU/内存和实际负载仍须重新核实。

评估时至少比较：
A. 四板块各自全流程Job（单板块采集→分析→保存/上传）；
B. 按阶段划分（公共采集阶段完成四板块，再进入分析阶段）；
C. 混合架构（公共准备一次，板块独立完成采集/分析/保存，最后统一汇总）。

评估必须基于最新main代码、workflow依赖、Runner在线/忙碌状态和标签、实际可并发Job数、采集线程/进程数、CPU/内存、数据源并发压力及已有真实耗时日志。应区分实测值与估算值；若只有两台Runner，应明确四个板块Job可能分批执行，不能把四Job等同于四Runner同时运行。

此前提出的“公共准备一次＋四板块独立Job＋统一汇总”仅为待评估候选方案，用户尚未最终确认采用。不得未经评估或确认直接重构为该架构。

### 7. 旧规则冲突处理

- 本节最新确认的图片规则（最多40张、12:12:8:8、无评分门槛）取代历史记录14.1及14.2中“80分以下不制图”的旧展示规则。
- 历史记录保留用于追溯，不得再将80分作为图表生成、邮件展示或候选展示门槛。
- 其他尚未被本节明确改变的策略硬条件、数据完整性门槛、报告交付门禁及生产调度暂停规则继续有效。

### 8. 当前状态与下一步

- 用户需求确认：CONFIRMED_REQUIREMENT。
- 异常分级、Action Log字段、结果保存原则、图片上限与初始配额：已确认。
- 四板块最终执行架构：TODO_OR_BLOCKED，待基于真实Runner资源、代码和耗时证据完成比较并提交用户确认。
- GitHub Actions Artifacts保留/容量限制：待核验。
- 停牌股识别及单股/板块异常隔离：待代码审计和方案设计。
- 板块级结果即时保存/上传及最终汇总：待设计和实施授权。
- 图片配额配置化、候选补位、移除80分制图门槛：待代码核对及实施。
- **本次仅记录需求和基线，不代表已修改14:40代码/工作流，不代表已启动任务或完成真实运行验收。**
- 下一步先核对main最新HEAD及主台账，再审计Runner实际并发能力、workflow结构、14:40运行日志和Artifacts配额；形成A/B/C方案量化比较后交用户确认。未获后续明确授权前，不修改生产14:40工作流、不启动生产采集/分析/邮件/归档，不触发回测或参数优化。

## 2026-12-08 14:40任务改造实施状态与验收记录（2026-12-08，北京时间）

### 当前代码基线
- 本轮重新读取的正式分支main HEAD：b84aab0169b634d2bccee80029694e129888c6a1。用户此前提供的基线b12fc5da42ae94de74c5815b60e943c58878c8d5已不是当前HEAD。
- 从该旧基线到当前HEAD共有16个提交。需要纠正：此前执行上下文已经实际提交代码修改，并非“尚未提交任何代码修改”。当前HEAD包含14:40改造代码及其回归测试，不能再将任务描述为零修改状态。
- 当前改造范围：14:40采集器、采集Manifest、快照读取、分析编排、板块选择、图表选择、报告/邮件模板、报告质量门禁、工作流输入及测试。完整变更文件清单以GitHub compare b12fc5d...b84aab0为准。

### 已落地代码（静态核对）
1. 工作流保留可复用Bootstrap及单一Pipeline Job；未拆为四个板块Job。正式14:40工作流没有新增schedule/Cron；本轮没有手动启动正式14:40业务任务。
2. board_selection默认ALL，支持SH/SZ/CY/STAR及逗号分隔多选；采集和分析均从所选板块清单迭代，Manifest明确记录selected/unselected boards，未选择板块不生成失败项。
3. 采集器首轮请求后只对无目标K线/请求失败股票再请求一次，单股总请求上限2次；最终无有效目标K线统一写入collection FAIL。
4. 快照读取将FAIL股票从有效分析输入中排除，并把失败项保留在全市场逐股CSV；对快照中缺失的原始股票池成员也补记采集失败。
5. 单股异常被隔离；板块状态按有效数据及失败数区分PASS/PARTIAL/FAILED；报告/邮件展示总FAIL及采集/分析失败数。报告质量门禁要求市场环境完整、所选板块与Manifest一致、至少一个所选板块有有效数据，并允许PASS/PARTIAL交付。
6. 图表选择使用配置化默认配额沪主板12、深主板12、创业板8、科创板8；按所选板块配额先选、释放不足配额后在所选板块间按分数补位；单板块运行不释放未选板块配额；总上限40，无80分制图门槛。
7. Action Log的逐股输出发生在图表成功生成后，字段仅代码、名称、评分；图表选择本身限制最多40只。
8. 未新增Actions Artifacts、独立结果存储机制或额外板块持久化目录；保留既有报告/邮件/归档链路。策略硬条件、评分权重、数据源和Runner标签分配未作有意调整。

### 测试与自动工作流结果
- 最新代码HEAD的Main Offline Full-System Validation Run 48052755255，结论FAIL，但失败发生在Bootstrap的“Verify cloud storage and install exact code SHA”步骤；日志为GitHub API对commit读取返回HTTP 403，重试5次后退出。后续validate Job被跳过，因此本Run没有执行py_compile或unittest，不能算代码测试失败，也不能算测试通过。
- 同一HEAD之前触发的Run 48052660439已取消；其后的测试同样未完成。
- 较早的Reporting Layer Unit, Contract and Archive Tests Run 48051794267在旧SHA 3ca0570184bc01452a1e144bb66d2a9b77cc5179上成功；该SHA早于当前HEAD，不能代替当前版本测试。
- 较早Main Offline Full-System Validation Run 48052176664在旧SHA 9b7db5969919b86cbd97c11504774415fb640e0d上进入unittest并因SMTP测试中的EHLO调用次数断言失败；后续已调整测试断言，但当前HEAD尚未成功重跑完整测试。
- 当前HEAD没有完成的云Runner编译/定向单测/全量离线单测结果。当前也没有任何四板块ALL或单板块真实业务Run验收ID。
- 本轮未启动正式14:40采集、分析、邮件、归档；未修改正式Cron；未执行真实行情业务验收。

### 尚未关闭的验收项 / 风险
1. 阻塞项：Bootstrap GitHub API HTTP 403。需先恢复云Runner通过GitHub API获取代码对象的能力，再对当前HEAD重新执行编译和测试；不能通过跳过Bootstrap或直接在正式Pipeline上运行来绕过。
2. 当前HEAD需要重新执行工作流定向测试及全量离线单测，特别核对SMTP传输测试、单股失败隔离、快照原始股票池覆盖、PARTIAL报告交付、图片补位及单板块运行。
3. 需要实际核验全市场CSV行数与所选板块原始股票池数量一致，尤其是板块级快照整体读取/校验失败的降级路径；若无法还原逐股代码，质量门禁不得把缺行的CSV判为完整。
4. 需要在隔离/非正式环境分别验证ALL和单板块输入路径及质量状态；不得以静态检查替代真实业务验收。当前未进行真实数据源请求，故目标K线重试效果尚未验证。
5. 需核对最终Action Log不超过40条且只含成功生成图表股票；需核对无旧80分制图门槛及无三次目标K线重试残留。
6. 当前没有任何正式业务验收结果；不得将代码提交、静态核对或离线测试通过等同于正式14:40业务验收。

### 当前结论
- 代码状态：IMPLEMENTED_PENDING_CLOUD_TESTS_AND_BUSINESS_ACCEPTANCE。
- 最新main SHA：b84aab0169b634d2bccee80029694e129888c6a1（本台账提交后HEAD将更新）。
- 测试状态：BLOCKED_BY_BOOTSTRAP_GITHUB_API_403。
- 业务验收：NOT_RUN。
- 生产14:40调度/正式Cron：未更改；本轮未启动正式任务。
### 14:40全市场CSV完整性补强（追加记录，2026-12-08）
- 在继续调用链审查时发现：如果某板块快照文件整体不可读/校验失败，原分析降级分支会保留该板块失败状态，但可能没有逐股行写入全市场CSV。已补强：快照整体不可用时，尝试从同一canonical板块股票池重新读取股票代码/名称，并为该板块每只股票写入collection FAIL行；该板块有效目标K线数按0处理，避免把不可读取的快照计为有效数据。
- 报告质量门禁新增全市场CSV实际行数与所选板块原始universe_count总和的交叉核验，防止csv_universe_rows自报值与原始股票池不一致时误判PASS。新增单元测试覆盖CSV行数不足的情况。
- 补强代码提交：b395de4236df1fc74dfb7f949478741dcac2f55d。测试fixture换行修正提交：61f150f1eb58731dbb4b99bebcbffaad5d337b7f。当前main HEAD：61f150f1eb58731dbb4b99bebcbffaad5d337b7f。
- 最新Main Offline Full-System Validation Run 48054348565（SHA 61f150f1）仍在Bootstrap阶段失败，原因仍是GitHub API读取该commit返回HTTP 403；validate Job被跳过，未执行编译或单元测试。此前SHA b395de42的Main Offline Full-System Validation Run 48054251633也因同一Bootstrap HTTP 403失败。
- SHA b395de42对应的Reporting Layer Unit, Contract and Archive Tests Run 48054251557同样因Bootstrap HTTP 403失败并跳过测试。SHA 61f150f1对应Reporting Layer Unit, Contract and Archive Tests Run 48054348614在本次台账更新时仍处于Bootstrap运行中，尚无测试结果。
- 当前完成的是代码实现及静态调用链核对；尚无当前HEAD的成功py_compile、单元测试或真实ALL/单板块业务验收。Bootstrap API 403仍是测试执行阻塞项，不能把Workflow的failure表述成代码测试失败，也不能表述为通过。
- 静态搜索确认14:40目标K线采集器没有三次重试逻辑；仓库中daily日线采集器存在独立的MAX_REQUEST_ATTEMPTS重试配置，不属于本次14:40目标K线采集逻辑。14:40图表选择模块没有80分门槛；低于80分候选被测试覆盖为可入选。

### 14:40验证进展更新（2026-12-08，北京时间；覆盖前述旧状态）

#### Bootstrap API 403根因及修复
- Runner日志已取得完整GitHub API响应体及响应头，确认根因是 **GitHub App installation API rate limit exceeded**，不是token权限错误或行情网络故障。诊断Run [48055011892](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/48055011892)响应头显示`x_ratelimit_remaining=0`，重置时间Unix 1796732427，即北京时间2026-12-08 20:20:27。
- Bootstrap原实现对commit、tree及每个blob逐项调用REST API，单次运行消耗大量installation API额度。现已改为通过GitHub不可变SHA tarball端点下载一个源码归档，并校验最终下载URL/归档根目录含目标SHA；保留main-only、事件SHA锁定、SHA缓存标记、临时目录安全解压、原子安装及云端目录结构，不改变Runner分配。
- Bootstrap修复提交：`971fe13ebbfdad3eeb10b788e7a520e9a217a1a9`；换行标记修正：`b3a25ef475324eb1d811e17a649f6eb0d9d674af`；移除重复heredoc终止符：`0543bdd803da4cd30388adb343291928f8df71b1`。该下载方式已由后续云Runner真实执行验证成功，源码归档大小约647,555 bytes，事件SHA与安装目录SHA一致。

#### 当前SHA的编译与单元测试
- Main Offline Full-System Validation Run [48055664687](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/48055664687)，代码SHA `0543bdd803da4cd30388adb343291928f8df71b1`：Bootstrap成功、全仓`compileall`成功；331项单测中330通过、1项失败。唯一失败为Reporting rebuild测试夹具声明原始universe_count=1却提供0条全市场CSV行，属于测试夹具与新质量门禁契约不一致。
- 已修正测试夹具：保留universe_count=1，同时提供1条all_stock_rows并设置csv_universe_rows=1。提交：`484f7dab9dfd000f9e9f2a78496117f5913a73ec`。
- Main Offline Full-System Validation Run [48055928601](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/48055928601)，代码SHA `484f7dab9dfd000f9e9f2a78496117f5913a73ec`：Bootstrap成功；全仓编译成功；**331/331单元测试全部通过**；隔离临时测试目录清理成功。该Run为当前代码SHA的全量离线验证结果。
- Storage Layer Tests and Read-Only Runner Audit Run [48055664441](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/48055664441)，代码SHA `0543bdd803da4cd30388adb343291928f8df71b1`：Bootstrap、存储层测试、Runner服务/存储只读审计均成功。未修改Runner服务或资产。

#### Reporting归档集成测试状态
- Reporting Layer Unit, Contract and Archive Tests Run [48055928668](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/48055928668)，代码SHA `484f7dab9dfd000f9e9f2a78496117f5913a73ec`：Bootstrap成功；Reporting/Notifications/14:40 orchestration编译成功；reporting architecture and regression tests成功；最后的隔离reports远端归档/回读步骤失败。
- 归档失败日志同样明确为GitHub App installation REST API rate limit exceeded（HTTP 403），并非归档文件内容、SHA校验或报告质量门禁失败。现有reports归档采用多次GitHub REST Git Data API请求；本轮按用户要求保留该归档方式，未改用Artifacts或其他存储。需要在installation限额重置后重新执行该隔离归档集成测试，确认远端写入和SHA回读。

#### 当前最终状态
- 本记录更新时main HEAD：`484f7dab9dfd000f9e9f2a78496117f5913a73ec`。
- 14:40代码状态：`IMPLEMENTED_AND_OFFLINE_UNIT_TESTS_PASS`。
- 编译：PASS；全量单元测试：331/331 PASS；存储层测试与Runner只读审计：PASS。
- reports远端归档集成测试：`BLOCKED_BY_GITHUB_INSTALLATION_API_RATE_LIMIT`，待北京时间20:20:27限额重置后重新执行。
- ALL四板块及单板块真实数据源/隔离业务E2E：NOT_RUN；未验证真实目标K线请求重试、实际图表生成、SMTP发送和reports生产归档闭环。
- 正式14:40采集、分析、邮件、归档未启动；正式Cron未修改；未新增Actions Artifacts、独立结果存储或板块持久化目录；未改变策略硬条件、评分方法、数据源或Runner分配。
- 因业务E2E与隔离reports远端回读仍未完成，本任务不能标记为完整业务验收完成。后续应先在限额重置后重跑Reporting隔离归档测试，再进行获准的ALL/单板块隔离业务验收；不得启动正式14:40任务。


### 14:40最终离线回归补充（2026-12-08，北京时间）
- 新增编排层单元测试：`tests/unit/test_afternoon_1440_orchestration.py`，覆盖同一板块内一只股票分析异常时继续处理其他有效股票、FAIL采集股票不进入策略执行、两种失败分别计数、板块状态PARTIAL及全市场逐股行保留。提交：`e3d95f3fdfe0a4dc971a9a6fe9ec912ead20cd44`。
- 该提交的Main Offline Run [48056827310](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/48056827310)在Bootstrap下载归档时遇到一次网络`IncompleteRead`，未进入测试。为避免偶发下载中断导致整条验证无法运行，Bootstrap仅对归档下载网络中断增加一次重试；HTTP 403/限额错误仍直接报告，不反复消耗额度。修复提交：`d8ee9686a45c5bbc4ac71604038498d4609c3794`。
- Main Offline Full-System Validation Run [48057039265](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/48057039265)，执行SHA `d8ee9686a45c5bbc4ac71604038498d4609c3794`：Bootstrap PASS；全仓compileall PASS；**332/332单元测试PASS**；隔离临时测试目录清理PASS。
- Storage Layer Tests and Read-Only Runner Audit Run [48057039204](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/48057039204)，执行SHA同上：Bootstrap PASS、存储路径/生命周期测试PASS、Runner服务及存储只读审计PASS；没有修改Runner服务、存储资产或权限。
- 当前main HEAD：`d8ee9686a45c5bbc4ac71604038498d4609c3794`。本轮全量离线验证通过；上一条记录中的331项通过已由当前332项完整回归覆盖。
- Reporting Layer Unit, Contract and Archive Tests Run [48055928668](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/48055928668)仍有独立reports远端归档步骤失败，原因是GitHub App installation REST API额度耗尽（HTTP 403）；Reporting/Notifications/14:40 orchestration编译及reporting architecture/regression tests步骤本身成功。该归档集成步骤尚未在额度重置后重跑，因此远端reports归档及SHA回读仍未完成当前轮验收。
- **仍未完成业务验收：**没有运行ALL四板块或SH/SZ/CY/STAR单板块的隔离业务E2E；没有发测试邮件；没有对真实14:40数据源重试、实际图表生成/邮件内容和reports归档闭环进行端到端验证。正式14:40采集、分析、邮件、归档未启动，正式Cron未修改。
- 当前状态：`IMPLEMENTED_AND_FULL_OFFLINE_TESTS_PASS / REPORT_ARCHIVE_INTEGRATION_PENDING_RATE_LIMIT_RESET / BUSINESS_E2E_NOT_RUN`。不得将332项单测通过描述为完整业务验收通过。


### 14:40图片门槛与全量离线回归核验（2026-12-08，北京时间）
- 最新全量离线验证执行SHA：`d8ee9686a45c5bbc4ac71604038498d4609c3794`。Main Offline Full-System Validation Run [48057039265](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/48057039265)：Bootstrap PASS、`python -m compileall -q ashare tests` PASS、全仓单测**332/332 PASS**。Storage Layer Tests and Read-Only Runner Audit Run [48057039204](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/48057039204)全部PASS。两个Run均无Actions Artifacts。
- 当前生产代码的图表选择函数仅按配额/容量选择，未设置评分门槛；报告质量门禁仅检查已声明生成的图表文件存在性和数量，不强制任何候选必须有图。单元测试已覆盖79分、80分候选无图仍可通过，图表选择测试也覆盖低于80分候选可被选入。Action Log在`save_candidate_chart()`成功返回（该函数实际执行`fig.savefig(path)`）后才打印，因此仅输出成功生成图表的股票。
- 发现当前说明文档`docs/AFTERNOON_1440_PIPELINE.md`仍保留80分制图规则（第31、91行），与用户已确认的容量制图规则冲突。本次修正该文档，并扩展质量门禁测试，使0、80、100分候选均无图时通过；随后由Reporting Layer workflow验证报告层和隔离reports归档。
- 本轮静态核验：14:40目标K线采集器只执行首次+一次重试，未发现三次请求逻辑；board_selection默认ALL并支持SH/SZ/CY/STAR组合；质量门禁有ALL四板块和单板块独立测试；Action Log最多40条且字段仅代码/名称/评分。
- 本次核验未发现14:40正式Pipeline被拆为四个Job；正式主流程仍Bootstrap + 单一Pipeline Job。14:40采集、策略报告入口当前为手动workflow_dispatch；另有独立的14:40时钟/NTP检查schedule（UTC 06:40、北京时间14:40），它只检查Runner时间同步，不执行市场采集/策略/邮件/归档。该workflow及Cron均未修改。14:40市场环境采集入口当前仅手动触发。本轮没有启动上述生产业务入口。
- Reporting Layer测试此前Run [48055928668](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/48055928668)在独立reports归档回读步骤因GitHub App installation API额度HTTP 403失败；编译及Reporting回归单测步骤已成功。该归档集成尚需在额度重置后用当前代码SHA重跑。
- 14:40隔离真实业务E2E仍未运行。注意现有E2E Simulation会使用配置的原始SMTP收件人发送测试报告，未经用户明确授权不启动；因此不将离线332项测试误报为真实数据采集/邮件业务验收。


### 14:40配额配置硬上限补强（2026-12-08，北京时间）
- 复核配置化配额时发现：默认12:12:8:8总计40张，但如果未来通过`ASHARE_1440_CHART_QUOTAS`把所选板块配额总和配置到40以上，原实现虽将summary capacity限制为40，却仍可能按各板块初始配额选出超过40张。为确保“无论配置如何，绝不超过40张”，现增加所选板块配额总和硬校验：大于40时明确报错；单板块运行仅校验该所选板块配额，不把未选板块额度计入。新增两项单测覆盖超配报错和单板块40张配置。
- 本修复不改变默认12:12:8:8、不改变正常补位逻辑、不改变评分或策略规则。


### 14:40本轮最终离线与归档验收结论（2026-12-08，北京时间）

#### 最终代码验收基线
- 本轮最终业务代码验收SHA：`b93ac8b6a37a2e0c669df347d6729cfbef956015`。该SHA包含14:40改造、旧80分制图文档清理、报告门禁测试增强，以及图表配额配置硬上限修复。后续如只更新本台账，仍以此SHA作为本轮代码测试基线。
- 关键增量提交：`d72bdafd0c13809e966d434fbfd3590fccbd1c53`（同步移除文档中80分制图旧规则，并增强0/80/100分无图的报告门禁测试）；`b93ac8b6a37a2e0c669df347d6729cfbef956015`（配置化配额所选板块总额不得超过40，单板块只校验该板块配额，并增加两项回归测试）。

#### 当前SHA测试结果
- Main Offline Full-System Validation Run [48074240516](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/48074240516)，head SHA `b93ac8b6a37a2e0c669df347d6729cfbef956015`：Bootstrap PASS；全部应用及测试代码`compileall` PASS；**334/334全仓单元测试PASS**；临时测试目录清理PASS。新增配额超40时报错、单板块自定义40张容量、低于80分候选可入选等测试均通过。
- Reporting Layer Unit, Contract and Archive Tests Run [48074240110](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/48074240110)，head SHA同上：Bootstrap PASS；Reporting/Notifications/14:40 orchestration编译PASS；**31/31报告层回归测试PASS**；隔离reports归档与远端SHA256回读PASS。
- 隔离归档测试内容commit：`e825f7a55c6a30f577d4db1983a3525b67e59594`；receipt commit：`a3e42c266a34f43ef7a75b16dccba93323384ce2`；路径：`test/reporting-test-48074240110`；报告文件SHA256：`b8739fa339621cf45bc49dd3eb60991fe70fbd323925aecb4711a07622ffcb01`。13,000,014字节JSON压缩为31,609字节，解压回读SHA256一致；manifest回读、commit读取均通过；`notification_status=NOT_SENT`，未发送邮件。
- 前一代码SHA `d72bdafd0c13809e966d434fbfd3590fccbd1c53` 的Run [48073809940](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/48073809940)（332/332全仓单测PASS）及Run [48073810088](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/48073810088)（31/31报告层测试及隔离归档回读PASS）为中间回归；最终以b93ac8b的334/334及对应报告层Run为准。
- Run 48074240516、48074240110、48073809940、48073810088均无GitHub Actions Artifacts。

#### 规则核对最终结果
- 14:40目标K线请求：单股首次请求+最多一次重试，总请求最多2次；collector内部fetch每次仅调用一次HTTP GET。未发现14:40采集器存在三次请求路径。其他任务的重试配置不属于本次目标K线采集器，不作误改。
- 图片：默认配额沪主板12、深主板12、创业板8、科创板8；只在所选板块之间释放和补位；未选择板块配额不计入单板块任务。总数硬上限40；若所选板块配置配额总和超过40则显式拒绝配置，避免自定义配置突破40张。
- 评分：代码与当前有效说明文档均无80分制图门槛。质量门禁不要求任何评分的候选必须有图；图片选择只受所选板块配额、跨板块补位排序和40张硬上限控制。旧历史记录中的80分规则作为历史留痕，已被本节及前述第7节明确废止。
- Action Log：仅在`save_candidate_chart()`执行`fig.savefig(path)`并成功返回后输出代码、名称、评分；候选图表选择上限不超过40，因此日志最多40条；没有逐股全量日志。
- FAIL隔离、PARTIAL状态、采集/分析失败分项、原始universe CSV覆盖门禁、ALL与单板块质量状态均有单元测试覆盖。当前334项全仓测试通过。
- 14:40正式Pipeline仍为Bootstrap + 单一Pipeline Job；board_selection默认ALL，支持SH/SZ/CY/STAR及组合；没有拆分4个Job。
- 未新增Artifacts、独立结果存储、板块归档或持久化目录；保留原有邮件和reports归档实现。策略硬条件、评分方法、数据源、Runner分配未改变。
- 未修改任何正式Cron。当前14:40策略/报告workflow为手动workflow_dispatch；独立UTC 06:40（北京时间14:40）schedule是时钟/NTP检查，不执行市场采集、分析、邮件或归档；14:40市场环境采集入口也是手动。上述schedule配置未改动。

#### 仍未完成的真实业务验收（不得视为PASS）
1. 未执行真实行情源的ALL四板块14:40隔离业务E2E，也未分别执行SH/SZ/CY/STAR单板块真实业务E2E；因此真实行情请求、目标K线覆盖、实际FAIL/PARTIAL数据表现、图表实际生成数量仍没有端到端业务Run证据。
2. 未进行SMTP发送/收件箱投递验收。现有`four-board-1440-e2e-simulation.yml`使用原始配置的`EMAIL_TO`，会向现有收件人发送测试报告；为避免未经授权向真实收件人发送测试邮件，本轮没有启动该E2E workflow。报告层归档测试明确`NOT_SENT`。
3. 已通过独立reports测试归档写入、manifest回读、gzip解压和SHA256回读；这不是正式14:40报告归档验收。
4. 正式14:40采集、分析、邮件、归档没有启动；正式定时配置没有修改。不得将334项单测及隔离归档测试描述为正式业务验收完成。

**最终状态：**`IMPLEMENTED / COMPILE_PASS / 334_UNIT_TESTS_PASS / REPORT_ARCHIVE_INTEGRATION_PASS / BUSINESS_E2E_PENDING`。下一步仅需在不触发正式14:40生产任务的前提下，建立不向原始收件人发送邮件的隔离E2E方式，再分别验收ALL与单板块真实数据路径；若要验收SMTP接受，需使用经用户明确授权的专用测试收件人。

### 14:40归档SHA256反复失败根因诊断与修复（2026-12-09，北京时间）
- 当前main诊断修复基线：`c4c1e46c46be69da31933111db6a9867256c59cb`。本轮只修改隔离E2E workflow中的归档回读/诊断逻辑及诊断触发说明；未修改14:40生产采集、分析、邮件、归档业务逻辑，未修改正式Cron。
- 对历史失败Run `48094876970`执行云Runner只读取证：Forensic Run [48104287416](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/48104287416)，执行SHA `1a6a0713039963d9b3e143cee3f89a911921e381)，诊断Job成功，E2E业务Job按`[diagnose]`条件SKIPPED，没有重跑股票扫描或发送邮件。
- **已确定反复失败的直接根因：GitHub Contents API对大于1MB的文件不返回`content`正文。** 原E2E helper仍直接执行`base64.b64decode(payload["content"])`，对9.4MB的`four_board_afternoon_report.json.gz`实际取得空字节。云端诊断的实测结果：`GITHUB_GZ_SIZE=0`，SHA256为标准空内容值`e3b0c442...`；而GitHub远端manifest记录压缩文件大小9,402,623字节、压缩SHA256 `40734748...5ee66c1`。因此原验收是在拿“空文件解压结果”与95MB本地报告比较，必然失败。不是GitHub归档压缩算法本身造成的证据。
- 同次诊断确认：云端本地报告大小95,794,131字节，SHA256 `920c2376...0ef956`，与本地质量manifest记录一致；但它与归档时远端manifest中的原始报告95,794,145字节、SHA256 `bfa3bbb3...23b6c5`不同（相差14字节）。远端压缩metadata与远端quality artifact SHA相同。**这是第二个待查事项：本地报告在归档之后可能被改写，或者本地验收目录与归档时版本存在差异。** 必须在正确读取Git blob后，再用真实解压文件确认，并定位14字节差异，不能忽略。
- 已修复E2E和取证下载helper：Contents API若返回空正文，则取其精确blob SHA并改用Git Blobs API下载base64正文；增加缺失blob SHA/非base64内容的显式失败。提交：`a09edbce307e1cb717a690406e8d5f5fc04f8a2d`。
- 为确保修复后的代码被隔离诊断Job执行，更新workflow诊断触发注释并提交：`c4c1e46c46be69da31933111db6a9867256c59cb`。对应Four Board 14:40 E2E Simulation Run [48104755214](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/48104755214)创建成功，**记录更新时仍为pending**，尚未得到修复后真实压缩文件/解压文件的SHA对比结果。
- 相关Main Offline Full-System Validation Run [48104287211](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/48104287211)执行SHA `1a6a0713039963d9b3e143cee3f89a911921e381)：成功；Run [48104608366](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/48104608366)执行SHA `a09edbce307e1cb717a690406e8d5f5fc04f8a2d)：成功。Run [48104676142](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/48104676142)被取消，非业务验收失败。
- 当前状态：`ROOT_CAUSE_1_CONFIRMED_CONTENTS_API_EMPTY_BODY / GIT_BLOBS_FALLBACK_IMPLEMENTED / ROOT_CAUSE_2_LOCAL_14_BYTE_DRIFT_PENDING / FIXED_READBACK_DIAGNOSTIC_PENDING`。不得标记14:40归档验收PASS，待Run 48104755214完成后继续处理第二个差异。


### 14:40归档14字节差异根因确认与修复实施（2026-12-09，北京时间）

- 对照云Runner取证Run [48104755214](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/48104755214)日志、当前main的`ashare/orchestration/afternoon_1440_task.py`和`ashare/reporting/lifecycle.py`，已定位14字节差异的精确原因：归档前报告字段为`archive_status=DISPATCHED_IN_PARALLEL`，归档完成后本地代码将该字段改为`ARCHIVED`并重新写入报告。前者22字节、后者8字节，恰好相差14字节；远端压缩归档保留前一版本，本地质量Manifest记录后一版本。
- 修复原则：并行邮件/归档启动前冻结报告JSON/Markdown；归档完成后不再改写报告正文。最终SMTP和归档状态写入`run_summary.json`、质量Manifest及归档receipt。归档报告内的状态代表快照冻结时状态，最终状态以运行摘要和Manifest/receipt为准。不得跳过SHA256校验。
- 已修改`ashare/orchestration/afternoon_1440_task.py`，新增只更新运行摘要的delivery helper，移除归档后重写报告；提交`f62af713ae57ad89ef6075befd4e3400696b36b9`。
- 已将14:40目标K线请求失败/目标bar缺失重试调整为首次请求后最多3次重试（总请求上限4次），逐股Manifest保留重试次数；提交`4ca676493426a295ceb73626683152dace67b04a`。
- 回归测试更新：`tests/unit/test_afternoon_1440_collector.py`覆盖三次重试耗尽及第三次重试恢复，提交`235b4cb587d2d4c05eb735fc5c17e92f4507023c`；E2E Manifest断言同步最大3次重试/最多4次请求，提交`f9c836df94bfdbf94400f1b9b3989770ef8628e8`；新增报告快照SHA不被delivery outcome改写的编排测试，提交`0695ba091e80a19c9ad01f89601d8329cb1b534b`。
- 专项文档同步提交：`579a30454bd7618399ef8cadee651b050428b32e`。
- **当前状态：代码及文档已提交main，最新云Runner回归待核验；14:40隔离真实E2E尚未重新运行。** 本次没有启动正式14:40生产任务、没有发送邮件、没有修改正式定时器。停牌识别及09:26/15:30通用状态规则仍待逐项审查和同步。


## COS 专用身份与隔离连通性验收（2026-12-09，北京时间）

- 用户已创建 COS Bucket：`ashare-research-archive-1550066518`，地域 `ap-shanghai`，私有权限；CAM 子用户 `ashare-cos-backup`、自定义策略 `AshareCOSArchiveAccess` 已由用户在控制台创建并关联；GitHub Repository Secrets `COS_SECRET_ID`、`COS_SECRET_KEY` 已由用户添加。密钥值不得进入代码、日志或聊天。
- 当前 `main` 基线：`0bb505d3f3053dc41e62a874949f58eb3ce1b43c`。现有 `ashare/storage/paths.py` 明确规定 COS backend 尚未实现，设置 `ASHARE_STORAGE_BACKEND=cos` 会失败关闭；生产默认仍为 filesystem。
- 新增独立手动触发工作流 `.github/workflows/cos-connectivity-validation.yml`，只在现有 Tencent Cloud self-hosted Runner 上运行；SDK 安装到该次 Run 的临时目录。固定只访问目标 Bucket，并在 `connectivity-tests/<run_id>/probe.json` 写入一份小型合成探针。
- 验收动作：上传、HEAD大小检查、指定前缀列表、下载字节及SHA-256核对；随后尝试删除唯一的探针对象，要求CAM拒绝删除，并再次HEAD确认对象仍存在。若删除成功，工作流失败并报告权限过宽。删除被拒绝时探针对象会保留在COS（很小的测试文件），因该身份没有删除权限，不会自动清理。
- 新增说明文档 `docs/COS_CONNECTIVITY_VALIDATION.md`。不接触A股原始数据、正式报告、研究结果、现有归档；不修改14:40/15:30等生产工作流、调度、存储根路径、Runner服务或filesystem后端；不迁移数据。
- 腾讯云官方授权文档核对：对象级操作资源可限定为 `qcs::cos:ap-shanghai:uid/1550066518:ashare-research-archive-1550066518/*`；查询对象列表（`name/cos:GetBucket`）和HeadBucket使用桶级资源 `qcs::cos:ap-shanghai:uid/1550066518:ashare-research-archive-1550066518/`。此前已创建策略中的GetBucket资源需在真实Run中验证；若列表权限失败，应按官方桶级资源格式修正策略，而不是放宽到所有资源。
- 分支：`feat/cos-connectivity-validation`，基于上述main SHA。工作流与说明文档已提交该分支；尚未运行真实Runner验收，故凭证有效性、实际桶策略授权和上传下载能力仍为PENDING。需通过该分支上的Actions手动运行工作流；全部验收项通过后再合并main。
- 本轮未创建正式COS适配器，未启用COS生产后端，未执行数据迁移。后续生产适配器仍须另行完成对象版本/防覆盖、Manifest、SHA-256、原子发布、分块上传、分页读取、重试、并发和成本验证，并逐个核验业务调用方。

## 2026-12-09 市场行业/概念数据只读审计（本轮）

- 用户授权新增独立只读云端审计入口；本阶段不授权直接重采、删除或覆盖任何成分股数据。
- 新增 `.github/workflows/market-data-readonly-audit.yml`，仅 `workflow_dispatch`，运行于现有腾讯云Runner；无schedule，不触发新浪/THS请求，不调用任何采集器。
- 审计程序：`ashare/diagnostics/market_data_readonly_audit.py`；说明：`docs/MARKET_DATA_READONLY_AUDIT.md`。
- 检查新浪成员快照、行业/概念行情日线与历史区间、Manifest、SHA256、空文件、重复键、来源字段，以及已知THS历史目录和资金流相关文件。
- 审计结果只写入 `runtime/diagnostics/market-data-readonly-audit/<run_id>/`；不在权威data目录写入文件，不删除/修改任何数据。
- 当前实施提交：`6f09d82eaa2d688ad0c82a2245d0d2afa19ec366`（脚本初版）、`e693c856a64f895bf691dfc2a8310f18cb68165a`（workflow）、`3aed5eb57e4a4f8509ceacc8650a5d91f475b114`（文档）、`fc6738f85569742703de795fca4cfca21f77a9f6`（逐板块成分数量与历史日期覆盖校验）、`5b830b4de904a1e8ac9c705ee95fd79de0c949e5`（扩展历史THS/AkShare/行业概念路径清查）、`de64b646523d5896097ccbb99f7c7c106013f5f6`（专项文档同步）。最新main SHA需在最终提交后重新核对；真实Runner审计尚待手动启动。
- 处理策略：行业/概念历史行情允许在审计后按用户本轮授权清理并从新交易日起重新采集，但须先精确确认目标目录和保留边界；新浪成分股快照只有在完整性核验失败且排除可恢复/可修复问题后，才讨论清理重跑。THS历史数据不因新浪重采而自动删除。
- THS历史线索：2026-12-06曾运行旧版market-context任务；THS迁移代码曾在开发分支实现，目录约定为 `market_context/ths_sectors/`，后续周快照方案未合并main。既有记录明确曾保留原始历史数据，但当前data分支未发现THS成分股快照目录；云端文件与Git历史对象仍待审计确认。不得将旧任务成功等同于THS成分股完整采集成功。


### 14:40完整归档包不可变性补强与12月8日真实输入回放（2026-12-09，北京时间）

- 历史真实输入回放Run [48191422118](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/48191422118)完成，ALL四板块输入共5,030只股票；报告质量PASS，归档状态ARCHIVED，远端gzip解压报告与本地报告SHA256逐字节一致。
- 回放归档：`test/intraday/2026/2026-12-08/test-48191422118`；内容Commit `8c8fbfbeca5f952a3d5af14e79170113f231efd9`；Receipt Commit `c824728abb7116ee2160651eecf24561f1d2fca7`。
- 该回放是历史冻结采集快照的分析/报告/归档回放，不是当天重新采集的完整14:40 E2E。业务报告为PARTIAL：沪市主板1,633只中1,632只有目标K线；缺失代码603778。单独BaoStock只读查询确认该股票2026-12-08的`tradestatus=0`，即停牌；当前报告尚未把它归类为SUSPENDED。
- 远端归档Manifest记录主报告`four_board_afternoon_report.json`大小95,794,145字节，SHA256 `cfb56c6708695eddb8a81da1c802058c1725c1a77b02245bc2837de2ad79f7e8`；gzip原始SHA与本地报告SHA一致，压缩文件SHA256 `833dd5e627ffd40104da25c655e76ce6d523beb0827703bd57ad9b703d427fe4`。归档回读同时验证Markdown、两份CSV、邮件HTML/TXT，且图表不进入归档包。
- 进一步发现`run_summary.json`也在归档文件清单内，但旧代码在归档后更新本地summary并再次执行`finalize_report`，可能造成运行摘要及本地Manifest文件哈希与远端归档不一致。已在本次修复中移除归档后summary回写及重复finalize；E2E新增`run_summary.json`远端回读SHA256校验。该补强的回放验收待本次提交后的新Run确认。
- 14:40 E2E Workflow增加历史快照replay模式；测试工作流设置`cancel-in-progress: true`以防止重叠的隔离E2E互相占用Runner。正式14:40业务Workflow、正式定时器和正式邮件配置均未修改。
- 外部调度只读审计：可见systemd timer为系统维护任务；cron服务active，可读的系统cron配置未见A股任务；root/Runner用户crontab查询无法确认是否为空。独立14:40时钟校验Workflow的Python命令已改为python3，原cron表达式保持不变。
- 09:26/15:30仍未修改生产业务代码；两条业务Workflow均无GitHub schedule，异常状态、三次重试和部分结果交付仍待后续整改。


## 任务2专项更新（2026-12-09，北京时间）

- 用户最新确认：单只股票最多读取2次（首次请求+1次重试）；两次仍读不到即记为FAIL，不再单独识别或豁免停牌状态。
- 09:26、14:40、15:30采集器均按两次读取上限执行，并输出失败代码CSV；有效股票继续处理，不用单只失败中断其他股票。
- 15:30日线采集workflow将`ALLOW_INCOMPLETE_DAILY`设为true：允许先持久化有效数据并继续后续任务，缺失/异常股票在失败清单中保留，不填0、不伪装通过。
- 报告质量、业务状态、邮件通知、归档状态分开。归档失败保留本地报告并记录`ARCHIVE_PENDING_OR_FAILED`，不再仅因归档失败将业务任务退出为失败；归档仍需单独验收，不视为已归档。
- 删除仅检查Runner时钟/NTP的独立14:40 workflow；它不负责启动14:40业务扫描。正式14:40业务workflow未删除、未改定时。
- 三项正式schedule仍暂停；本轮仅改手动验收所需代码与配置，未启动正式业务任务或邮件。


### 任务2本轮提交与验收边界（2026-12-09，北京时间）

- 本轮实现提交（均已进入main）：09:26采集器`fc78bfc274e9f197c31aa7c129ac56ebe9ce5d0b`、`316513d7838663909298ae5726e65af8e072e206`、`df30720d4868b4db06396b54254b722e57954adc`、`e00a0bddfe31eec154a878414d1e96034f0b25f8`；14:40采集器`79a7897f50e2956190af0af24ae01e6ac549ec28`、`d77b6923a6bcafd22f43f1f890280a744dc34df9`；15:30采集器`0f1e5b22368224cacf4330934d6f2547632713b7`。
- 业务编排与配置：09:26分析`83e25625300d0c84df903589f247b240e6552a6c`；14:40报告/归档状态`151ad5ea37fa328826e87b2df28173e9a22fccb8`；15:30报告/归档状态`008fe1f0e580a3aa4447bd089b0eeeadaf589a5e`；15:30允许保留部分成功日线结果`dfd9419b67bef7b0aed1ec423edb3413c97d77ee`。
- 独立时钟workflow删除提交：`fd4f06e02f81618f083ad6414037aa7415388119`。主台账与工作流清单同步提交：`f9247c0a51901ffce0195edeb9baf7817584a56f`、`3fdd2809d73af7757b9b0a0956d9fb1d4043f746`、`58f4820d955261882484dc5e2ca3bdaeea7ba2d8`。
- 本轮代码和配置已提交，但尚未在最新SHA执行compileall、全量单测或三个业务的隔离真实E2E；也未触发正式业务任务或发送邮件。状态：`IMPLEMENTED_PENDING_OFFLINE_AND_REAL_E2E`。后续必须先在最新main SHA完成离线验证，再按09:26→14:40→15:30顺序进行隔离E2E。


### 任务2离线回归最终结果（2026-12-09，北京时间）

- 最终离线验证Run：[48205057642](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/48205057642)，执行SHA：`7b4a7a7787770d7c35349739196b06ad2215d304`。Bootstrap PASS；main-only workflow引用检查PASS；全仓`compileall` PASS；**351/351单元测试PASS**；隔离临时目录清理PASS。
- 报告层专项Run：[48204552344](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/48204552344)，执行SHA `bbc14a2fed7482d7a7d274e8b83c5c7160f1d387`，报告层32项测试PASS。最终351项全仓测试已在更新后的SHA覆盖所有相关代码。
- 当前状态：`OFFLINE_VALIDATION_PASS / BUSINESS_E2E_PENDING`。本轮未启动09:26、14:40或15:30正式业务任务；未发送邮件；未恢复任何正式schedule。后续必须按09:26→14:40→15:30顺序进行隔离真实E2E，测试邮件继续禁发。


---

## 2026-12-09 用户确认的系统简化目标与两阶段执行计划

> **本节为用户2026-12-09最新明确确认的最高优先级业务范围。若与本文件较早章节、旧专项文档或历史记录中的复杂架构、归档、状态处理要求冲突，以本节为准；不得再以旧设计为由增加用户不需要的流程。**

### 一、系统唯一业务目标

每天采集正常、可用的A股行情数据，使用数据完成策略筛选、评分/排序，并将候选结果发送邮件。系统以稳定完成这条闭环为目标，不以模块数量、归档复杂度、测试产物数量或技术架构完整度为目标。

### 二、必须保留的业务数据与功能

1. **个股行情**：策略实际需要的日线、5分钟K线、竞价数据。
2. **行业行情**：行业指数/板块行情，以及策略需要的行业成分数据。
3. **概念行情**：概念指数/板块行情，以及策略需要的概念成分数据。
4. **策略筛选**：使用最近最多5个交易日的有效历史数据；保留现行已确认的策略硬条件、评分和排序规则，未经用户确认不得顺手改策略。
5. **邮件**：发送候选股票、必要的评分/筛选理由和必要图表。邮件闭环是核心业务结果。
6. **数据保存**：以简单、可持续读取的CSV或普通数据文件为优先；只保存策略和后续正常运行确实需要的数据。

### 三、明确简化/禁止新增的内容

1. 单只股票读取规则为**首次请求+一次重试；两次仍无有效数据即FAIL**。不识别、不推断、不豁免停牌、上市前、退市等状态；不再增加股票状态分类和专门处理流程。
2. 缺失数据不得补零或伪装成功；失败股票记入简单FAIL清单（CSV即可），不应无故中断其他有效股票处理。
3. 不为每次运行额外生成大量中间文件、重复验证文件、测试结果副本、诊断报告或多层Manifest；只有业务闭环必需的文件才保留。
4. 不再建设复杂归档、快照、迁移或多层备份体系；COS不是生产运行的前置条件。简单CSV/普通数据文件足以满足业务需要时，不增加额外存储层。
5. 不为证明“运行过”而生成用户不需要的文件或报告。临时文件在确认不再被流程使用后及时清理。
6. 不因简化而删除个股、行业、概念正常行情历史，不覆盖或破坏策略读取所需的有效数据。
7. 不得把旧代码/旧设计中已有的复杂机制视为必须保留；应以真实业务依赖为准逐项确认。但在确认依赖前，不得盲删正式数据、当前运行代码或Runner环境。

### 四、两阶段执行计划

**阶段一：先恢复最小可用业务闭环**
- 先保障云端磁盘有足够可用空间；已获授权删除的测试数据和测试结果可直接清理。
- 核对09:26、14:40、15:30现有工作流及代码的真实状态，不改变用户已确认的业务时间、数据源和任务边界。
- 使正常行情采集、策略筛选、邮件发送能够稳定完成；失败直接FAIL，不发送正式测试邮件。
- 本阶段不开展历史回测、参数优化、复杂归档建设或无关功能扩展。
- 阶段一完成标准：需要的个股/行业/概念数据可被正常读取；核心策略可完成筛选；邮件可按授权正常生成/发送；失败可明确识别；正式数据未丢失。

**阶段二：精简现有代码与存储**
- 从最新main开始，先核对真实代码、调用关系和生产工作流，不根据文件名或旧文档猜测。
- 删除/合并不服务于“行情采集—策略筛选—邮件发送”或必要可靠性保障的复杂逻辑、重复产物和无用中间步骤。
- 优先精简停牌状态识别残留、过度复杂的Manifest/归档/快照/诊断/临时文件流程；保留必要的数据正确性检查、FAIL隔离和邮件质量保障。
- 先识别真实读写路径和调用方，再修改代码；不盲目删除正式数据、当前代码快照、Python环境或Runner。
- 每次改动聚焦一个明确目标，完成后进行与改动直接相关的验证；不反复运行无关的全套测试，不生成额外测试产物。
- 阶段二完成标准：核心业务功能不退化，代码/文件数量和运行步骤确实减少，日常数据仍可连续积累并供最近5个交易日策略读取。

### 五、执行约束与当前基线

- 正式仓库：Mingo-000/ashare-market-scanner；当前唯一权威分支：main。台账更新前核对的main HEAD：4f887f1d384a1be221bba88e1adfefa1fd18fd63。任何后续修改前必须重新核对main最新HEAD及目标文件，不得从已废弃旧分支覆盖main。
- 现行核心工作流入口：.github/workflows/auction-analysis.yml、.github/workflows/four-board-afternoon-scan.yml、.github/workflows/four-board-daily-close.yml。本次读取到的15:30工作流仍含市场环境、股票池刷新、四板块日线、竞价池及收盘分析等多个Job；后续按真实业务需要精简，不在本次台账提交中擅自改变工作流。
- 数据源既定方向：个股日线BaoStock、5分钟Tencent、行业/概念市场行情及成分数据使用已恢复的Sina链路；不得擅自换成Eastmoney或THS。
- 失败读取：最多2次（首次+1次重试），两次失败即FAIL；不得增加停牌识别、分类或豁免。
- 正式业务时间、现有外部cron/systemd调度、GitHub Actions schedule未经用户明确同意不得修改；测试不得向正式收件人发送邮件。
- 生产数据保护：个股、行业、概念正常行情及策略所需历史数据必须保留。删除正式数据、正式报告、运行环境、Runner或仍被生产流程引用的文件，必须先明确核对其业务依赖并取得用户授权。
- 云端已完成一次测试目录清理：runtime/test-data、runtime/test-results已删除，runtime由约19GB降至约12GB；系统盘由100%降至82%，剩余约6.8GB。随后runtime/results-1420-test（约1.8MB）已按用户授权删除。
- 当前runtime/code复核发现92个.git目录、合计约2.2GB；此前58目录/约1.55GiB的旧审计已经过期。尚未删除这92个元数据目录；不得把“当前工作目录未命中进程”当成无引用证明，也不得盲删。
- COS当前仅完成连通性验证；生产COS后端未实现，不作为本轮简化的必做事项。
- 本次只更新主台账，没有改业务代码、工作流、调度、数据或发送邮件。

### 六、当前执行状态

- 阶段一：IN_PROGRESS。测试数据清理已完成；核心业务三条链路的当前运行状态和真实端到端结果仍需核对。
- 阶段二：READY_TO_START。台账已明确简化目标；下一步从main最新代码检查真实依赖，先处理最明确且不影响正式行情数据的复杂残留，再逐项精简。


### 15:30 手动分支测试入口重建（2026-12-09，北京时间）

- 用户授权废弃开发分支旧入口并重建，不触碰正式15:30生产工作流、业务代码、schedule或正式邮件配置。
- 新入口路径：`.github/workflows/four-board-daily-close-manual-test.yml`。
- main注册安全占位入口（选择main会明确失败并提示切换开发分支），避免误触发main正式业务；提交：`5283624b41c575ca3a1f47e33de51c6e71965e4a`。
- 开发分支 `release/0926-1530-business-clean-20261209` 上创建同名实际测试入口，固定执行所选分支的事件SHA，调用分支Bootstrap的显式非main测试开关；邮件默认关闭；并发组独立；提交：`7e468197e7ca31ce947d8c74ef93c42e76bd76de`。
- 已删除该开发分支旧的 `.github/workflows/four-board-daily-close.yml` 测试入口，删除提交：`088251e149982a21435158bd814f6eceaddbd0d3`。main上的正式同名工作流未删除、未修改。
- 只读回查确认：main新入口为安全占位文件；开发分支新入口为实际工作流；开发分支旧入口已不存在。当前开发分支HEAD：`088251e149982a21435158bd814f6eceaddbd0d3`；main HEAD：`5283624b41c575ca3a1f47e33de51c6e71965e4a`。
- 状态：入口文件重建完成；尚未实际触发新入口，YAML/Actions运行验收PENDING。不得将此项视为15:30业务E2E通过。
## 2026-12-09 BaoStock 全局并发保护（已合并main，生产运行前仍需核实Runner账号权限）

- 用户报告BaoStock曾返回“黑名单用户，请与管理员联系”，目前已解封。用户要求避免再次因并发连接过多触发限制；将全局连接上限固定为 **5**，不把它误解为每个进程/每个工作流各自最多5个。
- 开发开始时以main基线 `5283624b41c575ca3a1f47e33de51c6e71965e4a` 创建隔离分支 `fix/baostock-global-connection-cap-20261209`；开发期间main前进至 `4b4ac7886915c1aa85b7e19ac67158af3bd154db`，已同步该提交中的15:30手动测试入口台账记录。本次没有直接修改main，也没有运行任何BaoStock登录/采集请求。
- 新增 `ashare/providers/baostock_concurrency.py`：通过Linux `flock` 在云主机共享 `/tmp/ashare-baostock-connection-slots` 中维护5个跨进程锁槽；两套Runner位于同一云主机且服务账号具备目录/文件访问权限时共享名额。进程退出/被终止后由内核释放锁；名额满时等待，默认最多等待900秒，超时明确失败，不绕过上限。锁目录由创建者以`0700`创建、锁文件以`0600`创建，因此两套Runner必须以同一OS用户运行，或后续明确配置共享权限；当前尚未读取两套Runner的systemd服务账号，不能宣称该权限前提已核实。
- 已接入共享交易日历provider、15:30日线主进程及其子进程、股票池刷新、历史日线回补、旧交易状态查询；14:40诊断脚本、一次性历史回补workflow及仓库内根目录BaoStock诊断/基准脚本中的直接登录也改为先申请同一锁槽。
- 为避免多个进程池在等待名额时发生worker饥饿，日线采集器调整为每个板块job最多1个BaoStock worker；主进程完成交易日历读取后立即释放连接，再启动worker。四板块job可并行，各自worker及其他BaoStock任务统一竞争5个主机级槽位；15:30 workflow的`DAILY_FETCH_WORKERS`同步设为`1`。
- 新增 `tests/unit/test_baostock_concurrency.py`，覆盖5槽上限、第6个连接被阻止、释放后复用、登录失败释放槽、正常登出释放槽。隔离云Runner Run [48278590011](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/48278590011)，执行SHA `48d7067aa3adea00c747e0e9f101c241677e43e0`：所有改动模块/诊断脚本`py_compile`通过，11/11项相关离线单测通过；测试未登录BaoStock、未请求外部行情。首次测试暴露旧测试仍期望3/2个worker，已同步更新为严格1个worker并在最终Run通过。临时验证workflow已删除，不进入发布diff。
- 开发分支已同步当时main最新提交并补齐全仓直接登录入口；PR #23现已合并。状态：`MERGED_TO_MAIN / OFFLINE_VALIDATION_PASS / REAL_BAOSTOCK_E2E_NOT_RUN`。合并仅更新代码、工作流配置和台账；没有触发正式业务采集、schedule变更、正式邮件、数据写入或云端资产操作。
- 发布审查已完成：PR [#23](https://github.com/Mingo-000/ashare-market-scanner/pull/23) 已于2026-12-09 squash合并；main发布提交SHA `a9892f9efc1a17a4926b499b1e52eb2d57ccb5ea`。合并后核对main仅前进1个提交，新增并发保护模块、两套日线workflow的worker值均为1；临时离线验证workflow在main不存在。历史补采workflow此前仍配置3个worker，已在本PR中同步改为1。离线Run [48278590011](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/48278590011) 对应开发代码SHA `48d7067aa3adea00c747e0e9f101c241677e43e0`，编译及11/11项相关离线单测通过；该Run发生在最后一项仅调整历史补采workflow worker值的提交之前，未执行真实BaoStock登录/行情查询，也未执行发布后main全量回归。


## 2026-12-09 15:30手动分支测试触发修复（北京时间）

- 只读核验发现：main上的手动测试注册文件原为safety-guard占位Job；若手动触发实际落在main，会立即失败并提示选择开发分支。实际Run [48285471387](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/48285471387)（Run #29）事件为workflow_dispatch，但head_branch=main、head_sha=80312e6725cda432e3503fc23199daf6d00e73a0，仅执行safety-guard并失败；没有启动云Runner、没有采集、没有分析、没有邮件或业务数据写入。
- 修复方式：将main上的同名文件改为仅负责转发的dispatch bridge。用户从main触发后，GitHub Actions使用本次运行的GITHUB_TOKEN和actions:write权限，通过workflow_dispatch REST API把原有输入转发至固定开发分支 release/0926-1530-business-clean-20261209；实际业务Job仍由该开发分支自己的workflow执行，并由分支Bootstrap按事件SHA下载/校验不可变代码快照。main桥接Job不运行业务代码、不执行采集。
- 变更文件仅：.github/workflows/four-board-daily-close-manual-test.yml；提交：0b856309758c0771d15935b88297e2a22f004efd。main正式15:30生产workflow、业务代码、正式schedule、SMTP配置均未修改。测试邮件输入默认false；桥接时原样传递输入。
- 验证：GitHub API回读main文件Blob SHA a2a6a2b94c91782406ed896dd04ded72fbd2d74a；workflow ID 446704212仍为active；开发分支HEAD核实为c62dc727a5737970631ba981ff7fad477c85355f，分支实际workflow Blob SHA d72687f3fd0bb0411d1645beaf0a5c932271e827，分支Bootstrap Blob SHA e9b764cc75ce140bd55cf18331ecac7f69312962。
- 当前状态：DISPATCH_BRIDGE_IMPLEMENTED / BRANCH_RUN_PENDING。尚未通过一次真实用户触发验证GITHUB_TOKEN是否成功创建分支Run；必须确认后续Run的head_branch为开发分支、head_sha为上述SHA，并检查分支Bootstrap日志中的代码SHA。此前Run #29不是业务测试，不得计入验收。未发送正式邮件、未执行采集或写入业务数据。

## 2026-12-09 四项业务工作流统一重建（当前状态）

- 当前main基线：`dba2382130e27839c6fe8ba5ceb626496d20751d`；台账同步后提交：以GitHub当前main HEAD为准。
- 用户明确授权：四项任务统一从`main`触发、只读取本次事件SHA对应的main代码；清理旧工作流入口并重建；允许真实采集、正式邮件及reports归档。
- 当前`.github/workflows/`只保留5个YAML：共享Bootstrap及09:26、09:45、14:40、15:30四个业务入口。旧25个诊断、迁移、隔离E2E、一次性补采和重复入口已从main工作树移除；GitHub历史Run、data/reports分支和云端数据未删除。
- 四个业务入口当前均为手动`workflow_dispatch`，没有恢复GitHub Cron。外部cron/systemd timer未检查、未修改；不得据此声称外部调度已暂停。
- 09:45采集模块由开发提交中单独提取，未合并其余分叉业务改动。新增模块读取前一交易日精确的主板涨停股票池，采集09:30–09:35、09:35–09:40、09:40–09:45三根Tencent m5；两次读取仍失败则记FAIL并导出CSV。新增报告、邮件和reports归档链路，归档路径为`daily/YYYY/YYYY-MM-DD/0945/RUN_ID`。
- 15:30工作流保留四板块日线、市场环境、股票池刷新、收盘分析/邮件/归档；新浪行业/概念成分股周更新已并入该入口，在最后交易日北京时间16:00后执行。
- **验收状态：仅代码与工作流结构已提交，尚未执行云Runner编译/单测，也未触发四项真实E2E。** 邮件投递、reports归档回读及SHA256均未验收。不得标记为生产可用或恢复定时。
- 最新代码提交：`dba2382130e27839c6fe8ba5ceb626496d20751d`（四项工作流重建）；随后测试补丁提交：`d54aa2ae967f7113fbf365be28b1526f444e9e39`。当前main SHA须以GitHub实时HEAD复核。
- 下一步：先在云Runner执行09:45编译/定向测试并完成一次真实采集、邮件、归档回读；然后分别验收09:26、14:40、15:30。09:26和09:45的当日正式时点已过时，须等下一交易日实时窗口，不能把盘后补采伪装成实时验收。


### 2026-12-09 15:30 workflow_dispatch 参数修复

- 用户在GitHub手机端启动15:30工作流时收到 `Unexpected inputs provided: ["collection_mode"]`。只读核对main确认 `.github/workflows/four-board-daily-close.yml` 的 `workflow_dispatch.inputs` 仅声明 `trade_date`，与启动表单提交的 `collection_mode=all` 不一致，导致请求在Job启动前被拒绝。
- 已在main恢复 `collection_mode` 输入：必填choice，当前唯一允许值为 `all`；保留 `trade_date` 输入和原有完整15:30 Job链路，不改变采集/分析/邮件/归档步骤，不改变schedule或外部定时。
- 修复提交：`42d11515b700bf0fb429d651c7c5a41fc4e5895e`。本次仅修复启动参数契约，尚未通过新的GitHub手机端表单真实触发验证；也未启动采集、发送邮件或写入业务数据。下一步需从main刷新15:30工作流页面，确认可选 `all`，日期填 `2026-12-07` 后再启动并核对Run。


## 2026-12-09 四项业务工作流可选采集与分析解耦改造（用户明确授权直接修改main）

> 本节是本次四工作流改造的现行记录。用户明确要求“当前版本直接在main上面改造”，因此本专项直接在main实施；该明确授权仅适用于本专项，不自动改变其他任务的分支/发布门禁。

### 本次基线与当前状态
- 改造基线main SHA：`3542d78d9c70f4138387434db74ee00779c35c7a`。
- 本专项业务代码改造提交集末端SHA：`f4a85fe39cc77914ae22d376a4d9756c8bd77b21`；本节台账追加提交SHA：`cbf7a472fac1d74f66b92d9ce992701615926abd`。
- 四个workflow均已在main修改；未创建/使用开发分支，未触发正式采集，未发送正式邮件，未修改schedule/外部cron/systemd，未删除或迁移云端数据。
- 当前状态：`IMPLEMENTED_PENDING_VALIDATION`。静态代码和工作流修改已提交；所有新增/更新测试均尚未在云Runner执行，不能标记测试通过或E2E通过。

### 1. 15:30收盘工作流
- Workflow：`.github/workflows/four-board-daily-close.yml`，blob SHA `159737c8f3146f64ca2746ffdbfd0b74a4ed689b`。
- 输入：`trade_date`、`collect_market`、`collect_daily`、`board_selection`（ALL或SH/SZ/CY/STAR逗号列表）、`send_email`、`validation_only`。默认保持原正式行为：市场+日线、ALL、发送邮件。
- 采集与分析解耦：市场采集失败不阻断个股日线采集；选中板块独立执行，其他板块继续；分析按实际请求/成功数据范围运行，不再把四板块ALL作为分析硬门禁。
- 市场环境与行业/概念行情缺失时保留覆盖率诊断；新增行业、概念分别覆盖率及成分覆盖率。个股日线报告按板块给出预期/覆盖/缺失比例。
- 报告文件质量与数据质量分离：数据质量FAIL不阻断有效诊断报告邮件；数据失败报告Manifest标记`DIAGNOSTIC_NOT_FORMAL`，不会伪装正式完整报告。市场数据、板块日线、失败类型和比例进入邮件/Markdown。
- 竞价池刷新只在选中SH+SZ且两板数据完整时执行，避免部分板块数据覆盖完整竞价池；分析任务仍在部分失败后继续。
- 新增`validation_only=true`：只编译和执行相关单测，不采集、不分析、不发邮件、不归档。
- 关键文件blob：`ashare/orchestration/daily_close_task.py` `c43af34b8c342a463a423e803fb43266fc4d4835`；`ashare/collectors/daily.py` `20cc9315a2a690f9d0785ea49bfefbc3ae1d67df`；`ashare/analysis/market_context.py` `c97267a15492b6af100c9238419207207531f6a2`；`ashare/reporting/templates/daily_close.py` `2a76f9143fad981a5f22cf147d5ef97edaad38fd`；`ashare/reporting/lifecycle.py` `26ca74514a6bef5ea67a2d703022dcdc5c83940a`。

### 2. 14:40五分钟K线工作流
- Workflow：`.github/workflows/four-board-afternoon-scan.yml`，blob SHA `e67c45d8e69e56f198d9d8d341b2801aec3f45bb`。
- 输入：`trade_date`、`collect_market`、`collect_intraday`、`collection_time`、`market_context_version`、`board_selection`、`send_email`、`validation_only`。时间支持单点HH:MM或包含端点的HH:MM-HH:MM区间。
- 采集器先获取Tencent原始5分钟序列，在内存中计算截止时点的会话摘要，只持久化用户选择的目标bar/时间区间bar；不再将全天5分钟K线写入快照。快照同时保存紧凑的会话开盘/最高/最低/累计成交量摘要，供分析使用。
- 分析仍以区间结束时点作为决策时点；区间内bar被保留，目标时点的会话统计由采集阶段计算。该行为尚待单测和真实回放验证。
- Sina市场版本独立选择，新增0945版本；禁止市场版本晚于所选5分钟截止时点，避免历史/时点分析发生未来数据泄漏。
- 市场采集失败明确标记`market_collection_status=FAIL`及行业/概念/成分覆盖比例，但不阻断有效个股bar分析；只要报告工件质量通过且至少有可处理板块，继续生成Action Log、邮件及诊断归档。
- `validation_only=true`不采集、不分析、不发邮件、不归档。
- 关键文件blob：`ashare/collectors/afternoon_1440.py` `fe5a1d877a5d5e152416b45c1c1384b336538fad`；`ashare/orchestration/market_kline_task.py` `193f52e7b513a0ea5ceec165ed0c851c1053f72a`；`ashare/analysis/data_access/intraday_snapshots.py` `88593aef185b0b5f5515ad1cad8db2297b88038c`；`ashare/analysis/afternoon_1440.py` `b27d26a011766091e4dcd4a25b0b18b340464c6d`；`ashare/orchestration/afternoon_1440_task.py` `a8d51763021a00136f1a25e840f73b8c14c19aad`。

### 3. 09:26竞价工作流
- Workflow：`.github/workflows/auction-analysis.yml`，blob SHA `aceb16700c188adafc5cbfbb3e308b279166ac3d`。
- 新增`collect_market`、`send_email`、`validation_only`输入；不提供SH/SZ/CY/STAR分板块市场选择，业务仍围绕竞价股票池。
- 采集任务只做竞价数据与可选Sina市场数据采集；市场数据关闭时标记NOT_REQUESTED。
- 分析显式接收市场上下文；市场缺失/部分失败不再阻断竞价分析、策略、报告和诊断邮件。市场失败与竞价输入缺失分别写入failure_types及数据质量状态。
- 报告工件质量与数据质量分离；可交付的诊断报告仍可邮件发送，数据质量FAIL时归档Manifest标记`DIAGNOSTIC_NOT_FORMAL`。
- `validation_only=true`只编译/单测，不采集、不分析、不发邮件、不归档。
- 关键文件blob：`ashare/orchestration/auction_task.py` `14b051cd1563d3bdb2d4dbb5624102b0566b7dc3`；`ashare/orchestration/auction_analysis_task.py` `d472a49947e92e8a783dd30acf1731087b8cdf31`；`ashare/reporting/auction.py` `eb345bb1ff901c39ab1cb7b50aea3069b6231457`；`ashare/reporting/templates/auction.py` `abb2b63c75acc2be3376b4f6bdd0ea5110aeeefc`。

### 4. 09:45开盘股票池工作流
- Workflow：`.github/workflows/opening-pool-0945.yml`，blob SHA `5de86998b111e7fac7496146cc12fef921572690`。
- 采集与分析拆为两个独立Job：采集Job只负责冻结的前一交易日主板涨停股票池前三根Tencent 5分钟K线及可选Sina 0945市场数据；采集程序不再生成报告、不发邮件、不归档。分析Job独立读取采集快照，完成开盘特征分析、策略状态、报告、邮件和reports归档。
- 新增开盘特征：竞价/开盘缺口、首根bar收益、前三根累计收益/高低幅、成交量、量能递增、收盘方向、前一日收盘/成交量比较及数据状态。缺少前一日历史会明确标记PARTIAL。
- 新增`opening_0945` FOUNDATION_ONLY策略入口，当前状态为`PENDING_RULES`；未擅自创造买入阈值或买入信号，逐股策略输出明确`NOT_EVALUATED_RULES_UNCONFIRMED`，候选数保持0，待用户确认正式策略规则。
- 市场数据缺失、前三根bar不完整、前一日历史缺失分别进入failure_types；数据质量FAIL但报告工件有效时，仍可发送诊断邮件并以`DIAGNOSTIC_NOT_FORMAL`归档。
- `validation_only=true`只编译/单测，不采集、不分析、不发邮件、不归档。
- 关键文件blob：`ashare/orchestration/opening_0945_task.py` `7cd73d0cd9b47188d896df7fac28880242fe7114`；`ashare/orchestration/opening_0945_analysis_task.py` `d916abad34f1cb69cc5ef0c77ae48b35ace34b54`；`ashare/analysis/opening_0945.py` `18d819eba4deb83fd3c4a91fb80551a8b602e2b6`；`ashare/reporting/opening_collection.py` `610367d89d801e6c625d7511ecf795e08b3a97c9`；`ashare/strategies/opening_0945.py` `5095d2218304215d5ab8f9610e5280c7855ad688`；`ashare/strategies/registry.py` `7728f8839bcc81b1229f2734dfdcb25d39a01609`；`ashare/strategies/engine.py` `abb5e513ca8fbea3328be3f4c1b0f1c9b13ff08d`。

### 5. 公共规则、测试与未完成验收
- 15:30和14:40复用`ashare/orchestration/board_selection.py`规范化板块选择；Sina版本白名单新增0945，并通过runner暴露`market-context-0945`。
- 15:30/14:40/09:26/09:45四个workflow均新增无写入`validation_only`入口，测试默认不发邮件、不归档；正式默认行为保留原业务发送设置。
- 已新增/更新的重点回归测试：15:30板块解析、报告数据FAIL仍可交付、Sina缺失文件时部分覆盖比例；14:40单点/区间解析、未来市场快照拦截、只持久化选中bar、紧凑会话摘要分析；09:26市场缺失时诊断交付；09:45三根bar特征、collection-only边界、报告市场FAIL诊断、策略保持待确认。
- **未执行任何上述测试。** 当前无新增Run ID；没有真实E2E、没有邮件投递验收、没有reports归档回读SHA验收。所有测试/业务E2E状态保持PENDING。
- 下一步：先分别在四个Actions页面以`validation_only=true`运行单测/编译；修复所有失败后，再按用户确认顺序做隔离业务E2E（15:30、14:40、09:26、09:45），测试邮件关闭；验证报告/归档SHA后再讨论正式邮件和日常生产启用。
- 15:30验证入口：[Actions workflow](https://github.com/Mingo-000/ashare-market-scanner/actions/workflows/four-board-daily-close.yml)；14:40：[Actions workflow](https://github.com/Mingo-000/ashare-market-scanner/actions/workflows/four-board-afternoon-scan.yml)；09:26：[Actions workflow](https://github.com/Mingo-000/ashare-market-scanner/actions/workflows/auction-analysis.yml)；09:45：[Actions workflow](https://github.com/Mingo-000/ashare-market-scanner/actions/workflows/opening-pool-0945.yml)。

## 2026-12-10 四项工作流 Run ID / Attempt / Commit SHA 核验机制

- 状态：`IMPLEMENTED_PENDING_VALIDATION`（仅开发分支；未合并main、未启用生产）。
- 基线：main SHA `2d5345624d5b205090d48c0f79e4d63894d50560`。
- 开发分支：`feat/run-id-collection-verification`。
- 新增公共能力：`ashare/orchestration/run_receipts.py`。每项采集结果生成独立receipt，绑定GitHub Actions `run_id`、`run_attempt`、`commit_sha`、交易日期、工作流、数据组件及状态；对快照、报告和清单文件保存SHA256，分析阶段逐项核验身份、范围和文件SHA。
- 四项工作流统一注入 `ASHARE_RUN_ID`、`ASHARE_RUN_ATTEMPT`、`ASHARE_GITHUB_SHA`；15:30/14:40使用工作流key写入market/daily/intraday receipts；09:26/09:45在各自采集编排中写入market及股票池数据receipts。
- 分析阶段采用严格FAIL-CLOSED：本次Run/Attempt/Commit SHA凭证缺失、身份不匹配、快照路径不匹配、文件不存在或SHA256不匹配时，该数据组件直接标记`FAIL`，分析程序不得读取或使用旧快照；旧文件只保留在存储中，不得作为本次运行的替代输入。只有本次凭证通过且状态为PASS/PARTIAL、对应文件SHA一致时，才允许读取本次数据。市场凭证还必须绑定`resolve_market_context_files()`实际解析的精确日期/版本行业概念行情文件。
- 14:40清单路径和09:45采集目录增加Attempt维度；receipt本身也按Run ID+Attempt分文件保存，避免并发运行或同一Run重跑互相覆盖。Run ID是一次workflow run的主标识；Re-run会保持Run ID不变并递增Run Attempt，因此二者必须一起核验。缺少显式Attempt或有效Commit SHA时，凭证生成/验证直接失败。
- 新增`tests/unit/test_run_receipts.py`，覆盖身份/Attempt/Commit SHA、文件SHA、缺失凭证、旧数据状态、空凭证、Attempt隔离和Sina行情快照精确路径；更新09:26与09:45编排单测以提供真实格式的当前Run身份；扩展14:40 Attempt隔离路径测试；四项工作流验证步骤已加入receipt测试及编译检查。14:40 validation_only也已修正为不会继续执行分析、邮件或归档。
- 四项分析入口均先验证receipt再读取本次采集快照；09:26竞价文件、09:45 manifest/bars/failures、14:40 manifest及板块快照、15:30各板块当日日线文件均执行精确路径与SHA核验。未通过时不读取相应旧文件、不进入该组件策略计算，报告写入明确FAIL原因；其他独立组件仍按各自凭证判断。09:26没有本次竞价凭证时不分析前一日股票池、不执行竞价策略；09:45市场凭证在开盘K线采集前单独落盘，避免K线采集异常吞掉已成功的市场凭证。14:40禁止通过环境变量指定其他Run的采集结果。
- 尚未在Runner执行compileall/单测/故障注入E2E；尚未验证四项真实采集、邮件投递或归档回读SHA。不得标记验收通过。
- 本次未触发Actions，不采集、不发邮件、不修改正式schedule/外部cron、不删除或覆盖权威数据；所有改动仍在上述开发分支。
- 下一步：先完成静态diff审查与隔离测试，再按第2节发布门禁审查；未经用户明确确认不得合并main。


## 2026-12-10 Run Receipt身份缺失测试环境修正

- 针对14:40 Run [48370318700](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/48370318700)中77项测试仅1项失败的情况，确认失败测试仅删除了ASHARE_RUN_ATTEMPT/ASHARE_GITHUB_SHA，但GitHub Actions运行环境仍提供GITHUB_RUN_ATTEMPT/GITHUB_SHA备用变量。
- current_run_identity()从GitHub原生变量回退读取身份是预期行为，不修改生产校验逻辑，不放宽缺失身份FAIL-CLOSED规则。
- 已修正tests/unit/test_run_receipts.py::test_missing_attempt_or_commit_identity_fails_closed：模拟Attempt缺失时同时清空GITHUB_RUN_ATTEMPT；模拟Commit SHA缺失时同时清空GITHUB_SHA。其他测试和业务逻辑不变。
- 测试修正提交：65ef4a3c22fcec710ff22c37321cb75a2472b772（直接提交main）。本次提交后仍须执行14:40 validation_only专项回归；在新Run全部通过前，状态为FIX_COMMITTED_PENDING_VALIDATION，不得启动真实采集、分析、邮件或归档链路。


## 2026-12-10 14:40凭证交接与新浪复用最小化修复

- main代码修复提交：`308f3099d9b7a6652757b47f58e882869ce5d948`；后续修正collection_task中状态变量赋值顺序：`8e92e8d02b99f3e4d0c773b04f938f924c989974`；历史/延迟14:40新浪请求保护最终纳入main的提交：`58463fc2a4ae63036b31571ae08e47898464feb4`。
- 腾讯5分钟数据：14:40本次运行receipt只绑定本次run/attempt/commit及采集manifest文件哈希；各板块数据文件的相对路径和SHA256继续由manifest保存，并由intraday snapshot reader在分析读取时按data_root解析、校验。移除receipt中重复登记的板块artifact列表，避免相对路径被错误地按工作目录解析并重复校验。
- 新浪行业/概念行情：14:40已有文件不再触发请求；复用前检查CSV字段、交易日、版本、Sina来源、板块身份、重复项、关键行情字段及采集时间。1440版本要求采集时间在交易日14:40至14:45之间。若文件不存在，只允许在交易日当天14:40至14:45窗口内实时采集；历史日期或延迟启动且无文件时直接FAIL，不向新浪请求当前行情冒充历史快照。合格文件由本次运行生成新的PASS receipt并绑定文件SHA；不合格文件FAIL且不自动重新请求或覆盖。14:40 MarketIndexCollector每个Sina endpoint最多2次请求（首次+一次重试）；403/429沿用立即熔断。
- 离线测试新增：有效14:40旧文件零请求复用、无效文件不重新请求、14:40 collector重试上限；14:40 validation_only工作流增加`tests.unit.test_market_context_sina`。
- 本轮没有启动任何真实行情采集，没有请求新浪或腾讯，没有发邮件，没有修改正式schedule或清理数据。状态：`IMPLEMENTED / OFFLINE_VALIDATION_PENDING / REAL_COLLECTION_NOT_RUN`。下一步只允许运行14:40 workflow的`validation_only=true`离线验证，并将`collect_market=false`、`collect_intraday=false`、`send_email=false`；全部通过后再由用户批准一次真实历史日期完整链路测试。

## 2026-12-10 14:40历史回放市场快照缺失状态修复

- 修复基线：历史测试Run `48443114714`，原代码SHA `bd737992a9c136ebc31b9459682af66fbff93df1`。该Run四板块腾讯5分钟数据均100%覆盖、分析完成；由于没有2026-12-09的Sina 14:40快照，采集器按保护规则拒绝在次日请求实时Sina数据，但把“历史快照不存在”记为FAIL，导致诊断报告被质量门禁阻断。
- 修复行为：历史/延迟14:40快照不存在时，采集器返回`MISSING`并保留审计报告，HTTP请求数为0；collection receipt绑定当前Run ID、Attempt、Commit SHA及审计报告SHA。凭证验证只允许将该receipt识别为`MARKET_SNAPSHOT_MISSING`，不允许它授权任何市场行情文件读取；如MISSING receipt同时声称有snapshot_path，验证仍FAIL。
- 14:40分析将经当前Run/Attempt/Commit和审计报告SHA验证的市场快照缺失状态传递为`market_context.status=MISSING`，不调用市场分析、不读取旧快照。腾讯四板块仍按原有本次采集manifest/板块SHA校验后分析。报告整体标记`PARTIAL`、数据质量标记FAIL、failure_types说明市场环境MISSING；报告工件质量门禁可通过时允许诊断归档，邮件仍受`send_email=false`控制。
- 新增/更新测试：历史Sina 1440缺失快照MISSING且零请求；MISSING receipt可作为诊断状态验证；MISSING receipt不得携带或授权snapshot_path。现有报告生命周期已允许`MISSING`市场状态。
- 本轮只改14:40相关代码和测试；未运行真实行情采集、未请求新浪/腾讯、未发送邮件、未启动归档、未修改schedule/外部定时器、未删除或覆盖行情数据。代码已提交main，离线验证待执行；在专项validation_only通过前，不得再次启动真实历史采集。

## 2026-12-10 14:40实时市场行情与指定个股5分钟K线解耦（PR #28）

- 用户确认采用：14:40市场环境/行业/概念行情使用本次运行时新浪实时快照；个股行情按用户指定的Tencent 5分钟K线结束时点采集并使用该bar收盘价。两者时间独立，报告分别记录实际市场快照时间与个股bar结束时间。
- 历史交易日不得请求当前新浪实时行情冒充历史快照；实时市场快照只能附着于当前北京时间交易日。市场实时快照版本带采集时分秒及微秒，采集凭证记录实际请求时间。
- 市场成交量比较基准：对live快照，选择最近一个历史交易日中与当前快照时刻最接近的可用板块快照；固定时点版本仍按原同版本逻辑。
- 14:40邮件明确显示新浪实时行情采集时间和个股5分钟K线收盘时点。移除人工选择固定Sina版本输入，避免市场快照被错误绑定到个股bar时间。
- 开发分支：feat/1440-live-market-context；隔离云Runner验证Run [48488232578](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/48488232578)，编译及77项定向回归测试全部通过，测试使用隔离临时目录、未请求真实行情、未发送邮件。
- PR [#28](https://github.com/Mingo-000/ashare-market-scanner/pull/28) 已由用户确认后squash合并main；合并提交SHA：1d9e72afb3c08154fcab422f695ff64ed994980a。改动文件限于14:40采集/编排/分析数据访问/邮件模板及相关测试。
- 当前main 14:40 workflow仍为workflow_dispatch手动入口，未配置GitHub cron；本次未更改GitHub schedule或外部cron/systemd。真实行情采集、正式邮件、reports归档回读仍待本次main运行验证。


## 2026-12-10 恢复14:40 GitHub Actions自动调度

- 用户明确授权恢复14:40自动运行。main正式入口 .github/workflows/four-board-afternoon-scan.yml 新增GitHub Actions schedule：40 6 * * 1-5（UTC），对应北京时间周一至周五14:40。
- schedule事件没有workflow_dispatch的inputs，因此已显式设置定时事件默认行为：采集新浪实时市场行情、采集四板块腾讯5分钟个股行情、目标K线结束时间14:40、板块ALL、正常执行分析/报告/归档并启用正式邮件；手动workflow_dispatch输入行为保持不变。
- 定时任务增加A股交易日历门禁：使用BaoStock交易日历检查北京时间当日；非交易日跳过市场/个股采集及分析，避免周末和法定休市日运行。交易日历接口异常时步骤失败关闭，不继续采集。
- GitHub Actions cron仅是工作日触发，非交易日由交易日历跳过。GitHub schedule触发时间可能因平台负载延迟，不保证14:40:00准点；14:40实时Sina采集仍受程序自身时点/数据可用性保护。
- 本次只修改main正式14:40 workflow及台账；未修改09:26/09:45/15:30工作流，未触碰外部cron/systemd timer或Runner服务。
- Workflow提交SHA：9fc64da01e53b63823809bba57314a0158425a5f；文件SHA：f144ef94c8c8c5e4cfbf2bd7472d1a0eeb6d7e9d。未手动触发本次workflow；首次自动运行将在下一个工作日的GitHub schedule窗口发生，实际运行结果、邮件和归档仍待首轮验收。

## 2026-12-10 14:40邮件新增图表股票名单

- 用户确认新增要求：在个股图表内容之前，增加一张表，列出所有实际带图的股票，便于东方财富图片导入股票列表。
- 已在 `ashare/reporting/templates/afternoon_1440.py` 增加“图表股票名单”表，字段为序号、股票代码、股票名称；位置在数据异常摘要之后、各板块个股图表之前。
- 名单严格按本次报告输出目录中实际存在的 `chart_file` 生成；未生成图片、未入选图片配额或图表文件不存在的候选股不会进入名单；按股票代码去重。
- 纯文本邮件同步列出同一份名单；不改变候选资格、评分、图表配额、图表生成或其他报告布局。
- 新增测试 `tests/unit/test_afternoon_1440_reporting.py::test_email_lists_only_candidates_with_existing_inline_charts_before_stock_sections`，覆盖只列实际存在图表文件的股票及名单位置。
- 当前代码与测试已提交main；本次定向测试尚未执行，不能标记为通过。未启动生产采集、未发送邮件、未触发正式14:40任务。


## 2026-12-10 14:40邮件模板确认版合并

- 用户已确认隔离预览版式，并授权合并。PR [#29](https://github.com/Mingo-000/ashare-market-scanner/pull/29) 已squash合并到main，合并提交SHA：`30c853ad64074c22be34b3ba35db5077a7882313`。
- 本次只修改 `ashare/reporting/templates/afternoon_1440.py`；最终模板blob SHA：`ffaa78a41c72d5f7ebd75f0bf57a775e2d3b291e`。正文图表股票名单按四板块分组，每板块名称/评分两列，共8列；附件 `候选股票名单.csv` 为4列，每板块一列，仅名称与评分；图表名单和图表内容只使用本次实际存在的图片文件，并按板块/股票去重。
- 修正邮件HTML底部附件名称说明，使其与实际附件 `候选股票名单.csv` 一致。
- 未修改采集、分析、选股、评分、图表配额、正式工作流或调度；未触发采集、正式邮件或生产Run。用户另要求将版式应用于其他任务，但当前主台账/工作流清单只登记09:26、09:45、14:40、15:30四个正式业务入口（即14:40之外仅有三项）；其他任务的具体范围待用户澄清后再开发。


## 2026-12-10 14:40 GitHub自动调度停用与腾讯采集参数核对

- 用户明确授权停用14:40 GitHub Actions自动调度，以便后续转向云端定时采集。已从 `.github/workflows/four-board-afternoon-scan.yml` 删除 `schedule: 40 6 * * 1-5`，保留 `workflow_dispatch` 手动触发入口及其原有inputs。
- workflow变更提交：`dbd13c76518852d75dedb51ef5630ffd31e0732e`；文件blob SHA：`4de8a5a38dc132cb2db779308be08a1d486b3241`。已重新读取main文件确认不含schedule且保留workflow_dispatch。此提交只移除GitHub Actions schedule，不代表GitHub workflow被整体禁用；手动入口仍可用。
- 旧14:40腾讯5分钟K线采集参数经 `ashare/collectors/afternoon_1440.py` 和 `ashare/providers/tencent.py` 核对：逐只股票调用腾讯K线接口；每个板块默认 `max_workers=12`；首次请求失败或缺少目标bar时最多重试1次（总计最多2次/股）；重试前等待0.25秒；requests timeout为连接5秒、读取12秒（`TIMEOUT=(5,12)`）。请求参数为单股symbol的 `m5,,,640`。本参数是旧K线采集器的代码事实，不等同于腾讯实时行情接口已验证安全。
- 后续实时行情采集开发以该并发/重试/超时设置作为用户指定的初始参照；必须额外识别HTTP 403/429并停止采集，不得无限重试。是否沿用逐股请求或使用接口批量能力，需通过代码审查和小规模测试确认，不能擅自提高请求强度。
- 用户计划2026-12-11在14:40实际使用云端定时采集功能，并在此前安排不同时间的多次实时行情测试。云端定时机制尚未配置/验证；本次没有修改云端cron/systemd、Runner服务或其他workflow schedule，没有触发采集、测试邮件或归档。
- 腾讯实时行情代码开发仍在分支 `feat/tencent-realtime-quotes-1440-0945`，分支起点 `9c3ffd60cddcdeb9403282df05ccc40a03425602`；截至本记录时尚无代码提交、PR或Actions Run。14:40实时行情替代K线、09:45多次实时采样、分析输入契约改造和隔离验证均未完成。


## 2026-12-10 正式任务市场行情采集统一暂停

- 用户明确授权：因现有行业/概念成分股及市场行情数据可靠性不足，立即暂停main上所有正式任务的市场行情采集，宁可暂时不使用市场环境数据，也不继续使用不可靠数据。
- 已在main修改以下正式workflow，保留个股竞价、个股日线、个股盘中行情、分析报告等非市场行情业务：
  - `.github/workflows/auction-analysis.yml`（09:26）：workflow_dispatch的`collect_market`默认值改为false；采集Job和分析Job均强制设置`COLLECT_MARKET=false`，即使手动输入勾选true也不会触发市场行情采集。
  - `.github/workflows/four-board-afternoon-scan.yml`（14:40）：`collect_market`默认值改为false；pipeline强制`COLLECT_MARKET=false`；市场环境采集步骤固定跳过。个股盘中采集入口保留。此前GitHub schedule已单独移除，workflow_dispatch保留。
  - `.github/workflows/four-board-daily-close.yml`（15:30）：`collect_market`默认值改为false；市场环境采集Job固定跳过；分析Job强制`COLLECT_MARKET=false`；每周新浪行业/概念成分股刷新Job固定跳过。个股日线采集与股票池刷新流程保留。
- 本次未删除任何市场历史文件/Manifest，未修改或覆盖市场数据；未触发正式任务、未发邮件、未执行日线补采；未更改外部cron/systemd或Runner服务。
- 提交记录（均直接进入main，按先后顺序）：
  - 09:26采集Job强制关闭：`1403e7272dc76793606ff0b77b6c2d5a263b04b0`；分析Job也强制关闭：`2b610dbfec8ca28301bcd0eeea24e26a6d8c3118`。
  - 14:40市场行情步骤固定跳过：`536790351257d12ccff642e3241c14e96513dbee`。
  - 15:30市场行情及每周成分股刷新固定跳过：`4008c69c28a66748aefddc3242beeac4d781ce2a`。
- 当前状态：市场行情采集暂停已写入main，待最终重新读取三份workflow和main HEAD做逐项确认；后续新市场数据源必须在独立分支开发并完成覆盖率、时间戳、成分口径和真实实时采集验证，经用户确认后才能恢复正式任务。


## 2026-12-11 四板块日线CSV自动重采替换规则（独立分支开发中）

- 用户确认：同一板块/日期重采自动替换旧CSV，不要求人工先删除；用户仍可维护时手动删除。旧CSV替换后退出正式读取路径，旧版按SHA256归档用于审计/恢复；保留期限和空间预算后续另定。
- main基线：`4267c929e36b744f11011413bdf656a19cb05ff3`；独立分支：`fix/daily-recollect-merge-semantics`。禁止直接修改main。
- 写入前必须完成100%股票-交易日覆盖、无缺失、无无效行、无重复记录、无采集/处理错误的质量门禁；失败时保留旧CSV。
- 新CSV先写同目录临时文件，flush/fsync并回读核验字段、日期、唯一代码、数值、行数和SHA256，再原子替换。
- 每板块日线目录新增`manifest.json`，记录当前CSV SHA256、采集时间、collection version、Run ID/Attempt、代码SHA、行数、覆盖/新增/移除数、前一版本SHA；旧版本按SHA256归档。Receipt同时记录CSV和Manifest SHA256。
- CSV/Manifest双文件发布使用事务journal与回滚；离线测试覆盖首次创建、重采替换、旧版留存、校验失败保留旧版、Manifest失败回滚、中断恢复和SHA一致性。
- 测试只用临时目录/合成数据，不调用BaoStock、不写云端正式目录、不发邮件、不触发正式workflow。验收前不执行12/8、12/10补采；通过后补采仍需用户另行授权。
- 状态：独立分支离线验收通过（Actions Run `48594482048`，Python编译及6项单测PASS）；Draft PR #35 已创建待审查。main合并和12/8、12/10补采均未授权。
