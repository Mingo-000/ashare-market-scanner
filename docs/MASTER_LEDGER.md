# 主台账（唯一执行入口）

最后更新：2026-12-07（北京时间）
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
4. 所有日期、时间和计划均使用北京时间（UTC+8）。失败重试最多3次，不做无意义长时间轮询。
5. 用户已确认的策略硬条件、数据口径、任务时间、层级职责和正式配置不得在重构时顺手改变。
6. 采集、分析、策略、回测/优化、报告、通知和存储按职责分层。测试/研究输出必须隔离；研究层不得自动修改正式策略参数或触发生产任务。
7. 不把提交代码、workflow启用、Run创建、Runner启动、workflow绿色或邮件被SMTP接受单独当成业务验收完成；结论必须有对应执行证据。
8. 未经单独授权，不启动正式采集、扫描、竞价、正式邮件、历史回补、回测、参数优化、数据迁移或云端清理。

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
- 状态：`TODO_OR_BLOCKED`（依赖隔离及Reporting单行语法修复已提交，待用户重新手动触发）。
- Run [47758273672](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47758273672)，#43，手动触发。
- 代码提交：`1355adc2dc4da0d46184321049bbc621cbfd8d2b`。
- 已验证：Bootstrap成功，云端Runner完成main代码准备和SHA校验；Python 3.11初始化及隔离临时目录创建成功。
- Run #43最终失败于依赖安装；pip为满足`requirements.txt`中的`akshare>=1.18.0`反复回溯版本，但Runner环境没有可用的`lxml`分发包，报`ResolutionImpossible`。旧分支引用检查、compileall和unittest均被跳过；always清理步骤成功。
- 离线单测不调用实时AKShare采集；AKShare仅在竞价collector实际请求时延迟导入。现已新增`requirements-test.txt`，仅安装离线测试需要的requests、pandas和matplotlib，避免将生产采集依赖带入离线测试环境。
- 依赖修复提交：`requirements-test.txt` commit `a1a283d1a19ddc5294800179c2670667f8f2e608`；workflow依赖安装步骤 commit `108da59c68e81c9a265c0b465f9ebb0c3bc7b43a`。
- 重新检查当前main发现下一处已知编译阻断仍存在：`ashare/reporting/auction.py:99` 的f-string嵌套双引号在Python 3.11下产生SyntaxError。此前用户对Reporting的R-07决定为暂不修改；用户于2026-12-07明确授权仅修复该行语法错误；修复仅调整f-string内引号，不改变Reporting职责、接口或业务行为。完整全仓编译必须包含该文件，不能排除Reporting或缩小范围。
- 因此状态为单行修复已提交，待用户手动重跑完整workflow；验收标准仍为分支引用检查、全仓compileall、完整unittest全部通过及always清理步骤完成。
- 该workflow仅手动触发，不执行生产任务、不发送正式邮件。

### B. main-only架构核验
- 静态核验：`main` 当前16个workflow文件；13个调用共享Bootstrap并指定 `code_ref: main`；2个云端迁移workflow在main的YAML内执行自包含脚本，没有从旧业务分支获取代码。
- Bootstrap固定 `main` 并拒绝非main输入。
- 全量验证workflow中的旧分支字符串是静态审计匹配规则，审计步骤排除自身，不是运行依赖。
- main-only代码来源与workflow引用静态核验已完成；动态全量编译/单测尚未通过，最终验收待修复后的手动Run完成。旧分支清理状态在用户删除并复核后单独关闭。

### C. 旧分支清理
- 状态：`VERIFIED_EXECUTION`。
- 用户已在GitHub网页端完成删除；助手重新读取全部分支并翻页核验，当前仅剩 `data`、`main`、`reports` 三个分支，第二页为空。
- 旧开发/测试/实验分支引用已清理；三个保留分支均存在。未清理GitHub Actions历史记录或云端资产。

### D. 台账治理
- 本轮已将旧版详细台账整体保存到 `archive/`，避免丢失历史。
- 当前主台账、项目状态看板、工作流清单和每日任务看板改为短版现行文档。
- 后续只在对应专项技术文档维护设计细节；历史Run、旧分支和过期执行说明进入归档，不再复制到多个当前台账。

### E. Strategy Performance & Feedback

- 设计与模块框架已写入 \`docs/STRATEGY_PERFORMANCE_FEEDBACK.md\`、\`docs/RESEARCH_LAYER_IMPLEMENTATION.md\`；测试矩阵：\`docs/STRATEGY_PERFORMANCE_FEEDBACK_TEST_PLAN.md\`。
- Research代码已包含不可变推荐快照、策略结果适配、日线结果跟踪、MFE/MAE、执行/退出代理、表现评价、归因、Formal/Candidate/Shadow比较、漂移和反馈提案门禁。
- 最新代码包含本轮静态审查修复：快照哈希验证；按冻结决策价计算盘后结果；交易日历校验；未成熟退出周期不得提前TIME_EXIT；停牌/退市/公司行动阻断成交或退出；周期到期必须使用交易所日历边界。
- 验证Run #44： [47760688278](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47760688278)，测试SHA \`ada93eb4dd3a26bc2b7934ada7033418ce60f927\`。Bootstrap、依赖安装、旧分支引用检查和全量compileall通过；282项单测中2项失败、15项错误。反馈专项12项测试和原Research foundation测试均通过，但其后又有Research修复提交，当前HEAD仍须重测。失败项涉及既有Collector、Reporting、Auction池/通知和测试导入；全仓库回归尚未绿色。
- 下一步先在最新main HEAD重新运行手动工作流并修复Research专项问题；不得通过跳过测试或缩小范围宣称全仓库通过。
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

审计基准时间：2026-12-07（北京时间）
审计起始代码基准：`68d69fc94c9d98d2a5e6cffcebe2792cd3682d1c`。审计期间main继续前进，复核时最新HEAD为`f22ffc7e3222e1c1344aa4fc0555addaa492061c`；`ashare/storage/runner_audit.py`仍为blob SHA `5612c329a122b269113d1537e9c497bea2f9f70a`，本次发现的inode审计缺口仍存在。

- 用户提供的旧基准 `31e5b146bfeb9be47e8fcb36dfcfef4c987dca6f` 已不是main最新HEAD。
- 最新已核验的既有只读审计 Run `47753797614`（代码SHA `016a3debf9ce46a04236ec40085a63af3af6aead`）成功，20项存储测试通过；报告显示代码快照88个、含Git元数据77个、pack文件78个、初步候选58个。
- 58个候选根级`.git`目录的路径累计大小为1,661,128,157 bytes（约1.66GB）。该数字不是物理可回收空间。
- 两套Runner安装均被发现；Run日志记录Runner 1与Runner 2的Listener进程，Runner 2当时另有Worker。不得据此停用任一Runner。
- 当前main工作流清单为16个；14个调用共享Bootstrap并指定`code_ref: main`，另有2个自包含云迁移工作流。GitHub活动Run查询当时未发现运行中任务。
- **审计未完成/阻塞：**Run `47753797614`的`ashare/storage/runner_audit.py`未采集`st_dev/st_ino/st_nlink`，未完成跨目录硬链接及活动进程工作目录关联核验；日志仅展示最大的12个候选目录，未输出完整58项清单。该Run也未上传Artifact，完整JSON仅保存在云端diagnostics。
- 因此，真实可回收物理空间、逐目录风险及可安全处置清单均为`UNKNOWN / NOT VERIFIED`。不得将1.66GB作为清理收益，不得删除或改动任何快照、Git元数据、Runner或缓存。
- 阶段一状态：`BLOCKED_PENDING_COMPLETE_READ_ONLY_INODE_AUDIT`。后续须先补齐只读审计能力并在云端执行，输出58项逐目录清单、inode/硬链接归属、活动引用及按实际分配块计算的可回收空间；完成后再更新本节。未经用户单独授权，不进入任何清理操作。
- 本次未执行数据迁移、云硬盘/COS配置、正式业务任务或破坏性操作。
- 审计期间main新增研究/策略相关提交，未改变本次审计脚本；本次不将起始SHA误报为最终HEAD。后续深度审计必须以实际执行时重新读取的HEAD为准。

