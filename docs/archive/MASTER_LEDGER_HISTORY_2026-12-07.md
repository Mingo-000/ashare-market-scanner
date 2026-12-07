> **ARCHIVED / 历史归档：** 本文件仅用于追溯旧记录。所有现行规则、状态和操作指令均以 `docs/MASTER_LEDGER.md` 及其索引的当前专项文档为准。不得将本文件中的旧分支、旧workflow、旧触发器或旧执行步骤当作当前指令。

# 主台账（唯一执行入口）

最后更新：2026-12-07（北京时间）
适用范围：Mingo-000/ashare-market-scanner 项目及其 GitHub、腾讯云 Runner、数据资产、策略研究和自动化任务。

> **执行要求：每次开始任何操作前，先读取本文件。** 本文件是当前有效规则的唯一总入口；专项文档只补充细节，历史文档只用于追溯。不得因为上下文切换、摘要压缩或文档分散而忽略本文件。

## 1. 最高优先级：不可违反规则

1. **GitHub 原始数据和数据资产永久保留。** 不删除、不清空、不覆盖、不强制重置、不改写其历史。包括 `data` 分支、各代码分支中已有的数据文件、历史输出、回测结果、报告、manifest、提交历史和其他已归档资产。迁移只能复制和校验；云端副本不得反向覆盖 GitHub 原件。
2. **不得擅自清理任何正式资产。** 清理只可针对用户明确授权的、已确认路径的云端临时文件/旧工作区；必须先确认新副本完整、可读、校验通过，并确保目标路径只包含允许清理的临时内容。Runner安装目录、其他任务工作区和未知文件不得碰。
3. **不得擅自改变已确认的策略规则、数据口径、阈值、覆盖率门槛、任务时间、分支职责或执行架构。** 新需求与旧约定冲突时，暂停并指出冲突，等待用户明确决定；以用户最新明确确认的规则为准。
4. **默认使用腾讯云自托管 Runner。** 只有用户明确指定时才使用 GitHub-hosted Runner；节省每月约2,000分钟的GitHub额度。不能把提交工作流配置误称为任务已启动。
5. **任务操作由助手负责推进。** 已具备权限时直接通过GitHub工具操作，不要求用户手动点击Actions或重复执行本可由助手完成的步骤。没有云Shell/SSH能力时必须如实说明，不得假称已操作云。
6. **每次任务启动后立即给出对应链接。** 优先给具体Run链接；Run尚未创建时给Workflow链接，创建后补充Run链接。明确区分“已提交配置、已触发、排队中、运行中、成功、失败”。
7. **任务结果必须有证据。** 代码提交、workflow绿色、邮件被SMTP接受，均不能单独代表数据完整或业务验收完成。按实际文件、日志、报告、覆盖率和校验结果标记状态。
8. **默认北京时间（UTC+8）。** 任务、日期、定时计划、报告均明确时区。
9. **每个程序单一职责。** 采集、校验、特征、策略、回测、优化、报告、存储分层；研究/测试产物与正式数据隔离。优化器不能直接发布正式参数，回测不得擅自修改参数。
10. **不做未经授权的批量操作。** 不擅自恢复暂停的工作流、不删除分支、不重置分支、不合并发布、不改变正式邮件收件链。
11. **main是唯一正式业务代码与业务工作流分支（用户于2026-12-07最新确认，覆盖此前main/refactor分工）。** 所有正式业务代码、配置、依赖、现行文档执行约定、GitHub Actions业务工作流及其代码引用统一以main为准；云端Runner必须解析并记录main实际SHA，从main获取业务代码。不得从refactor/ashare-business-system或其他旧分支检出、导入、下载或执行主要业务代码；任何确需旧分支资源的例外，必须事先向用户二次确认。reports仅作为报告/附件追加归档分支，data仅作为权威原始行情数据分支，二者不承载正式业务代码/工作流。其他开发、测试、临时分支均不得作为正式业务入口或输出目标；其历史代码、数据、报告、manifest和提交历史按永久资产规则保留，未经逐项资产核验和用户明确批准不得删除分支。

## 2. 执行环境与版本规则

- 默认任务运行位置：腾讯云自托管 Runner。
- GitHub作为代码版本来源；云端作为日常运行环境及持久化副本。GitHub原始资产始终保留。
- 每次任务启动时检查指定代码分支的最新commit SHA：
  - SHA一致：直接使用云端已有程序，不重复下载；
  - SHA不同：仅拉取目标程序分支，在临时目录校验后安全替换程序；失败回滚；
  - 不得让程序更新覆盖数据、输出、研究结果或配置资产。
- 依赖清单未变化时不重复安装。
- 每次运行记录程序SHA、数据版本/commit、配置版本、任务日期、Run ID和结果。
- 默认浅克隆（fetch-depth: 1）；只有任务明确需要提交历史时才获取完整历史。
- Runner失败重试最多3次；避免无意义长时间轮询。
- 用户只有iPhone，操作指导必须适合手机；优先助手直接完成，不让用户复制冗长命令。

## 3. 数据资产保护与迁移规则

- GitHub原件是永久保留的原始资产/追溯来源；云端迁移是新增副本，不是搬走或替代GitHub原件。
- 迁移前盘点所有相关分支、目录、文件数、字节数和commit SHA；不得只迁移某一个看起来像数据目录的路径而遗漏其他资产。
- 迁移时按目录/文件逐项复制并进行SHA-256或等价校验；生成迁移manifest，记录源分支SHA、路径、文件数、字节数、校验结果和时间。
- 校验失败、源目录结构不明、文件缺失或目标目录已存在时立即停止，不覆盖、不清理。
- 只有完整迁移并验证成功后，才可按用户已授权范围清理指定的云端临时工作区；清理前后记录路径与清理结果。
- 任何清理流程都必须显式排除GitHub、正式数据目录、正式输出、Runner安装目录和其他工作区。

## 4. A股项目已确认的业务边界

- 四个板块：沪主板、深主板、创业板、科创板。
- 数据完整性门槛为100%；缺失、异常和API错误必须如实报告，不得降低门槛或伪造补齐。
- 权威历史数据位于GitHub `data` 分支；策略/测试/研究默认只读权威数据。任何获准的数据修订也必须留存版本和差异记录。
- 已确认的A/B策略硬条件和参数不得被评分模型、优化器或新实现擅自改变；评分只用于排序，不替代硬条件。
- 研究回测固定代码、数据和参数版本；训练、验证、样本外结果分开；正式参数发布须经过回测、发布门禁和用户批准。
- 测试/研究输出按run_id或experiment_id隔离，明确标注TEST/RESEARCH；默认禁用正式邮件凭据，不写入权威data目录。
- 工作流当前总体暂停/重构边界以最新专项状态为准；不得因为某个新工作流存在就推断其他工作流已恢复。

## 5. 任务状态标记标准

所有台账统一使用以下标签：

- `CONFIRMED_REQUIREMENT`：用户明确确认的要求。
- `IMPLEMENTED`：代码/配置已提交，但尚未证明实际执行成功。
- `TRIGGERED`：GitHub已创建Run。
- `PENDING`：Run已创建但等待Runner/资源。
- `IN_PROGRESS`：有证据显示正在执行。
- `VERIFIED_EXECUTION`：有实际执行、产物和验收证据。
- `REPORTED_NOT_REVERIFIED`：历史对话曾报告，但本轮尚未复核。
- `TODO_OR_BLOCKED`：尚未完成或有明确阻塞。
- `DISCUSSED_NOT_DECIDED`：讨论过但未获批准；不得实施。

禁止将“已提交”“已创建”“已排队”写成“已完成”。

## 6. 当前工作状态（2026-12-06，北京时间）

### 2026-12-06 重构实施
- 股票池实现迁入 `ashare/collectors/preparation/universe.py`，旧路径兼容入口已移除。
- 竞价池快照生成迁入 `ashare/collectors/preparation/auction_pool.py`。
- `fetch_daily_chart_history()`迁入 `ashare/analysis/afternoon_1440.py`。
- 15:30工作流先刷新四板块股票池，成功后才启动四路日线采集；移除分析、报告和邮件步骤。
- 10:00独立定时刷新已取消，保留手动入口。
- 不在云端生成测试文件或测试数据；快速测试仅使用GitHub托管Runner的临时工作目录，执行后由Runner自动回收。

## 6.1 历史状态（2026-12-04，北京时间）

### 云端迁移
- 状态：`PENDING`（最新复核仍为pending）。
- Workflow：Cloud data migration。
- Run：[47315448788](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47315448788)。
- 目标：腾讯云 self-hosted Runner；本次不消耗GitHub-hosted Runner分钟。
- 当前已知：Run已创建，但尚未报告开始执行；不能宣称迁移成功。
- 保护边界：GitHub所有原始数据和数据资产永久保留；迁移仅复制。迁移校验成功前不清理任何旧工作区。现有迁移脚本的目标路径、源资产完整性和旧工作区清理路径仍需核查，不能因workflow成功就跳过验收。

### 主台账治理
- 本文件为新增的唯一总入口。
- `PROJECT_STATUS.md`保留为项目状态详细看板，并指向本文件。
- `DAILY_AUTOMATION_LEDGER.md`继续记录1/2/3日常任务及其专项验收细节。
- `PROJECT_HISTORY.md`保留历史决策，不作为当前执行指令。
- 其他架构、数据、脚本和工作流审计文档作为专项资料保留；不因整合台账而删除。

## 7. 文档职责与阅读顺序

每次继续项目时按以下顺序读取：

1. **本文件 `docs/MASTER_LEDGER.md`**：不可违反规则、总执行纪律、当前关键状态。
2. **`PROJECT_STATUS.md`**：当前项目状态、活动事项和近期证据。
3. **对应专项台账**：例如 `DAILY_AUTOMATION_LEDGER.md`、`DATA_INVENTORY_2026-12-03.md`。
4. **专项审计/方案**：例如 `PROJECT_RESTRUCTURE_PLAN.md`、`REFACTOR_MIGRATION_MAP.md`、`WORKFLOW_INVENTORY.md`、`SCRIPT_INVENTORY.md`、`DATA_SCHEMA_AUDIT.md`。
5. **`PROJECT_HISTORY.md`**：仅在需要追溯决策背景时查阅。

若专项文档与本文件冲突，先停止相关操作并核对用户最新确认；不得自行挑选方便执行的版本。历史文档中已被后续决策取代的内容必须标为历史，不可当作现行命令。

## 8. 每次操作的强制检查清单

开始前：
- [ ] 已读取主台账及相关专项台账。
- [ ] 已确认用户授权范围、目标分支、目标路径和当前SHA。
- [ ] 已检查是否触碰GitHub原始数据/正式数据/历史输出。
- [ ] 已确认Runner类型；默认腾讯云self-hosted。
- [ ] 已确认任务输入、输出、时区、完整性门槛和回滚方案。
- [ ] 如与既有约定冲突，已暂停并向用户说明。

执行中：
- [ ] 提供具体任务链接并准确报告状态。
- [ ] 不把排队当成运行，不把运行成功当成业务验收成功。
- [ ] 不扩大清理、覆盖、迁移或发布范围。

结束后：
- [ ] 记录commit SHA、Run ID、执行结果、文件数/数据量、校验结果和副作用。
- [ ] 更新本文件中的关键状态及对应专项台账。
- [ ] 明确未完成事项和阻塞，不伪造完成状态。

---
本文件只记录稳定规则与关键状态。详细技术过程写入对应专项文档，避免总台账再次膨胀。


## Four-board canonical universe refresh (2026-12-05)

- Canonical current stock pools are stored only in cloud data at `ASHARE_DATA_ROOT/boards/{board}/universe.csv`; board keys: `main_sh`, `main_sz`, `chinext`, `star`; columns: `code,name,board`.
- Cloud refresh script: `refresh_four_board_universe.py`; daily workflow: `.github/workflows/universe-refresh-daily.yml`, scheduled `0 2 * * 1-5` UTC = 10:00 Beijing time. It skips non-trading days and stages/validates all four pools before replacing current files. One-time initializer is manual-only: `.github/workflows/universe-initialize-cloud.yml`.
- Verified initial cloud snapshot, as of 2026-12-04: main_sh 1,633; main_sz 1,420; chinext 1,370; star 607; total 5,030. Run: https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47414649329.
- Canonical path API: `storage_paths.universe_path(board)`. Consumers now read the cloud pool when running in cloud mode; local/GitHub-hosted development resolves to the repository `data/boards/{board}/universe.csv` path. Cloud mode fails closed instead of silently falling back.
- Updated consumers: `fetch_board_history.py` (reads pool and no longer independently regenerates/replaces it), `scan_four_boards_afternoon.py`, `scan_four_boards_daily_close.py`, `scan_star_afternoon.py`, `repair_chinext_history_gaps.py`. Historical replay programs call these readers transitively. Live Eastmoney candidate-only `scanner.py` and one-time legacy `initialize_history.py` remain independent data-source workflows, not consumers of the per-board canonical pool.
- Four-board afternoon scan and daily-close workflows now run on the cloud Runner and retain their existing schedule times; four per-board daily update workflows use the cloud runner bootstrap and canonical pool. Scan/collection results are stored under cloud runtime results, not committed to GitHub.
- Integration branch: `integrate/four-board-universe-to-main`; only selected universe functionality and required cloud execution paths are included. The broad `refactor/cloud-first-storage` branch is not merged.


- **补充更新（2026-12-05）：**创业板历史缺口修复程序现从云端 `data_root()/boards/chinext/universe.csv` 读取股票池，并把修复数据和报告留在云端；其工作流改为手动触发、云端 Runner，不再自动随代码推送执行，也不再写回 GitHub data/main 分支。科创板图表验证改用云端 Runner，最新验证 Run [47417576565](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47417576565) 成功。迁移期间由旧工作流触发的失败运行不代表新工作流失败；新工作流尚未执行实际修复任务。


- **定时2策略版本保护补充（2026-12-05）：**台账指定的14:40评分版扫描脚本不是main旧版。已从历史提交 `1f5a1ea6316a3e779e16a25631cf78e2e8a17961` 恢复独立策略代码分支 `task/afternoon-1440-strategy`（脚本原始blob `a2225cb8f22141ef757bb2d0d006bcaae0120aab`），保留14:40窗口、A/B资格逻辑及100分排序评分；仅增加 `storage_paths.universe_path` / `data_root` 读取和云端结果目录。main的定时2 workflow通过 `_cloud-code-bootstrap.yml` 的 `code_ref` 精确获取该分支最新SHA执行，不再误跑main上的旧扫描脚本。原引用 `test/star-60session-100pct` 已不在GitHub分支列表，因此不再依赖这个失效引用。


## 8. 最高层项目架构基线（用户确认，2026-12-05）

状态：`CONFIRMED_REQUIREMENT`。本节是项目最高层架构约束；专项架构文档、模块设计、代码迁移和工作流编排均须遵循。若与旧方案的模块粒度描述冲突，以本节及用户本次确认的“按业务功能拆分、公共技术能力复用”为准。

### 8.1 系统顶层业务模块

1. **数据采集模块**：按数据业务类型组织日线、5分钟、集合竞价、股票池、行业/概念及资金流等采集功能。
2. **数据分析模块**：负责数据读取、指标计算、特征提取、市场环境与板块分析；不负责采集或策略交易决策。
3. **量化策略模块**：负责策略硬条件、候选筛选、评分与排序；不重复实现行情采集。
4. **回测与模型优化模块**：负责独立回测、参数搜索、样本外验证和风险评估；优化器只生成候选参数，不直接发布正式参数。
5. **报告与通知模块**：报告内容/图表/CSV生成与正式邮件通知职责分开；测试和研究不使用正式通知链。
6. **运行编排模块**：只编排上述模块的调用顺序和运行参数，不复制业务逻辑。

### 8.2 采集模块内部原则（重要）

- 日线采集、5分钟采集、竞价采集、行业/概念采集等，按“数据业务类型”形成完整采集模块。
- 每个采集模块内部完整执行：**数据获取 → 字段/格式标准化 → 数据校验 → 数据存储/归档**。例如日线采集模块本身就包含日线获取、日线校验和日线存储；这三步不要求拆成三个独立业务模块或独立工作流。
- 公共技术能力（数据源连接、schema工具、校验函数、路径/存储接口、manifest工具）可抽成共享库供多个采集模块调用，但调用者仍是完整的业务采集模块。
- 不为追求“模块化”而把一个完整业务流程拆成许多互相依赖的零散程序；也不把四个板块复制成四套采集引擎，板块差异优先通过配置/参数表达。

### 8.3 代码组织和复用准则

- **按业务功能划分模块，按技术能力复用。** 逻辑职责清楚不等于每个步骤都必须成为独立包、程序或工作流。
- 优先采用同一Python项目、同一云端运行环境内的模块化架构；不引入没有实际需要的微服务、独立服务部署或复杂消息系统。
- 模块边界以可独立理解、测试、复用和替换为准；小型且强耦合的步骤可以留在同一业务模块内部。
- 数据采集与分析/策略分离；策略与回测共用经过验证的策略规则接口，避免回测和正式分析出现两套规则。
- 运行数据、正式数据、测试结果、研究实验和诊断结果按既有路径及run_id/experiment_id隔离；GitHub只保留代码、配置、必要文档和版本管理内容，云端保存运行数据与结果。GitHub原始数据资产仍永久保留，不因云端优先而删除或改写。

### 8.4 顶层数据分析与量化研究流程

数据源 → 对应业务采集模块（获取/标准化/校验/存储）→ 数据分析与特征 → 量化策略（硬条件/评分/排序）→ 独立回测 → 动态优化候选 → 样本外验证与发布门禁 → 报告/通知。

此流程是逻辑关系，不要求每个箭头都创建单独workflow；工作流按实际运行场景组合调用即可。所有现有策略规则、数据口径、时间窗口、覆盖率门槛和正式任务状态保持原样，重构不得顺带更改。

### 8.5 实施授权与保护边界

- **用户已授权：**按上述最高层架构继续拆分和重组代码，先在 `refactor/quant-research-architecture` 分支分阶段实施、测试和验收，再通过PR进入main。
- 不把历史 `refactor` 分支整体合并；不直接覆盖main；不将本分支作为第二套长期生产系统。
- `data` 分支、GitHub原始数据、历史CSV/报告/manifest、云端正式数据与既有Runner资产永久保留；本次架构重组不迁移、不覆盖、不删除这些资产。
- 不擅自恢复或触发已暂停的业务工作流；不启动行情采集、扫描、回测、优化或正式邮件来验证架构。验证优先使用静态检查、单元测试和隔离的合成样本。
- 每阶段保留兼容入口，先核对旧程序/工作流调用，再迁移调用方；只有替代路径通过回归验证后，才提出旧入口归档方案。归档/删除历史资产仍须遵守主台账保护规则。
- 当前已完成的第一阶段范围、PR状态及下一阶段记录见 `docs/ARCHITECTURE_TARGET.md` 和本分支PR #16；本节不表示整套系统已经重构完成。


### 8.6 当前重构实施进度（2026-12-05，北京时间）

- `IMPLEMENTED`: 第一阶段包骨架已建立，存储路径与四板块股票池刷新入口迁入 `ashare.storage` / `ashare.universe`，根目录保留兼容入口。
- `IMPLEMENTED`: 日线采集业务模块首个迁移完成：原 `fetch_board_history.py` 的获取、数据质量检查、日线文件归档及报告逻辑整体迁入 `ashare/collectors/daily.py`；根目录 `fetch_board_history.py` 变为兼容CLI入口。此步为结构迁移，不改变采集参数、数据规则或存储行为。
- `VERIFIED_EXECUTION`: PR基础验证Run [47454554472](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47454554472) 成功；Python compileall 与当前单元测试均通过。验证只执行代码编译和本地单测，没有调用行情数据源、写入正式数据、运行选股/回测/优化或发送邮件。
- 当前PR：[Draft PR #16](https://github.com/Mingo-000/ashare-market-scanner/pull/16)，目标 `main`，仍为Draft，未合并。
- 下一步：逐项审查并迁移行业/概念数据采集、竞价采集和其他数据采集入口；先核对各脚本数据契约、读写路径、工作流调用和跨模块依赖，再按业务类型迁入完整采集模块。公共provider/schema/校验/存储能力只在确有多模块复用时抽取。
- 保护边界：不触发业务工作流；不改动 `data` 分支、历史CSV、云端数据或正式Runner资产；不修改已确认策略规则、数据口径和任务时间。


- `IMPLEMENTED`（第二阶段续）：将完整的开盘集合竞价采集流程迁入 `ashare/collectors/auction.py`，保留根目录 `collect_daily_auction.py` 兼容CLI。保留原来的 prior-day limit-up 股票池构造、09:15–09:25 时间过滤、09:26补充行、3次请求重试、限流停止、同日数据合并、CSV与JSON报告及部分采集失败门禁；仅将默认数据根目录接入统一 `data_root()`，显式 `DATA_ROOT` 环境变量仍优先，便于兼容现有调用。
- `SAFETY`: 本次只迁移竞价代码和兼容入口；未修改竞价 workflow，不运行竞价采集，不写入任何正式数据。该旧 workflow 当前仍有 GitHub data 分支写入行为，后续必须在运行编排/数据治理阶段单独审查，不能因代码迁移自动视为符合云端优先原则。


## 8.7 旧版程序独立封存规则（用户确认，2026-12-05）

状态：`CONFIRMED_REQUIREMENT`。旧版程序在完成新架构迁移并验证后，集中封存到独立GitHub仓库；不长期与新程序混放在主项目中。

- 目标仓库建议名：`ashare-market-scanner-legacy`；创建时保留完整旧代码目录结构、工作流、配置、依赖说明和可追溯Git历史。
- 归档仓库以只读/封存为目标，仅用于追溯、审计和必要恢复，不作为日常生产代码来源。
- 迁移顺序：先盘点旧代码、入口、依赖、工作流调用和数据读写；新模块完成迁移与验证；迁移调用方并做回归核对；最后复制旧程序及历史到独立仓库并验证归档完整性；确认后才从新主项目移除已替代的旧程序文件。
- 归档前不得删除或改写原始代码、分支、提交历史、工作流、数据文件、历史CSV、报告、manifest或云端资产。归档是复制，不是搬走。
- 不把旧数据资产批量复制进legacy代码仓库；数据仍按数据资产规则永久保留于原位置。若旧代码仓库中原本混有数据，必须保留原件并单独清点，不得擅自过滤或删除。
- 旧入口兼容壳仅在新调用链通过验证后才可移除；所有旧程序完成替代前，不能提前清空根目录或批量搬走。
- 新主项目最终只保留当前架构程序、必要配置、文档、测试和仍在使用的工作流；历史代码统一在legacy仓库追溯。
- 创建legacy仓库、复制历史、切换归档状态和移除主项目旧文件均须分阶段执行并留下记录；不得合并PR或删除原分支来代替归档验收。


## 8.8 下一批采集模块迁移前审计（2026-12-05）

状态：`IMPLEMENTED`（审计记录）；代码迁移仍为 `TODO_OR_BLOCKED`，不得把审计完成等同于模块迁移完成。

### 脚本业务边界
- `collect_market_context_history.py` 当前混合两类业务：BaoStock四板块历史日线缺口回补，以及Eastmoney行业/概念日线、供应商计算资金流、当前成分股快照采集。前者与现有日线采集模块有业务重叠；后者应形成独立的完整市场上下文采集模块。迁移前需确定日线历史回补如何并入日线采集业务，不能把整份脚本直接塞进市场上下文模块。
- 市场上下文模块应保留行业/概念分类、历史K线、供应商计算资金流和当前成分股快照的不同数据契约；当前成分股快照不得伪装为历史时点成分，资金流必须保留“供应商估算、非交易所确认”的方法说明。
- `audit_market_context_sources.py` 是只读数据源可行性诊断，不是正式采集模块，应归入 diagnostics。
- `fetch_intraday_snapshot.py` 是盘中时点行情快照，不是5分钟K线，不得混同或改名为5分钟采集。
- `diagnose_star_5min_and_collect_baostock.py` 同时包含5分钟数据采集和来源时间戳对照诊断；迁移时应按业务边界拆分为完整5分钟采集模块与独立诊断模块，且不改变时间戳判定口径。

### 现有工作流风险（调用迁移前必须处理）
- `.github/workflows/market-context-history-backfill.yml` 有 main push 路径触发，运行GitHub-hosted Runner，回补日线/板块/资金流后写回 `test/star-60session-100pct`；不可因修改根目录脚本或合并PR意外触发历史回补，也不符合当前云端优先的数据运行边界。
- `.github/workflows/market-context-source-audit.yml` 有 main push 路径触发，运行只读诊断并上传artifact；它属于诊断工作流，需在编排阶段单独治理。
- `.github/workflows/star-5min-baostock-daily.yml` 有脚本/工作流 push 触发，使用GitHub-hosted Runner，将5分钟CSV推回main并发送正式邮件；本次不触发、不启用、不更改其正式通知链，迁移前必须设计安全的云端执行与数据存储替代路径。
- 当前工作流目录未发现 `fetch_intraday_snapshot.py` 对应的专用工作流；其调用方仍需在代码级调用审计中核实。
- 上述脚本和工作流先保持原样。未完成新模块、调用图和数据路径方案前，不修改根脚本入口，避免触发既有push工作流。

### 下一执行顺序
1. 先实现并验证独立的 `market_context` 采集模块（不调用真实数据源进行架构验证）。
2. 明确日线历史回补与现有 `daily` 模块的关系，避免双重实现和口径漂移。
3. 再拆分5分钟采集与诊断、盘中快照和只读源诊断。
4. 最后迁移工作流调用方；保留原触发状态，除非另有明确审批，不擅自启动业务工作流。


- `IMPLEMENTED`（市场上下文采集模块首版，待CI验证）：新增 `ashare/collectors/market_context.py`，承接Eastmoney行业/概念分类、历史板块日线、供应商计算资金流及当前成分股快照的完整采集/标准化/校验/存储流程。股票日线历史回补不放入该模块，避免与 `ashare.collectors.daily` 重复。
- 新模块通过注入式 `fetch_json`、sleep和独立路径支持隔离测试；默认数据落点为统一 `data_root()/market_context/eastmoney_sectors`，诊断报告按运行ID写入 `diagnostics_root()`，不在import时创建数据目录、不调用真实数据源。
- 新增 `tests/unit/test_market_context.py`，覆盖URL契约、板块K线/资金流标准化、当前成分股非历史标记和采集器依赖注入。此阶段只建立新业务模块和测试；旧混合脚本及其push触发工作流尚未切换，仍保持原样，避免意外历史回补及旧分支写入。不得将本项标记为生产采集已迁移或已验收。


## 8.9 日线采集模块导入边界修正与CI状态（2026-12-05）

- `IMPLEMENTED`：检查发现 `ashare/collectors/daily.py` 在模块导入阶段就强制校验 `BOARD`，并提前调用 `results_root()` 创建运行目录。这使日线采集器无法在未配置运行参数时被其他模块安全导入。
- 已将 `BOARD` 合法性检查移入 `main()`，将报告目录创建延后至 `write_report()`；只调整模块初始化时机，不改变采集业务、字段、阈值、重试、数据路径或报告内容。新增 `tests/unit/test_daily_collector_import.py` 检查未设置 `BOARD` 时模块可导入。原有测试用例及其日期边界条件保持不变。
- `TODO_OR_BLOCKED`：PR验证Run [47457298855](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47457298855) 最终失败，但日志证实失败发生在 `actions/checkout@v4` 拉取GitHub代码阶段：连接GitHub 443超时/TLS连接中断；Python setup、compileall和单元测试均被跳过。这是Runner到GitHub的网络/传输问题，不是代码测试失败，也不能标记为代码验证通过。
- 后续提交会触发新的PR验证；仅执行编译和单元测试，不触发任何行情采集、扫描、回测、优化或正式通知。

- 补充：`main(board_name=None)` 支持由运行编排方直接传入板块；未传入时仍读取原有 `BOARD` 环境变量，兼容旧CLI和现有工作流。

- 当前重构分支最新PR验证Run [47458868807](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47458868807)，head `41506fc7e05ee08d984e2ec2570c1165b299c9c2`，状态 `VERIFIED_EXECUTION`（成功）；Checkout、Python 3.11环境、compileall及完整unittest均通过。仅执行编译和单元测试，不执行正式业务任务。


## 8.10 盘中时点快照采集迁移（2026-12-05）

- IMPLEMENTED：将原 fetch_intraday_snapshot.py 完整业务逻辑迁入 ashare/collectors/intraday_snapshot.py，根目录保留同名兼容CLI。
- 保留Eastmoney接口、四板块查询参数、原始字段映射、分页总量一致性检查、3次请求重试、ST/退市名称过滤、无报价/停牌状态标记、快照标签校验和CSV列定义；不将其解释为5分钟K线或策略扫描。
- 仅将数据输出根目录改为 data_root()/boards/{board}/intraday，报告改为 results_root("intraday-snapshot") 的run隔离目录；板块和快照标签在 main() 执行时校验，模块可在未配置 BOARD 时导入。
- 新增离线单元测试覆盖数字标准化、无板块导入、非法板块和非法快照标签拒绝；不访问Eastmoney，不写入数据。
- 代码搜索未发现该脚本的其他代码调用，历史审计也未发现专用工作流；根目录CLI兼容入口继续保留。此项仍需CI验证，未运行真实快照采集。
- SAFETY：5分钟采集/诊断脚本、只读数据源审计脚本及其既有工作流保持不变；尤其不修改有push触发和正式邮件副作用的STAR 5分钟工作流。


- 盘中时点快照模块已迁入 `ashare/collectors/intraday_snapshot.py`，根脚本保留兼容CLI；原Eastmoney字段、分页、重试、ST过滤、快照标签和状态判断保持不变，数据根目录统一接入 `data_root()`，报告使用run隔离 `results_root()`。新增离线测试。首次CI发现测试错误地假设Runner没有BOARD环境变量，已将测试改为显式清空该变量后重新导入模块；业务代码编译通过，复验Run [47459213845](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47459213845) 已成功：Checkout、Python环境、compileall和完整单元测试均通过。


## 8.11 Python运行环境评估（2026-12-05）

- 评估结论：当前正式云端任务继续使用 CPython 3.11（GitHub Actions `setup-python` 的 `python-version: "3.11"`）；不升级云端系统Python，不将正式任务直接切到最新主版本。
- 理由：当前项目仍在迁移旧业务代码，BaoStock是核心依赖，其PyPI classifiers仅标注Python 3.6/3.9；通用wheel不代表已验证Python 3.15的完整兼容性。Python 3.11仍在安全维护期，3.11小版本补丁可由 `setup-python` 的3.11选择器更新。
- 后续兼容性路线：在不执行真实采集、回测、报告或生产写入的隔离环境中，依次验证3.12、3.13、3.14；3.15暂不作为生产版本。完整依赖导入和离线测试通过并记录后，再评估生产升级。
- 云Runner日志中的“requested version not found in local cache”应先区分Actions工具缓存缺少对应解释器与系统Python版本问题；不可据此直接升级系统Python。系统Python变更可能影响Runner及其他系统工具。
- 新增 `docs/RUNTIME_ENVIRONMENT.md` 记录正式基线、升级路径和依赖管理原则。当前已检查的架构验证、云端日线、收盘扫描、竞价工作流均选择Python 3.11；尚未完成全部历史工作流的版本盘点，后续随工作流迁移统一核对。


## 8.12 历史股票日线回补代码迁移（2026-12-05）

- IMPLEMENTED：从旧 `collect_market_context_history.py` 的 `collect_stock_history()` 搬迁完整历史股票日线回补逻辑至 `ashare/collectors/daily_backfill.py`。保留逐交易日历史股票池查询、四板块分类、ST/退市过滤、BaoStock逐股日线请求、3次请求尝试、停牌成交量金额归零、字段与有效性检查、完整覆盖才落盘、已有日期文件不覆盖、进度和完整性报告。
- 只调整存储根目录为统一 `data_root()/boards/{board}/daily`，交易日历由调用方传入；BaoStock延迟到真正执行时导入，模块本身可离线导入。
- 新增离线测试验证四板块代码分类和非法代码拒绝。没有调用BaoStock、没有采集数据、没有写入云端数据。
- 尚未接入新的历史回补任务入口，也未替换旧混合脚本/工作流；待与 `market_context` 编排后再迁移旧入口，避免在同一阶段改变生产调用链。

- 验证Run [47459865942](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47459865942) 已成功：Python运行信息、compileall和27项单元测试全部通过。日志明确显示两台云Runner分别使用CPython 3.11.18，解释器位于各自Runner的 `_work/_tool/Python/3.11.18/x64/bin/python`，pip为26.3；这是Actions工具缓存环境，不是系统Python升级。验证工作流新增Python版本、解释器路径和pip版本输出，后续可直接查看环境。
- 历史回补测试最初误把 `sz.301001` 当作非法代码；该代码属于创业板30开头代码段，测试已修正为接受301代码并用真正格式错误的代码做拒绝验证。业务分类规则未改变。


## 8.13 历史数据回补任务编排迁移（2026-12-05）

- IMPLEMENTED：新增共享BaoStock交易日历适配器 `ashare/providers/baostock.py`，由调用方传入起止日期，登录后读取交易日并确保退出；不在模块导入时连接BaoStock。
- IMPLEMENTED：新增 `ashare/orchestration/historical_backfill.py`，将旧混合脚本的执行顺序组织为“获取权威交易日历 → 历史股票日线回补 → Eastmoney行业/概念、板块K线、供应商资金流和当前成分股快照”。业务逻辑仍分别由 `daily_backfill` 与 `market_context` 负责，编排层只负责顺序、总报告和最终PASS/PARTIAL/FAILED判定。
- 保留旧任务默认日期（START_DATE=2026-06-01、END_DATE=2026-12-01），允许环境变量覆盖；报告写入run隔离的diagnostics目录。交易日历为空时立即失败，不执行后续数据写入。
- 新增离线测试覆盖交易日筛选、BaoStock退出、日历失败短路、模块执行顺序、总报告保存和PARTIAL门禁。未访问真实BaoStock/Eastmoney，未运行真实历史回补，未写入任何正式数据。
- PR验证Run [47460215110](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47460215110) 成功：CPython 3.11.18、pip 26.3、compileall通过，32项单元测试全部通过。
- 当前仅形成可调用的编排入口 `python -m ashare.orchestration.historical_backfill`；尚未接入或修改任何生产工作流。旧 `collect_market_context_history.py` 和对应push触发工作流保持原样，避免触发实际历史采集及旧测试分支写入。


## 8.14 5分钟采集与数据源审计调用链复核（2026-12-05）

- 旧 `diagnose_star_5min_and_collect_baostock.py` 是复合程序：先按最近30天BaoStock交易日历选取严格已完成的最近交易日，再读取科创板当前股票池，使用Tencent原生5分钟接口做时间戳对照，同时通过BaoStock逐股采集全日5分钟数据，最终写入CSV和对照JSON。
- 该脚本直接导入 `scan_star_afternoon.py` 的Tencent URL/headers/timeout，形成采集程序对策略扫描脚本的反向依赖；迁移时应把Tencent连接参数移至共享provider，不应让采集模块依赖策略脚本。
- 旧脚本在导入时创建本地output/data目录；数据CSV以日期命名并直接覆盖已有文件，无数据时还会删除已有CSV。这与已确认的云端数据永久保留、不得覆盖/删除原始数据规则冲突。新模块必须采用云端data_root并拒绝覆盖/删除已有数据，必要时另存版本化文件；不复制该破坏性行为。
- 当前仅采集STAR板块，股票池来自 data/boards/star/universe.csv，校验至少400只；不得擅自扩展到其他板块，需保持该既有范围。
- 旧 `audit_market_context_sources.py` 是只读可行性诊断，访问Eastmoney行业/概念列表、当前成分股、板块历史和指数历史；默认日期为AUDIT_START_DATE=20260901、AUDIT_END_DATE=20261201；只写诊断JSON，不写市场数据。
- 工作流风险保持：STAR 5分钟工作流在GitHub-hosted Runner执行，push可触发，写回main并发送QQ正式邮件；市场上下文审计工作流在main相关文件push时执行外网只读请求并上传artifact。两者均未修改、未触发。
- 本轮仅完成代码/工作流调用链审查；5分钟采集、Tencent时间戳对照和只读来源审计尚未迁移。后续按“BaoStock采集模块 + 独立Tencent来源诊断模块 + 只读市场上下文审计模块”拆分，保留原入口和工作流直到调用迁移验收。


## 8.15 只读市场上下文数据源审计迁移（2026-12-05）

- IMPLEMENTED（等待当前head CI）：旧 `audit_market_context_sources.py` 的Eastmoney行业/概念列表、当前成分股、板块历史及指数历史端点可行性检查迁入 `ashare/diagnostics/market_context_sources.py`。
- 保留AUDIT_START_DATE/AUDIT_END_DATE默认值、URL参数、检查项目、解析字段、关键端点PASS判定、失败项记录及只读属性；通过注入式fetch_json支持离线测试，不在import时访问网络或创建目录。
- 新报告进入run隔离的diagnostics目录；旧根脚本及只读审计工作流未修改，尚未切换调用入口。
- 新增离线测试覆盖URL参数、数据解析、注入传输、全成功判定和空行业列表失败判定。此前首轮测试失败是测试错误地将URL中的字面加号按表单规则解码为空格；已修正测试为检查原始URL查询串，不改原URL构造行为。
- 5分钟采集程序复核发现其还会覆盖或删除同日期CSV，违反原始数据永久保留规则；新迁移版本必须拒绝覆盖/删除，并把Tencent对照诊断与BaoStock正式采集分开。旧工作流和旧程序保持不变。

- 当前分支最新验证Run [47460869561](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47460869561) 成功：CPython 3.11.18、pip 26.3，compileall通过，37项单元测试全部通过。此前Run [47460651481](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47460651481) 的唯一失败为测试对URL字面加号的错误解码预期，已修正测试且未改业务URL行为。


## 8.16 STAR全日5分钟采集与Tencent时间戳诊断拆分（2026-12-05）

- IMPLEMENTED：旧复合脚本中的BaoStock全日5分钟采集迁入 `ashare/collectors/five_minute.py`；保留最近30天交易日历中严格早于当前北京日期的最近已完成交易日、STAR股票池读取与至少400只校验、688/689代码过滤、原BaoStock字段、frequency=5、adjustflag=3、3次查询尝试、逐股错误/重试统计、48根K线完整性判定和原CSV列定义。
- 新采集器使用统一 `data_root()/boards/star/intraday`，报告写入run隔离diagnostics目录。已存在同日期CSV时直接标记 `EXISTING_DATA_PRESERVED_NOT_OVERWRITTEN` 并跳过采集；新文件采用独占创建，不覆盖、不删除任何已有文件。无数据时不会删除旧CSV。这是对照主台账永久保留数据规则的必要安全修正。
- 新增 `ashare/providers/tencent.py` 统一Tencent endpoint/header/timeout；旧脚本对 `scan_star_afternoon.py` 的反向依赖已在新模块设计中解除。
- Tencent原生5分钟抓取和原时间戳/加5分钟对照逻辑独立迁入 `ashare/diagnostics/five_minute_source_comparison.py`，保留四种时间格式、仅筛目标交易日、原标签与+5分钟两种匹配、收盘价匹配和逐股诊断字段；不参与BaoStock正式数据CSV写入。
- 新增采集器及Tencent诊断离线测试。最新head验证Run [47461405721](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47461405721) 成功：CPython 3.11.18、pip 26.3、compileall通过，44项单元测试全部通过。
- 当前新模块尚未连接工作流；旧根脚本及STAR正式邮件工作流保持不变，未运行真实BaoStock/Tencent请求，未写入云端数据。
- MAIN分支操作说明：创建Tencent provider时曾因漏传branch参数短暂在main新增同名文件，发现后立即通过下一提交删除；已再次核实该文件在main不存在、仅存在于refactor分支。main当前文件树已恢复原状，未改动其他文件/数据，相关push路径也未触发旧采集或邮件工作流。该操作在main历史中留下新增与删除两条提交，没有重写历史。

- 进一步强化5分钟数据完整性门禁：只有所有STAR股票均至少48根且无查询错误时，才写入正式日期CSV；部分数据仅保存到当前run隔离的diagnostics目录，标记为PARTIAL，不进入正式日线数据目录。已有日期CSV会先检查每只股票是否达到48根，再标记为EXISTING_DATA_PRESERVED_FULL或EXISTING_DATA_PRESERVED_INCOMPLETE；无论哪种情况都不覆盖、不删除。
- 新增 `ashare/orchestration/star_five_minute.py`，负责读取采集结果、调用独立Tencent对照诊断、汇总兼容旧报告字段并写入run隔离报告。BaoStock采集与Tencent时间戳比较不再混在同一个业务模块中。
- 最终当前head Run [47461939336](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47461939336) 成功：CPython 3.11.18、pip 26.3、compileall通过，47项单元测试全部通过。Run [47461879817](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47461879817) 的两项失败均来自测试断言仍按旧的“部分CSV写入正式目录/不验证旧文件”行为预期；已更新测试以匹配主台账要求，后续Run通过。

## 8.17 正式日常任务与历史回补边界（用户确认，2026-12-05）

状态：`CONFIRMED_REQUIREMENT`。本节用于纠正此前架构审计中将测试性5分钟采集列入正式采集模块的描述；日常生产任务以用户本次确认的任务边界为准。

- 正式日常自动化以**定时任务1、定时任务2、定时任务3**为主。三项任务各自既定职责和参数保持不变；本次只明确日常任务体系的边界，不重新定义任务1、2的具体业务。
- **四板块日常日线采集由定时任务3统一负责**。不得另建重复的四板块日常日线定时采集链路，也不得把历史回补任务当作日常日线更新来源。
- **四板块历史日线回补为主动触发任务**：只有用户明确主动触发时才运行，不属于每日定时任务，不得设置为自动日常计划或因代码push自动执行。
- 科创板全日5分钟采集及其Tencent时间戳对照仅为测试用途，用户已明确表示完全弃用。不得将其纳入正式生产模块、正式任务清单、日常数据链路或新架构验收范围；既有旧代码/工作流在归档治理完成前暂时保留，不因本次确认而擅自删除、触发或恢复。
- 后续重构应优先围绕定时任务1/2/3的真实调用链及正式数据业务展开；历史回补只保留为按需手动入口。工作流触发方式、运行时刻、参数和副作用必须以对应专项台账为准，不得仅凭“定时任务”称谓推断或修改。



## 8.18 日常任务边界与分析模块现状（用户确认/静态审计，2026-12-05）

状态：CONFIRMED_REQUIREMENT + IMPLEMENTED（仅文档同步）。本节与8.17共同构成当前有效任务边界。

- 正式日常自动化以定时任务1/2/3为主；任务3统一承担四板块日常日线采集。四板块历史日线回补仅由用户主动触发，不得设为日常schedule或push自动执行。
- 10:00四板块股票池刷新属于支持性维护任务，不是第四项策略任务；不得把股票池刷新误称为四板块日线采集。
- 科创板全日5分钟采集及Tencent时间戳对照是已弃用的测试功能；不纳入生产架构/验收。此规则不影响14:40正式任务自身所需的14:35—14:40目标bar数据契约，也不自动弃用盘中时点快照。
- 分析模块第一轮静态审计见 docs/ANALYSIS_MODULE_AUDIT.md。当前重构分支尚未建立 ashare/features/ 和 ashare/strategies/；旧扫描/回测/优化脚本仍混合指标、策略判断、评分和报告职责。
- 后续分析模块必须按“features计算事实、strategies执行规则、reporting呈现结果、backtest固定版本验证、optimization仅生成候选参数”分层；同一套features/strategies接口供扫描和回测复用。
- 任何公式迁移必须先登记窗口、单位、截止时点、缺失处理，并以固定样本逐字段回归；不得借模块重构改变A/B硬条件、策略参数、任务时间、数据口径或评分规则。
- 本轮只读代码和文档，没有运行采集/扫描/回测/优化/邮件，没有改动正式数据和工作流。


## 8.19 特征公式登记与第一批纯特征迁移（2026-12-05）

- 已新增 `docs/FEATURE_FORMULA_REGISTRY.md`，登记K线、MA5、乖离率、量比、昨量收缩、区间幅度、日收益等原子公式，以及14:40、15:30、历史回放、参数优化之间的不同口径。
- 已新增纯函数包 `ashare/features/`：`daily_price.py` 与 `volume.py`。目前仅迁移无策略语义的价格/K线/成交量基础特征；不读文件、不联网、不取系统时间、不筛选候选、不评分、不发报告。
- 已新增 `tests/unit/test_daily_features.py`，覆盖固定合成样本P1/P2/V1/V2/R1及异常输入。
- 当前新增代码尚未接入任何旧扫描、回测或优化入口；未宣称测试已在GitHub Runner执行。需要在隔离环境完成语法/单测执行后，才可认定代码验证通过。
- A/B策略判断、14:40盘中量单位换算、15:30涨停交集、市场广度、行业概念强度均未迁移；必须按公式登记表各自独立推进。
- 此次仍不改workflow、不触发生产任务、不修改data分支或云端数据，不删除/替换旧程序。

## 9. 2026-12-05 分析特征迁移进度补充

- CONFIRMED_REQUIREMENT：按业务功能划分模块、按技术能力复用；本阶段只迁移纯计算特征，不接入正式任务。
- IMPLEMENTED：新增 ashare/features/market_breadth.py，复现 optimize_daily_v3.py 的上涨广度、收益上中位数/均值、量比均值、旧成交额变化口径、五日趋势和市场收益汇总。
- IMPLEMENTED：新增 tests/unit/test_market_breadth_features.py 固定样本测试；公式补充登记于 docs/FEATURE_FORMULA_REGISTRY.md。
- TODO_OR_BLOCKED：本轮未执行测试；不得标记通过。此前11项日线/成交量测试同样仍待隔离执行。
- 旧成交额变化算法覆盖集合不一致问题只做兼容登记，不修正、不改变优化器。
- 新特征仍未连接扫描、回测、优化、工作流；没有运行任何真实行情任务或正式邮件。


## 8.20 纯特征首轮隔离验证与测试修正（2026-12-05）

- VERIFIED_EXECUTION：PR验证Run [47468687873](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47468687873) 已在CPython 3.11.18完成checkout、compileall，并执行66项单元测试；其中65项通过、1项失败。失败定位为测试断言期望值错误，不是特征实现错误。
- 失败用例输入收益[-1, 0, 2, 4]，按旧优化器“严格大于0计上涨”的公式，正收益为2只/4只，上涨广度应为50%，原测试误写25%。已将测试期望修正为50%，代码公式保持不变。
- 修正提交：93b593699c0a5fb88dd29856dac528a82edb257c。等待该提交触发的PR验证完成；在复验成功前，整批特征仍不得标记为全部验证通过。
- 本次验证仅运行编译和离线单测；未运行行情采集、扫描、回测、优化、生产邮件或任何正式任务；未修改main、data分支、云端数据或工作流。
- 后续：先确认修正后完整单测通过，再进行A/B策略纯函数的旧公式对照与迁移；不提前接入扫描/回测/优化入口。


## 8.21 纯特征首轮隔离验证通过（2026-12-05）

- VERIFIED_EXECUTION：修正提交后的PR验证Run [47469002037](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47469002037) 成功；CPython 3.11.18，compileall通过，66项单元测试全部通过。
- 上一轮唯一失败已确认为测试期望值错误：严格正收益上涨广度的正确结果为50%；修正只涉及测试断言，生产/特征计算代码未改。
- 日线价格、成交量及市场横截面features目前通过离线单测；仍未接入扫描、回测、优化或正式工作流，不能据此认定策略结果已经回归。
- 下一阶段进入A/B形态纯策略函数迁移：先固定五日窗口输入契约和原公式，再以合成样本验证；不改变A/B阈值、基础过滤、评分、任务和生产入口。
- SAFETY：未运行真实行情采集、扫描、回测、优化或邮件；未修改main/data分支、云端数据及正式工作流。


## 8.22 A/B五日形态纯策略函数迁移（2026-12-05）

- IMPLEMENTED：新增 ashare/strategies/patterns.py::evaluate_ab_patterns，按五个已完成交易日计算A/B原始形态标签；窗口必须恰好5日，阈值由调用方显式传入。
- 公式保持旧代码语义：A=第5日收盘低于第1日收盘且最近2日均量低于前3日均量、信号收盘位置达到A阈值；B=前5日区间幅度达标、同一缩量条件成立、信号价格不低于前5日收盘均值且收盘位置达到B阈值。A/B允许同时成立。
- 纯策略函数不应用基础过滤、涨停规则、评分、候选数、板块/市场过滤或报告逻辑；14:40、15:30、replay、optimizer的调用方仍需保留各自独立行为。旧入口尚未切换。
- 新增 tests/unit/test_ab_patterns.py，覆盖AB双通过、A非连续下跌语义、阈值边界、B价格/区间条件、五日窗口及异常输入。测试等待PR验证执行。
- 复用 ashare/features.daily_price.prior_range_pct 计算前五日区间事实。有效行情输入均价为正，与旧实现max(mean_close,0.01)在正常数据范围一致；无效非正价格窗口由features拒绝。
- 不改14:40/15:30/replay/optimizer阈值，不改评分、数据、工作流或任务；未运行真实行情和生产任务。


## 8.23 A/B五日形态纯策略函数隔离验证通过（2026-12-05）

- VERIFIED_EXECUTION：PR验证Run [47469447747](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47469447747) 成功；CPython 3.11.18，compileall通过，74项单元测试全部通过（包含新增8项A/B测试）。
- A/B纯函数当前仅在重构分支存在，未替换14:40、15:30、replay或optimizer中的旧实现；各路径基础过滤、涨停处理、评分和候选排序完全未动。
- 下一步先补充A/B旧公式与新函数的多组固定样本等价测试，再设计各业务路径的薄适配器；未经逐字段对照不得切换旧调用入口。
- SAFETY：没有运行真实行情、策略扫描、回测、参数优化、邮件或正式任务；没有修改main/data分支、云端数据和正式workflow。


## 8.22 A/B纯策略函数首批迁移（2026-12-05）

- 已新增 `ashare/strategies/patterns.py`：输入信号日前5个完整交易日的收盘价/成交量/最高价/最低价，以及信号时点价格、收盘位置和阈值；输出A/B原始形态标签及中间事实。
- 公式按旧代码核对：A=第5日收盘低于第1日收盘且最近2日均量低于此前3日均量，再满足A收盘位置阈值；B=前5日区间幅度不超过阈值、同一缩量条件、信号价不低于前5日收盘均值、且满足B收盘位置阈值。A/B允许同时成立。
- 纯函数不执行各任务基础过滤、涨停交集、评分、市场/板块过滤、候选排序或报告；调用方须自行应用各路径原有规则。14:40信号bar与15:30/replay/optimizer完整日线的时点差异仍由调用方提供输入，禁止混用。
- 已新增8项基础合成测试，并追加2项共享区间特征验证；当前测试文件最新提交为 `1607045c7b1d1714ae11ac50a1e78ed807c27fdf`。此前A/B初始测试提交 `4360e9a92501310563050a6f18f27e922b5153dc` 的PR验证Run `47469307395`成功；共享区间特征接入后的最新测试尚未取得对应CI结果，不能宣称最新代码全部通过。
- 纯函数使用共享 `ashare.features.daily_price.prior_range_pct` 计算B区间幅度。合法正价格样本与旧公式一致；异常非正均价由共享特征拒绝。当前尚未完成旧脚本逐条固定输入对照，不能切换任何业务入口。
- 下一步：取得最新提交的离线验证结果；随后构建14:40、15:30、replay/optimizer各自的固定样本对照适配层，确认输出一致后再考虑任何调用方迁移。保持所有正式任务、工作流、参数、数据与main不变。


## 8.24 A/B旧公式固定样本等价验证（2026-12-05）

- VERIFIED_EXECUTION：PR验证Run [47469587000](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47469587000) 成功；CPython 3.11.18，compileall通过，78项单元测试全部通过。
- 新增多组固定样本对照：测试内保留旧A/B公式参考计算，逐项比较新函数的A标签、B标签、前5日区间幅度和共同缩量事实；并验证量能比较严格使用“<”而非“<=”。全部通过。
- 这证明共享A/B原始形态函数在已覆盖合成样本上与旧公式一致；不代表各任务基础过滤、评分、涨停路径、完整扫描结果已回归。旧入口仍未切换。
- 下一步迁移14:40专属评分函数，保持其30/25/20/15/10分结构及全部计算细节；回放和优化评分必须继续独立，不能合并。
- 未运行真实行情采集、扫描、回测、优化或邮件；未改main/data分支、云端数据和生产workflow。


## 8.25 14:40专属评分函数迁移（待验证，2026-12-05）

- IMPLEMENTED：新增 ashare/strategies/scoring.py::score_afternoon_1440，按旧task/afternoon-1440-strategy分支 score_record 迁移14:40专属100分评分公式。
- 保留形态30/26/24、成交量25、MA5位置20、K线质量15、价格位置10；分项先round两位，再合计round两位；缺少量比/MA5乖离/上影线/收盘位置时返回空评分。
- 新增 tests/unit/test_afternoon_scoring.py，覆盖黄金样本、A/B分数组合、截断、缺失值、非有限值及旧公式多组样本对照。
- 该函数只供14:40策略路径；replay_daily_v2和optimize_daily_v3评分公式保持独立。未接入扫描入口，测试待PR验证。
- 不修改14:40策略阈值/资格、不改变其他任务评分、workflow或正式数据；未运行真实行情或生产任务。


## 8.26 A/B五日形态四条正式路径静态对照（2026-12-05）

- VERIFIED_STATIC_REVIEW：已逐段检查14:40正式策略分支、15:30收盘交集、`replay_daily_v2.py`、`optimize_daily_v3.py` 的A/B旧公式；四条路径均使用信号日前5个完整交易日，A/B数学条件一致。
- VERIFIED_TEST_UPDATE：将A/B新旧公式固定样本测试改为四个具名业务路径（14:40、15:30、历史回放、参数优化），分别比较A标签、B标签、五日区间幅度和共同缩量事实；本次新增测试修改尚待CI执行。
- CONFIRMED_BOUNDARY：14:40使用14:35–14:40目标bar；15:30/replay/optimizer使用完整日线。共享函数不取数、不决定信号时点，也不接管各路径基础过滤、涨停处理、评分、交易路径或报告。
- CONFIRMED_BOUNDARY：15:30 workflow采集四板块日线，但当前收盘A/B与涨停交集仅筛沪深主板。
- LEGACY_EXCEPTION：旧根目录 `scanner.py` 使用A近8日、B近10日及3日对3日缩量比较，不属于上述四条五日正式路径；不得迁入五日公共函数，不得擅自改写。
- B区间在有效正均价行情下与共享区间特征一致；共享特征对非正均价拒绝，属于无效输入保护。
- 当前仅更新测试和文档，旧扫描/回放/优化入口未切换；不改参数、workflow、数据、main或云端资产，不运行真实行情任务。
- 下一步：等待具名路径测试通过，再做各调用方薄适配器的字段与数据时点映射审查；通过后仍需完整固定样本回归，才可考虑逐个切换入口。


## 8.27 四路径A/B具名测试验证通过与14:40评分迁移验证（2026-12-05）

- VERIFIED_EXECUTION：PR验证Run [47470046392](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47470046392)成功；CPython 3.11.18，compileall通过，84项离线单元测试全部通过。
- 本次测试覆盖四个具名A/B路径样本：14:40目标bar、15:30完整日线、历史回放、参数优化；逐项核对A/B标签、五日区间幅度和共同缩量事实。
- VERIFIED_STATIC_REVIEW：四条正式路径的A/B五日数学公式一致；旧根目录scanner.py的8/10日规则不同，已明确排除。
- VERIFIED_EXECUTION：本次同一CI也执行14:40评分纯函数及其固定样本测试；评分组件、舍入顺序、总分和缺失输入行为均通过测试。评分仍未接入旧扫描入口。
- 下一步：建立14:40评分的兼容适配层，保持旧score_record(rec)字典接口和输出字段；先做固定样本接口等价测试，不切换正式扫描入口。
- 未运行真实行情采集、扫描、回测、优化或生产邮件；未修改main、data分支、云端数据或正式workflow；PR #16仍为Draft。


## 8.28 14:40评分兼容适配器首批实现（2026-12-05，待验证）

- IMPLEMENTED：新增 `ashare/strategies/adapters.py::score_afternoon_record(record)`，将旧 `score_record(rec)` 字段映射到纯函数 `score_afternoon_1440`，并返回原有六个评分字段。
- IMPLEMENTED：新增 `tests/unit/test_afternoon_scoring_adapter.py`，覆盖字段映射、缺失必需值、可选K线字段默认值、A/B形态分数组合。
- 适配器仅翻译调用方提供的record，不加载数据、不应用候选资格、不改变评分权重、不触发任何任务；旧扫描器尚未切换。
- TODO_OR_BLOCKED：适配器最新测试等待PR CI验证；验证通过后再对照旧 `score_record(rec)` 固定样本，审查是否可作为后续单独切换的兼容入口。
- 未修改正式扫描脚本、workflow、策略参数、数据、main或云端资产；未运行真实行情或生产任务。


## 8.29 14:40评分record兼容适配器验证通过（2026-12-05）

- VERIFIED_EXECUTION：PR验证Run [47470263866](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47470263866)成功；CPython 3.11.18，compileall通过，88项离线单元测试全部通过。
- 新增适配器 `score_afternoon_record(record)` 的字段映射、六个返回字段、缺失必需值及旧可选字段默认行为均通过固定样本测试。
- 适配器仅作为兼容层；正式14:40扫描器仍调用旧 `score_record`，没有替换旧入口。
- 下一步按业务路径逐个迁移A/B调用适配：先为15:30收盘策略建立固定输入适配和完整evaluate样本回归，确认基础过滤、涨停交集与旧输出不变后，才在重构分支替换该路径的A/B内部重复公式。不得一次性切换14:40/replay/optimizer。
- 无真实行情、扫描、回测、优化或生产邮件；无workflow、main、data或云端资产变更。


## 8.30 15:30收盘路径首个A/B调用适配（2026-12-05，待验证）

- IMPLEMENTED：新增 `evaluate_ab_daily_rows`，将按旧→新顺序排列的5条日线OHLCV记录映射到公共A/B纯函数。
- IMPLEMENTED：重构分支的 `scan_four_boards_daily_close.py:evaluate` 已将原内嵌A/B公式替换为该适配器；基础过滤、涨停判定、主板范围、交集规则、评分/报告和返回字段未改。
- 新增适配器测试覆盖五日A/B双通过、窗口长度限制、时间顺序与共同缩量语义；当前提交等待PR CI。
- 这是重构分支内的单路径代码迁移，不代表生产入口已切换；PR #16仍为Draft，main和正式workflow未变。
- 该脚本继续只对沪深主板形成A/B与收盘涨停交集；四板块日线采集职责不变。
- 下一步：等待CI验证；随后对照15:30旧evaluate固定样本的完整返回字段/筛选结果，再决定是否进入14:40适配；不得批量切换其余路径。


## 8.31 15:30收盘策略A/B调用迁移与完整evaluate回归通过（2026-12-05）

- VERIFIED_EXECUTION：PR验证Run [47470710347](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47470710347)成功；CPython 3.11.18，compileall通过，94项离线单元测试全部通过。
- 重构分支 `scan_four_boards_daily_close.py:evaluate` 已使用 `evaluate_ab_daily_rows` 调用共享A/B纯函数。
- 新增真实evaluate函数的固定合成样本回归：A形态与收盘涨停交集候选、涨停但不满足A/B的观察池、非涨停股票排除；三类行为均通过。
- 15:30基础过滤、量比/MA5/影线条件、涨停判定、沪深主板策略范围、候选交集和返回字段未改；只替换A/B重复计算实现。
- 本次仅重构分支代码；main及正式workflow未改，PR仍Draft。未触发15:30正式任务、行情采集、扫描邮件或真实数据回测。
- 下一步：将相同适配模式用于历史回放路径，先测试 `classify_day` 完整返回，再单独评估optimizer；14:40权威源仍在task/afternoon-1440-strategy分支，不能拿重构分支旧14:45脚本替代。


## 8.32 历史回放A/B调用迁移（待验证，2026-12-05）

- IMPLEMENTED：`replay_daily_v2.py:classify_day` 已改为调用 `evaluate_ab_daily_rows`，复用五日A/B纯策略；回放专属基础过滤、MA5、量比、影线、评分、涨停判断、返回字段和交易路径未改。
- 将 `OUT.mkdir` 从模块导入时移至 `main()`，避免仅导入分类函数进行单元测试时创建输出目录；脚本正常执行仍会创建输出目录。
- 新增 `tests/unit/test_replay_daily_ab_integration.py`，验证classify_day的A/B双标签、区间/量能事实、返回字段、涨停状态和基础过滤独立性。
- TODO_OR_BLOCKED：本次改动等待PR CI；未运行回放主程序、真实行情或任何回测。
- 15:30路径已通过94项测试；本次回放适配通过后，再单独评估optimizer，不同时批量切换。


## 8.33 参数优化路径A/B调用迁移（待验证，2026-12-05）

- IMPLEMENTED：重构分支 `optimize_daily_v3.py:build_events` 已调用 `evaluate_ab_daily_rows`，统一五日A/B计算；阈值保持原值A=0.60、B=0.70、区间=12.0%。
- 优化器仍由 `build_events` 生成事件，保留非A/B事件供后续 `selected_by_day` 按配置筛选；未将A/B硬塞进事件构造或更改参数选择逻辑。
- 保留四板块事件生成、涨停与次日开盘路径、成交代理、特征字段、打分、参数池、训练/样本外切分及排序。
- 将优化器输出目录创建从模块导入时移入 `main()`，避免纯单元测试导入时产生文件系统副作用；正式执行main时仍创建原目录。
- 新增 `tests/unit/test_optimizer_ab_integration.py`，通过合成四板块上下文和日线样本测试build_events完整事件字段、A/B标签、非形态事件保留；等待PR CI验证。
- 本次未执行优化器main、真实行情加载、参数搜索、回测或生成报告；仅新增离线测试。PR #16仍Draft。


- CI首次执行Run [47472119720](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47472119720)失败，定位为新增合成夹具未为全部信号日期提供market context（KeyError），并非生产公式/优化逻辑失败；同时修正了夹具中prior range期望值。
- 已补齐每个signal date的固定context，并将下一日样本标记为ST以避免额外事件污染测试；修正后等待新一轮CI。不得将首次失败记录为通过。


## 8.34 参数优化A/B迁移验证通过与四路径统一复核（2026-12-05）

- VERIFIED_EXECUTION：PR验证Run [47472234993](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47472234993) 成功；CPython 3.11.18，compileall通过，98项离线单元测试全部通过。此前Run 47472119720的失败已定位为合成测试夹具缺少日期上下文，修正后通过。
- VERIFIED_STATIC_REVIEW：重新核对14:40权威策略分支、重构分支15:30收盘脚本、replay_daily_v2.py、optimize_daily_v3.py。四条路径A/B数学条件一致：五个已完成交易日、首末收盘比较、最近2日均量严格小于前3日均量、B区间/均价、信号价格与收盘位置门槛。
- VERIFIED_CALLERS：15:30、历史回放、参数优化三条重构分支调用路径已使用evaluate_ab_daily_rows；本轮98项测试覆盖对应集成行为。各自基础过滤、涨停处理、评分、事件筛选及交易路径仍留在原调用方。
- 14:40边界：权威实现位于task/afternoon-1440-strategy分支，使用14:35—14:40目标bar；重构分支根目录scan_four_boards_afternoon.py仍是旧14:45版本，不能作为14:40迁移基线。因此本轮没有修改该旧文件，也没有宣称14:40调用方已迁移。下一步先把权威14:40业务入口纳入重构分支的正确模块边界，再在该入口使用现有公共适配器；不改变目标bar、量纲换算、基础过滤、评分或报告。
- 本轮只做CI与静态代码核对；未运行真实行情、扫描、回测、参数搜索、生产邮件或正式任务；未修改main、data、workflow、云端数据或任务状态。


## 8.35 权威14:40扫描业务模块迁移（2026-12-05，待验证）
- VERIFIED_SOURCE：以task/afternoon-1440-strategy分支 scan_four_boards_afternoon.py（源SHA 77bfb63dfea66fe57c7642aca3b8f888cdbac7a4）为唯一业务基线；未使用重构分支旧14:45同名脚本。
- 新增 ashare/scanners/afternoon_1440.py，将权威14:40扫描完整业务流程迁入业务扫描模块；新增根目录兼容入口 scan_four_boards_afternoon_1440.py。旧根目录 scan_four_boards_afternoon.py 保留不动。
- 14:40 evaluate 已接入 evaluate_ab_daily_rows，A/B阈值仍读取原config；基础过滤仍在调用方，且仅在base通过后将A/B标签标记为通过。14:35—14:40目标bar、腾讯成交量单位换算、MA5、影线、涨停附加标签、排序、CSV/图表/邮件报告逻辑均保留。
- 已将旧record评分调用接入已验证的 score_afternoon_record；原 score_record 代码暂留作迁移对照，没有删除。
- 模块ROOT定位到项目根目录，继续读取现有config.json和云优先storage_paths兼容接口；未复制或改写配置。
- 新增 tests/unit/test_afternoon_1440_scanner_integration.py，以合成K线验证A/B双通过、14:40截止（忽略14:45后数据）、成交量归一化、基础过滤仍独立生效。该测试等待PR CI，尚未标记通过。
- 新模块尚未接入正式workflow；未改动任何workflow、main、旧14:45入口、任务时间/状态、云端数据或生产调用。未执行行情请求、正式扫描、邮件或回测。


## 8.36 14:40扫描模块验证通过（2026-12-05）
- VERIFIED_EXECUTION：PR验证Run 47473631175成功；CPython 3.11.18，包与兼容入口编译通过，100项离线单元测试全部通过。
- 新增14:40集成测试两项均通过：验证14:40目标bar作为信号输入且排除14:45后数据、A/B双标签、非STAR腾讯成交量乘100归一化，以及基础过滤仍能否决A/B候选。
- 首轮Run 47473530884仅因测试样本的“昨量/此前3日均量”比例为0.857，不满足原有≤0.85条件而失败；将样本昨量从8000调整为7000后通过。只修正合成样本，未改策略参数或业务代码。
- 静态逐字对照确认新模块与权威源文件一致，除项目根目录定位、公共A/B适配器、公共评分适配器三处预期调整外，没有其他业务代码差异。
- 新模块仍未接入正式workflow；本轮没有运行真实行情请求、正式扫描、邮件、回测或参数优化。旧14:45入口、workflow、main、数据和云端任务未改。


## 8.37 14:40日线价格特征复用（2026-12-05）
- 14:40扫描模块开始复用 ashare.features.daily_price 的 moving_average_with_signal、deviation_pct、candle_metrics，替换MA5、乖离率、收盘位置及上下影线的重复计算。
- 输入时点保持不变：MA5使用此前4个完整日线收盘价加14:40信号价；K线指标使用当日截至14:40的开盘、最高、最低及14:40收盘价。
- 原有base filters、量比/缩量、A/B标签、涨停标签、评分、候选排序和报告流程未改变。
- PR验证Run 47473931068通过：CPython 3.11.18，编译及100项离线单测全部通过；现有14:40固定样本新增断言验证MA5、乖离率、收盘位置、上下影线结果。
- 下一步按单一路径继续复用已登记的成交量特征，保持14:40供应商量纲和“前一交易日全天量/此前3个完整交易日均量”窗口；不改策略阈值或业务时间点。


## 8.38 14:40成交量特征复用（2026-12-05）
- 14:40扫描模块已接入 ashare.features.volume 的 volume_ratio 与 previous_volume_vs_prior3_average。
- 分子仍为14:40前（含目标bar）腾讯累计量经原板块单位换算后的股数；分母仍为前一交易日全天量。昨量收缩仍为前一交易日全天量/此前3个完整交易日均量。
- 保留原始非正值门槛及兼容回退：共享函数拒绝异常输入时，调用方沿用原算术公式，确保例如此前3日中有零成交量但均量仍为正时不改变旧结果。
- PR验证Run 47474211748通过：CPython 3.11.18，compileall及101项离线单测全部通过；新增固定样本验证零成交量边界回退。
- 至此14:40路径的A/B、评分、日线价格及成交量纯函数均已接入；市场规则/涨停标签、任务过滤、排序与报告仍留在业务调用方。下一步按相同原则梳理15:30收盘路径，不批量替换其他路径。


## 8.39 15:30收盘路径共享特征接入（2026-12-05）
- 15:30收盘策略 evaluate 已复用 daily_price 的信号时点MA5、乖离率、K线收盘位置及上影线；复用 volume 的当日/前日量比与前日/此前3日均量比。
- 量价输入仍为目标交易日完整日线；MA5仍为此前4个完整收盘价+当日收盘价。原有ST/退市过滤、数据有效性、收盘涨停判定、base filters、A/B与涨停交集、返回字段均保留。
- 对共享纯函数拒绝的异常输入，调用方回退原算术计算，避免改变旧脚本的边界行为。
- PR验证Run 47474455019通过：CPython 3.11.18，compileall及102项离线单测全部通过；新增断言覆盖15:30各指标结果，并覆盖此前3日含零成交量时的旧公式回退。
- 本次只修改重构分支的收盘策略脚本与离线测试；未运行15:30正式任务、真实数据、图表邮件或回测；workflow/main/云端数据均未修改。


## 8.40 历史回放路径共享特征接入（2026-12-05）
- replay_daily_v2.py::classify_day 已复用 daily_price 的信号时点MA5、乖离率、收盘位置、上下影线，以及 volume 的日量比和昨量/此前3日均量比。
- 历史回放仍使用完整日线信号日；A/B窗口仍为此前5个完整交易日；prev3窗口仍为前一交易日前3个完整交易日。原有硬过滤、A/B阈值、回放专属评分、涨停标记及返回字段不变。
- 对共享纯函数拒绝的异常输入保留原算术回退；没有把14:40分时累计量口径带入历史回放。
- PR验证Run 47474677260通过：CPython 3.11.18，compileall及102项离线单测全部通过；新增回放固定样本断言核对指标值。
- 未运行回放主程序、真实数据、回测、优化或邮件。下一步处理optimizer的market/board横截面特征接入，保持其覆盖集合、上中位数和空样本语义。


## 8.41 optimizer市场/板块环境特征接入（2026-12-05）
- optimize_daily_v3.py::build_context 已接入 ashare.features.market_breadth：市场/板块上涨广度、上中位数、收益均值、量比均值、旧成交额变化、五日趋势。
- 保留原数据遍历和日期对齐逻辑；四板块及全市场统计口径、严格正收益上涨广度、偶数样本上中位数、空样本默认值、五日内空日跳过规则均保持。
- 旧成交额变化分子与分母可能使用不同覆盖集合的行为明确保留；没有擅自改为同股票集合。量比均值遇零/负异常值时回退旧算术，保留旧语义。
- 新增 tests/unit/test_optimizer_market_context_features.py，覆盖市场/板块指标、空板块默认值及当前/前日金额覆盖集合差异。
- PR验证Run 47474962307通过：CPython 3.11.18，compileall及104项离线单测全部通过。
- 未运行optimizer main、真实数据、回测、参数搜索或报告生成。下一步仅迁移build_events中的个股日线特征计算，保留事件构建、涨停次日开盘路径和参数筛选边界。


## 8.41 优化器市场/板块横截面特征复用（2026-12-05）
- optimize_daily_v3.py::build_context 已复用 market_breadth 纯函数：市场/板块上涨家数比例、上中位数、收益均值、个股量比均值，以及最近5个交易日板块收益中位数均值。
- 原有股票样本集合、收益有效记录口径、量比有效记录口径、偶数样本取上中位数、空样本默认值、趋势中无有效收益日跳过规则均保持。
- 板块成交额变化继续保留旧口径：当日金额累计当前所有有效当日记录；前日金额仅累计同时存在前日记录的股票，两个集合可能不同。共享函数仅接收两个独立总额，不擅自配对或修正。
- PR验证Run 47474962307通过：CPython 3.11.18，compileall及104项离线单测全部通过；新增测试覆盖板块/全市场横截面指标、空板块默认值及成交额分母样本不一致边界。
- 未运行优化器main、真实数据、参数搜索、回测或邮件；未改变优化目标、参数空间、训练/OOS切分或生产workflow。至此四条分析路径均已接入共享A/B与价格/成交量特征；优化器市场环境指标也已接入共享纯函数。


## 8.42 optimizer事件个股特征接入（2026-12-05）
- optimize_daily_v3.py::build_events 已复用 daily_price 的信号时点MA5、乖离率、K线收盘位置/上影线、日收益率，以及 volume 的当日/前日量比和前日/此前3日均量比。
- 信号日仍为完整日线；MA5仍为前4个完整收盘价+当日收盘价；量能窗口仍为此前3个完整日+前一交易日。A/B、涨停识别、次日开盘候选、事件字段、收益代理、事件筛选与参数评分均未改。
- 共享函数拒绝异常输入时保留旧算术回退；不把14:40盘中量比引入历史优化器。
- PR验证Run 47475149891通过：CPython 3.11.18，compileall及104项离线单测全部通过；optimizer build_events固定样本新增断言核对特征值。
- 至此四条正式路径的价格/成交量特征均已接入共享features；市场横截面特征也已接入optimizer build_context。下一步转入评分职责梳理，必须保持14:40、replay、optimizer三个评分口径独立。


## 8.42 优化器个股日线特征复用核对通过（2026-12-05）
- optimize_daily_v3.py::build_events 已复用 daily_price / volume 公共纯函数：MA5、MA5乖离、收盘位置、上影线、日量比、昨量/此前3日均量比、日收益；A/B范围通过既有共享策略适配器计算。
- 静态对照main旧实现，公式、信号日、前4日+信号日MA5、前一日量比分母、前3日收缩窗口、完整日线收益口径一致；事件资格、涨停次日开盘代理、持有期收益字段、后置pattern筛选不变。
- 新增零成交量边界回归：此前3日中含零量但均量仍为正时，共享函数拒绝输入，调用方回退旧算术结果。
- PR验证Run 47475251290通过：CPython 3.11.18，compileall及105项离线单测全部通过；新增边界测试通过。
- 优化器个股特征与市场环境特征复用均完成。未运行optimizer main、真实行情、回测、参数搜索或报告生成；未改变任何生产任务。
- 下一步进入四条路径统一静态审查：核对各路径共享函数调用、字段输出、异常回退、数据截止时点与原调用方边界；只补缺漏，不统一各路径本来不同的业务口径。


## 8.43 四条分析路径统一静态复核（2026-12-05）
- 14:40：唯一基线为task/afternoon-1440-strategy权威程序；重构模块使用14:35—14:40目标bar，排除14:45以后数据；MA5=此前4个完整日线收盘+14:40信号价；腾讯量纲换算、base过滤、A/B、涨停标签、14:40专属100分评分和报告字段保持。
- 15:30：使用目标日完整日线；MA5=此前4日+目标日收盘；保留沪深主板范围、收盘涨停交集及原输出字段；不套用14:40评分。
- 历史回放：使用完整日线信号日及此前5日A/B窗口；回放专属过滤、评分、涨停标记和交易路径独立保留，不使用14:40分时累计量口径。
- 优化器：build_context负责市场/板块横截面指标；build_events负责个股日线特征和事件构建；A/B标签后置供selected_by_day按pattern参数筛选；训练/OOS、参数池、涨停次日开盘代理及收益字段不变。
- 四条路径共享的是可复用的纯数学特征和A/B判断，不共享业务数据截止、单位、基础过滤、评分、事件选择或报告。静态检查未发现应把四条路径合并成一个扫描器的理由。
- 验证基线：最新PR Run 47475251290，CPython 3.11.18，compileall及105项离线单测全部通过。此前每条路径均有独立固定样本集成测试；未执行真实数据或生产任务。
- 尚未完成：报告/图表/邮件职责从业务入口拆分；历史回放与优化器仍以兼容脚本入口存在；14:40新入口尚未接入正式workflow（接线需另行审查调用链与任务状态，不在本轮执行）。


## 8.44 报告层第一项：共享SMTP传输抽取（2026-12-05）
- 新增 ashare.reporting.smtp.send_mime_message，职责仅限MIME消息SMTP传输；邮件主题、收件人解析、正文HTML/纯文本、内嵌图表、CSV附件、缺少密钥状态和业务成功状态仍由各scanner负责。
- 14:40与15:30扫描的发送函数已调用共享传输；保留465端口SMTP_SSL、其他端口STARTTLS、25秒超时、登录及sendmail顺序。
- 新增两个mock离线测试覆盖465与STARTTLS，不连接真实SMTP、不发送邮件。
- PR验证Run 47475668418通过：CPython 3.11.18，compileall及107项离线单测全部通过。
- 下一项是复用通用CSV/JSON文件写入能力；不改变文件名、字段顺序、编码、空数据标记或保存路径。图表生成和邮件正文仍按业务差异保留。


## 8.45 四路径异常输入兼容复核收尾（2026-12-05）
- 统一静态审查发现14:40路径的共享价格特征/A-B/评分纯函数对非有限行情输入会抛ValueError，而旧调用方采用直接算术。为避免单只异常股票中断业务扫描，14:40调用方补充旧公式回退；A/B兼容适配器在五行契约满足但纯函数拒绝异常数值时，也保留旧算法边界。纯函数本身仍保持严格输入校验。
- 新增两项离线测试：14:40非有限供应商输入回退；A/B prior mean close非正时保留旧max(mean,0.01)区间公式。
- PR验证Run 47475722902通过：CPython 3.11.18，compileall及109项离线单测全部通过。
- 该修正不改正常输入结果、策略阈值、数据时点或评分公式；15:30/replay/optimizer已有各自旧算术回退或有限值过滤。四路径统一审查完成，业务截止、单位、基础过滤、评分和事件路径仍各自独立。
- 未运行真实行情、扫描、邮件、回测或优化；未改main、正式workflow、云端数据或任务状态。


## 8.45 报告层文件序列化复用验证通过（2026-12-05）
- 新增 ashare.reporting.files.write_json_report，14:40、15:30、历史回放、optimizer四条路径均委托其写JSON；业务内容、文件路径和写入时点仍由调用方控制。
- 新增 write_csv_rows，仅复用历史回放与optimizer完全一致的CSV契约：字段按首次出现顺序合并、非空UTF-8-SIG、空数据精确写入UTF-8的no_data换行标记。14:40和15:30 CSV格式不同，未强行统一。
- 新增离线测试覆盖CSV字段顺序/BOM/空标记、JSON中文与缩进。第一轮Run 47475913398因replay/optimizer导入语句编辑错误失败；已修正导入，并补齐15:30邮件状态更新后的第二次JSON写入调用。
- 最新PR验证Run 47476088955通过：CPython 3.11.18，compileall及112项离线单测全部通过。
- 未生成真实报告、未运行扫描/回放/优化、未发送邮件。下一步先静态对照两条扫描路径的K线图表实现，确认是否存在可安全复用的绘图技术能力；业务图表样式和数据截止必须保持。

## 8.46 图表绘制能力复用核对（2026-12-05）

- 已确认共享技术能力 ashare.reporting.charts.draw_candlesticks_and_volume 已存在：统一负责OHLC影线/实体及对应成交量柱绘制；颜色、宽度等通过参数传入。
- 14:40与15:30两条扫描路径均已调用该公共绘制函数；各自保留图表尺寸、颜色、均线叠加、日期窗口、标题、坐标轴和输出路径。
- 业务图表并不应强行合并：14:40保持近3个月日线及MA5/10/20/60与选股日标记；15:30保持最近60条日线及MA5。两者数据截止与展示目的不同。
- 已有 tests/unit/test_reporting_charts.py 固定样本测试覆盖涨跌K线、影线、实体及量柱绘制；最新PR验证Run [47476325302](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47476325302) 已创建，当前排队，尚未据此宣称测试通过。
- 本轮未新增重复绘图封装，也未生成真实图表、运行扫描或发送邮件。下一步检查邮件MIME组装是否存在真正相同且可安全复用的技术部分；邮件正文、业务统计、内嵌图表选择和附件内容继续由各业务调用方负责。


## 8.46 报告层图表绘制复用验证通过（2026-12-05）
- 新增 ashare.reporting.charts.draw_candlesticks_and_volume，仅抽取OHLC影线/实体与成交量柱的重复绘制循环。
- 14:40与15:30图表均调用共享绘图原语，但各自保留原涨跌颜色、蜡烛宽度、成交量柱宽度、线宽、画布尺寸、MA均线、日期窗口、标题、选股日标记和文件名。
- 14:40仍是近3个月日线及MA5/10/20/60；15:30仍是近60个交易日及MA5。未统一或改变图表业务表达。
- 新增Matplotlib离线artist测试。PR验证Run 47476288632通过：CPython 3.11.18，compileall及115项离线单测全部通过。
- 至此共享报告技术原语已覆盖SMTP传输、JSON/研究CSV序列化、K线与成交量绘制；邮件正文、报告Markdown、业务CSV格式和报告编排仍由各业务路径负责。未生成真实图表、报告或邮件。


## 8.47 两条扫描路径CSV写入也复用共享序列化器（2026-12-05）
- 在既有write_csv_rows基础上增加可选的调用方兼容参数：是否排除dict/list字段、列表分隔符、空数据替代行或空文件表头；默认行为仍保持历史回放/optimizer的原CSV契约。
- 14:40 save_screening_csvs与15:30 save_csv现调用共享写入器。14:40保留无记录时No screening rows提示行；15:30保留无记录时仅message表头；两者均保留UTF-8-SIG、字段首次出现顺序、嵌套字段排除，以及同一字段跨行出现list时分别使用原分隔符（14:40为分号、15:30为斜杠）。
- 历史回放/optimizer默认CSV行为不变；四条路径JSON写入继续使用write_json_report。路径、文件名、字段内容和调用时点仍由业务调用方决定。
- PR验证Run 47476561681通过：CPython 3.11.18，compileall及116项离线单测全部通过。
- 未生成报告文件、未运行扫描/回放/优化、未发送邮件。下一项审查两条扫描路径重复的MIME容器组装；业务正文、统计、图片选择和附件列表仍由调用方决定。

## 8.47 分析层评分职责拆分（2026-12-05）

- 14:40评分继续使用 score_afternoon_1440：原100分分项与record兼容适配器不变。
- 历史回放评分从 replay_daily_v2.classify_day 内提取为 score_replay_daily，原公式与三位小数舍入保持：收盘位置20、量比15、MA5乖离15、缩量15、实体10、A/B各5。调用方仍负责基础过滤和评分输入。
- 参数优化评分从 optimize_daily_v3.score_event 提取为 score_optimizer_event；五套profile权重仍由优化器PROFILES维护，因子归一化、各因子含义和按profile加权求和保持原样。score_event保留为兼容包装，selected_by_day排序流程不变。
- 15:30收盘策略没有独立候选评分，不为形式统一新增评分。
- 新增固定样本对照测试，直接按旧回放公式和旧优化器profile公式计算期望值；14:40既有黄金样本继续保留。最新CI待运行，当前不标记通过。
- 本轮只拆分纯评分计算；不修改任何阈值、权重、过滤、候选池、排序、参数空间、训练/OOS、数据时点或报告。未运行回放、优化器main、真实行情、回测或生产任务。

## 8.48 分析结果数据契约边界核对（2026-12-05）

- 已静态核对四条路径的分析输出生产与消费边界：14:40 evaluate返回单股记录+原因，scan_board负责过滤阶段统计、全量诊断行和候选集合；15:30 evaluate返回收盘候选记录+原因，主程序另维护涨停观察池与AB∩涨停邮件候选；历史回放classify_day返回单日特征/评分事实，main再生成事件与交易路径；optimizer build_context/build_events分别生成市场环境和带路径标签的事件，selected_by_day按参数筛选并排名。
- 四种输出并非同一种业务对象：时点、候选定义、事件字段、涨停/次日开盘语义及下游消费均不同。未新增通用Candidate/Signal/Event模型，也未把路径输出强行归一；这会制造字段空值和语义混淆，且可能改变筛选/回测行为。
- 可复用的纯计算已分别放在features与strategies；分析结果的业务编排仍由各路径调用方持有。CSV/JSON序列化、SMTP和图表底层绘制由reporting技术原语承接；业务报告正文和附件选择留待报告层整理。
- 评分拆分代码已提交，固定样本测试已新增；Run 47476905921仍在Runner队列，尚未完成，不能标记通过。
- 本次仅做静态契约核对和台账记录，不更改业务输出字段、候选定义、事件选择或交易路径；未执行真实数据、回放、优化、报告或生产任务。

## 8.49 分析层评分验证首轮失败与修复（2026-12-05）

- Run 47477002441未通过。日志显示新增评分测试的import语句被写成字面反斜杠n，导致评分测试、回放和优化器相关测试模块无法导入；另有reporting MIME测试使用的PNG样本不完整，自动识别MIME subtype失败。
- 已修正评分测试import为正常多行Python语句；MIME测试改用带完整IHDR头的PNG字节样本。生产评分公式、业务调用逻辑及MIME生产代码均未因该测试问题改动。
- 修复已提交，等待最新head重新执行CI；首轮失败如实保留，不计作通过。仍不运行真实行情、回放、优化或邮件。


## 8.50 分析层最终验收完成（2026-12-05）
- 最新分支head 3e265045e977577c685b3339a0b7179e3192f073 的PR验证Run 47477706633已完成，结论success。
- 云Runner使用CPython 3.11.18；compileall通过；119项离线单元测试全部通过。
- 覆盖共享量价/市场广度特征、四条正式分析路径的A/B与特征接入、三套独立评分及兼容边界；评分拆分首轮测试层错误已修复并由本轮成功验证闭环。
- 分析层的纯计算模块、策略规则/评分拆分、四路径数据契约边界审查及离线验证完成。报告层业务正文、汇总与附件编排仍是独立后续工作，不计入分析层。
- 未执行真实行情采集、扫描、回放、回测、优化、参数搜索或生产邮件；未更改main、生产workflow、数据分支、云端数据或Runner资产。PR #16继续Draft且未合并。
- 下一阶段按用户确认转入报告层业务职责梳理；不扩大分析层范围，也不触发正式任务。

## 8.51 报告层业务边界审计与后续阶段确认（2026-12-05）
- 报告层技术原语已存在：`ashare.reporting.smtp`负责SMTP传输，`mime.py`负责MIME容器，`files.py`负责JSON/研究CSV写入，`charts.py`负责K线/成交量底层绘制。以上不是本阶段待重新开发的内容。
- 14:40业务报告仍在`ashare/scanners/afternoon_1440.py`：全市场逐股CSV、候选CSV、JSON/Markdown汇总、按板块和候选输出正文、候选近三个月日线内嵌图、两份CSV附件、邮件状态二次回写。候选资格仍是A/B通过，14:40涨停仅附加标签；报告层不得重算候选或评分。
- 15:30业务报告仍在`scan_four_boards_daily_close.py`：沪深主板(A或B)与收盘涨停交集邮件、全市场逐股CSV、交集候选CSV、完整涨停池CSV（供次日竞价使用）、内嵌候选图、JSON状态回写。必须保留交集语义与三类CSV的不同用途。
- 历史回放与参数优化已各自生成研究CSV/JSON/Markdown；报告组织仍在`replay_daily_v2.py`及`optimize_daily_v3.py`的main流程内。研究报告不得调用正式SMTP或污染data/main。
- 09:25竞价：`ashare/collectors/auction.py`是当前日竞价快照采集基础，读取AKShare当前日09:15–09:25数据（09:26可作为补充行），并保存股票池、逐股数据及采集质量报告；它要求09:26后运行，不能据此认定09:25实时任务已完整建成。尚缺/待核实竞价策略分析、独立评分、推荐与失败原因、报告/CSV/邮件业务、task1编排及其准确触发时点。
- 竞价报告需求：正文只展示通过竞价买入条件的股票并显示竞价专属分数；竞价结束涨幅>3%不进入正文推荐，≤3%才继续判断；全池股票（包括未通过、数据缺失及失败原因）保留在CSV。3%为初始回测基准，后续以历史回测校准。不得复用14:40评分。
- 报告层实施顺序：先完成14:40与15:30业务报告模块拆分及固定样本/输出契约核对；再整理回放与优化研究报告；09:25报告模块须在竞价分析输出契约明确后建设，并与完整竞价链协同，不得伪造不存在的分析输出。
- 后续项目阶段顺序登记：①报告层业务整理；②数据层旧入口/caller核对；③09:25竞价完整业务链；④回测与优化模块整理；⑤业务编排层；⑥旧程序caller迁移及legacy独立归档；⑦整体验收和人工批准后合并main。
- 安全边界：PR #16保持Draft；main、data、历史CSV、云端资产、Runner及所有暂停中的workflow不变；不触发真实采集、扫描、回测、优化、生产邮件或定时任务。

## 8.52 报告层第一批业务模块迁移（2026-12-05，等待最新CI）
- 新增`ashare.reporting.afternoon_1440`：承接14:40全市场/候选CSV、JSON/Markdown业务报告、候选正文、近三个月日线内嵌图选择、两份CSV附件及邮件发送状态；scanner保留薄兼容调用。
- 新增`ashare.reporting.daily_close`：承接15:30收盘K线图、CSV写入及邮件正文/MIME/附件；扫描入口仍负责分析结果、报告数据组装、调用时机。
- 新增`ashare.reporting.replay`与`ashare.reporting.optimizer`：分别承接回放和优化Markdown报告渲染；事件、收益统计、参数搜索、训练/OOS选择仍留在研究业务入口。
- 新增四组离线报告测试：14:40 CSV/JSON/Markdown/邮件与缺少SMTP密钥行为；15:30 CSV/交集正文/图表附件顺序/缺少密钥行为；回放报告统计与交易局限；优化报告训练/OOS边界。
- 首轮CI Run 47494813643编译通过，127项测试中仅新增15:30 CSV断言错误；源码确认旧写入器`exclude_nested=True`会排除列表字段。已修正测试为核验嵌套字段仍被排除，不改生产CSV行为。
- 最新代码head `e242a649d141cda73d3c739c509a23f06bdd934f`的CI Run 47495102810已创建/排队，尚未宣称通过。
- 本批仅拆报告业务职责与新增离线测试；未更改策略/候选定义、报告字段/文件名/编码、邮件正文语义、附件用途、图片窗口/样式、研究计算或任务时序。未执行真实报告、行情、扫描、回放、优化或邮件。
- 09:25仍只有当前日竞价采集基础，竞价分析/独立评分/业务报告和task1完整调用链未建成；其详细边界见8.51及`docs/REPORTING_MODULE_AUDIT.md`。

## 8.53 报告层第一批模块离线验收通过（2026-12-05）
- PR验证Run [47495102810](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47495102810)通过：CPython 3.11.18、compileall通过、130项离线单元测试全部通过。
- 覆盖新增14:40报告CSV/JSON/Markdown/邮件、15:30 CSV/邮件正文/附件顺序/内嵌图及缺少SMTP密钥、回放/优化Markdown输出与训练/OOS边界。
- 代码验证基于head `e242a649d141cda73d3c739c509a23f06bdd934f`；之后仅追加台账文档提交，程序代码未变化。
- 14:40、15:30、回放、优化的第一批报告职责已拆至独立reporting业务模块；业务分析、候选筛选、研究计算和参数选择仍由原业务入口负责。
- 09:25报告仍待竞价分析/评分输出契约，不能标记报告层全部完成；当前日竞价采集模块不是完整task1链。
- 未生成真实报告、未执行真实行情/扫描/回放/优化、未发送邮件；未改main、workflow、data、云端资产或任务状态。PR #16仍Draft。

## 8.54 数据层入口与workflow caller静态审计（2026-12-05）
- 新增`docs/DATA_ENTRYPOINT_AUDIT.md`，登记兼容CLI、已迁移调用方、新模块未接线调用方及workflow checkout/写入边界。
- 已确认`fetch_board_history.py`、`collect_daily_auction.py`、`refresh_four_board_universe.py`、`fetch_intraday_snapshot.py`均为新模块兼容入口；前三者分别有已识别workflow调用，盘中快照在本轮审阅workflow中未找到直接调用。
- 关键未完成项：`collect_market_context_history.py`仍是workflow执行的旧混合实现；`ashare.collectors.market_context`与`ashare.orchestration.historical_backfill`尚未接入该workflow。必须先做旧新数据集/字段/日期/门禁/路径/持久化等价审计，不能直接替换。
- 新历史日线回补编排目前没有正式workflow调用；旧`initialize_history.py`为早期旧目录初始化工具，本轮workflow审阅未发现直接调用。
- 14:40 workflow仍指定权威分支`task/afternoon-1440-strategy`；重构分支的新扫描模块尚未接入。15:30 workflow仍通过旧兼容入口采集日线并调用收盘扫描；调用方迁移未完成。
- 当前日竞价采集workflow调用新collector兼容入口，负责快照和质量报告，不包含task1策略分析/评分/推荐邮件。
- 本轮仅静态审计和文档登记；未更改workflow、触发器、main、data、云端资产、历史CSV、Runner或任务状态；未执行任何数据任务。

## 8.55 市场上下文旧新模块初步等价审查（2026-12-05）
- 已静态逐项对照旧`collect_market_context_history.py`与新`daily_backfill.py`、`market_context.py`、`historical_backfill.py`。
- 核心规则基本保持：BaoStock交易日历、四板块映射、历史股票池、ST/退市排除、历史日线字段/请求、最多3次重试、数据校验、完整日期才落盘/不覆盖；Eastmoney行业/概念、板块日线、vendor资金流、当前成分快照的查询/字段/日期过滤/不覆盖语义也基本保持。
- 阻止直接替换旧workflow的主要差异：旧脚本写repo本地`ROOT/data`与`ROOT/output`；新模块使用cloud-aware data/diagnostics root；综合审计报告路径从单一output文件变为collector诊断报告+orchestration报告；旧workflow的git add路径与新报告路径不一致；执行Runner/环境仍未迁移。
- workflow显式END_DATE为2026-12-02，模块默认值为2026-12-01；替换时必须保持workflow显式值优先。
- 当前日线回补测试只覆盖板块映射；市场上下文测试覆盖URL/normalize/当前成分/依赖注入，尚缺完整文件持久化与已有文件不覆盖固定样本。
- 下一步仅补足关键离线持久化边界测试，再制定旧workflow的云端执行/数据写入适配方案；不替换旧入口、不改workflow、不触发任何数据任务。详见`docs/DATA_ENTRYPOINT_AUDIT.md`。

## 8.56 历史日线回补持久化边界测试新增（2026-12-05，CI待完成）
- 新增`tests/unit/test_daily_backfill_persistence.py`，使用完全模拟的BaoStock API，不访问网络或真实数据。
- 覆盖四板块全部完整数据才落盘、单板块缺失时不写入该日期文件、已有日期文件内容不覆盖，以及异常/完成路径退出时logout。
- 最新代码head `ba6b4f0e21e99f5379a28c944c6f40620d9af3ba`的PR CI Run 47495685698正在云Runner2执行，尚未取得结果。
- 本测试仅验证既有不覆盖/完整日期契约；不改变采集逻辑、数据目录、工作流或任务状态。

## 8.57 历史日线回补持久化边界测试通过（2026-12-05）
- PR Run [47495685698](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47495685698)通过：CPython 3.11.18、compileall通过、132项离线单测全部通过。
- 新增测试验证四板块完整日期写入、单板块缺失时不落盘、已有日期CSV不覆盖；均使用模拟BaoStock API，无网络请求。
- 代码验收head为`ba6b4f0e21e99f5379a28c944c6f40620d9af3ba`；之后仅更新台账文档。
- 数据层旧新caller迁移仍未执行；市场上下文workflow的cloud root、报告目录、写入目标和Runner适配仍是阻断项。

## 8.58 数据层caller盘点阶段完成，切换仍受安全门禁约束（2026-12-05）
- 数据入口和workflow caller静态盘点已完成，详见`docs/DATA_ENTRYPOINT_AUDIT.md`；旧市场上下文脚本与新模块初步等价审查已完成。
- 关键阻断：旧`collect_market_context_history.py`被workflow调用；旧workflow仍按repo本地data/output路径stage文件，新模块默认cloud-aware data root和diagnostics目录。Runner环境、数据根目录、报告路径/字段、data写入目标必须先形成适配方案。
- 该旧workflow在当前重构分支快照中包含push路径触发定义；任何改动旧脚本/工作流前，必须核对main上真实触发器状态和合并后的触发风险，禁止因PR合并意外运行历史回补。
- 日线回补关键持久化边界新增测试Run 47495685698通过，132项离线测试全部通过；完整日期落盘、缺失日期不落盘、已有日期不覆盖得到固定样本验证。
- 本阶段仅完成入口盘点和关键边界测试；未切换旧workflow caller、未改root旧脚本、未更改任何触发器/任务状态、未运行真实数据回补。
- 现有报告层（14:40、15:30、回放、优化）已完成第一批模块拆分验收；09:25报告仍依赖竞价分析/评分链。
- 下一步可进入09:25竞价链设计审计：复核当前日快照采集模块、旧历史竞价脚本的差异、候选池输入和用户确认的3%硬门槛/独立评分/CSV/正文要求；先定义输入输出契约，不擅自发明买入条件或启用task1。

## 8.59 09:25竞价策略链现状审计（2026-12-05）
- 新增`docs/AUCTION_0925_MODULE_AUDIT.md`。
- 区分两条业务：主分支已有09:27（北京时间）当前日竞价原始快照采集workflow，读取09:15–09:25并允许09:26补充行，保存股票池/原始快照/逐股质量报告；它不分析买入条件、不评分、不发送推荐邮件。
- 重构分支`ashare/collectors/auction.py`是该采集功能的模块化实现，根脚本为兼容CLI；task1 09:25竞价策略推荐仍未建立。
- task1仍需竞价输入schema/特征、独立买入条件、独立评分、正文推荐/失败原因CSV、邮件报告及独立编排；3%涨幅硬门槛、正文只列通过者且显示分数、全池CSV保留失败原因等规则继续生效。
- 需先确定09:25业务信号时点与09:26数据可用时点的关系，不能把09:27取数描述为09:25实时完成。
- task1保持暂停；未改09:27采集workflow、main/data、触发器或任务状态，未触发采集或邮件。

## 8.60 竞价策略与历史数据可用性核查（2026-12-05）
- 重构分支当前没有竞价策略模块或09:25 scanner；现有strategies仅包含A/B规则及14:40/replay/optimizer评分。
- data分支`data/auction_daily/`目前仅有2026-12-03的CSV、pool和report；既有审计显示73只股票池中只有600130完整采集11个预期快照。无`data/auction_history/`目录，当前样本不足以回测3%门槛或竞价评分。
- 当前main/refactor/test/strategy-dev/analysis分支未找到`collect_historical_auction.py`；test分支`hybrid-daily-v3-optimization.yml`仍引用该脚本，属于待核实的陈旧调用。
- 下一步需核实历史脚本能否从Git历史/旧仓库恢复；否则制定逐日积累历史竞价样本方案。未有足够数据前，不宣称已完成3%阈值回测或竞价评分优化。
- 该核查只读取目录元数据/代码引用，未读取或改动竞价CSV内容，未执行采集/回测或更改data分支。详见`docs/AUCTION_0925_MODULE_AUDIT.md`。


## 8.60 竞价字段/股票池审计与市场上下文持久化测试（2026-12-05）
- 市场上下文collector新增持久化/不覆盖离线测试，PR Run [47495936685](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47495936685)通过：CPython 3.11.18、compileall及134项离线单测全部通过；仅使用模拟响应和临时目录。
- 09:25竞价审计已找到历史Meoz脚本，位于`dev/phase-gated-afternoon-1440`分支；它是付费API历史回补工具，默认关闭，不是实时task1。此前“所有已检查分支均未找到”的表述已修正为“当前main/refactor/test/strategy-dev未找到，dev分支存在”。
- Meoz数据把09:20–09:24逐分钟快照与独立09:25最终撮合字段分开；AKShare当前采集器仅保留盘前分钟行情字段及09:26补充行，未建立Meoz未匹配量/方向等字段的等价映射。09:26行是否可代表09:25最终撮合尚未在本项目完成来源级验证。
- 当前09:27辅助采集池是前一交易日沪深主板收盘涨停全池；Meoz历史回补池来自回放候选CSV并筛选limit_up_close=true，范围不同，不可直接混作同一历史样本。
- 主分支09:27辅助采集workflow文件仍有工作日schedule，GitHub API状态为active；该流程仅原始采集/归档，与task1策略推荐分离。此状态与旧工作流总盘点“全部暂停”快照不一致，尚未修改或触发workflow；后续需核对暂停政策是否包含该辅助采集流程。
- 当前data分支竞价历史只有一天且覆盖严重不足，不能据此优化3%阈值、评分权重或验证两种策略。
- 下一步：建立竞价原始输入schema与字段映射清单，明确最终撮合时间语义、数据可用时间、股票池版本和缺失状态；在买入条件/风险条件/评分公式有可追溯依据前，不实现虚构策略。task1保持暂停。

## 8.61 竞价原始字段与09:25/09:26时点语义风险（2026-12-05）
- 只读检查data分支2026-12-03竞价样本：字段含09:15–09:25分钟OHLC/量额/最新价；该样本09:25行成交量/额为0，09:26补充行有非零量额。此观察仅限单只股票单日，不能推广为通用规律。
- 需要通过多个交易日验证09:25最终撮合价格、09:26补充行量额及其来源时点语义；task1必须区分信号时点、供应商数据到达时点和最终撮合字段。
- 2026-12-03数据质量为73只池中1只完整、1只请求错误、71只未尝试，覆盖率1.3699%，不足以回测。
- 未改data分支文件或内容。详见`docs/AUCTION_0925_MODULE_AUDIT.md`。


## 8.61 09:25竞价数据契约草案建立（2026-12-05）
- 新增`docs/AUCTION_0925_DATA_CONTRACT.md`，将竞价观察记录、时间语义、单位、股票池来源、数据状态/策略状态分离整理为草案。
- 明确区分09:25业务信号时点、供应商source_timestamp及实际available_at；09:26 AKShare补充行在来源级验证前不得映射成09:25 final_match。
- AKShare当前字段与Meoz历史字段不具备直接等价映射；当前全量涨停池与历史回放候选池也不同。未知单位/字段保留UNVERIFIED/UNSUPPORTED，不填造。
- 竞价策略两条买入路径、风控条件、评分维度/权重仍缺可追溯公式；3%仅是用户确认的初始硬门槛。本文为设计草案，不代表生产schema或策略实现。
- task1继续暂停；不调用Meoz付费API、不采集真实行情、不改09:27辅助workflow、不发送邮件、不写data分支。

## 09:26竞价采集层接入现有数据采集架构（2026-12-05）

状态：\`IMPLEMENTED\`（重构分支代码已提交，离线CI待验证）；task1仍为\`TODO_OR_BLOCKED / PAUSED\`。

- 竞价采集属于顶层“数据采集模块”，与日线、股票池、行业/概念等采集业务同级；按现有架构要求，竞价采集模块内部完成获取、标准化、校验和持久化，不拆成多套零散程序。
- 本次扩展既有\`ashare/collectors/auction.py\`，没有重做通用采集基础设施，也没有新建重复采集引擎。
- 用户确认第一阶段使用AKShare 09:26竞价结束后的成交价、成交量作为分析基础。业务时点为09:25，供应商原始时间保留09:26，实际采集/可用时间按运行时记录。
- 原始供应商快照保持原样；新增标准化结果文件\`auction_daily/YYYY-MM-DD_final.csv\`，逐股票池成员记录完整/缺失/异常/未尝试状态。
- 09:26行\`收盘\`与\`最新价\`不一致时标记异常，不静默选择；竞价涨幅按竞价价格相对前一交易日收盘价计算。
- 成交量单位记录为手；成交额单位暂标\`UNVERIFIED\`。未匹配量/方向、虚拟撮合价量明确标记为当前数据源不支持，不允许推算。
- 重试不能用缺失/异常结果覆盖已保存的完整标准化记录。
- 新增离线测试，但尚未取得CI结果；不把代码提交等同于测试通过。
- 未改main、data分支、09:27辅助workflow、Runner、云端正式数据或邮件链；没有触发真实采集。
- 后续仍需分别完成竞价分析/策略、独立评分、报告和编排；两种买入策略完整条件不得自行编造。09:27辅助采集workflow保持原状，task1不恢复。

## 09:26竞价采集主数据完整性门槛（2026-12-05）

- 09:26标准化结果是第一阶段竞价主数据，采集成功要求股票池全量COMPLETE。
- 09:15—09:25分钟行仅作补充原始审计数据，不作为主数据成功门槛；完整09:26结果不得被分钟快照缺失阻断。
- 缺失、异常、源错误、未尝试均记入全池CSV并使主数据采集状态为PARTIAL。
- 空响应不得清空已有原始文件；完整标准化记录不得被不完整重试覆盖。

## 8.62 删除未确认的盘中快照与科创板全日5分钟旧工具流（2026-12-05）

- 用户明确要求完全删除“盘中行情快照”程序，以及科创板全日5分钟采集的两套旧程序/工具流；这两项均不属于当前三条正式定时任务的已确认需求。
- 已从main、task/afternoon-1440-strategy、refactor/quant-research-architecture、task/auction-pool-limit-price-rounding四个相关分支删除对应代码与workflow：
  - 盘中快照：`ashare/collectors/intraday_snapshot.py`、`fetch_intraday_snapshot.py`、`tests/unit/test_intraday_snapshot.py`。
  - 科创板全日5分钟：`star-5min-baostock-daily.yml`、`five_minute.py`、`star_five_minute.py`、`five_minute_source_comparison.py`、采集/比对入口、供应商探测脚本及对应单元测试。
- 保留14:40策略所需的尾盘目标5分钟K线采集逻辑；本次没有删除14:40目标时段采集，也没有改动09:26竞价采集、日线采集或市场上下文采集。

- 补充清理：四板块5分钟供应商探测脚本`probe_baostock_5min.py`、`probe_eastmoney_5min.py`、`probe_mairui_5min.py`一并删除；它们属于旧5分钟数据源探测工具，不是14:40正式目标K线采集。
- 保留已归档的历史JSON/CSV/报告和Git提交历史；未删除data分支、云端数据、Runner资产或任何历史数据文件。
- 删除提交仅改变上述四个代码分支；未触发任何workflow、采集、扫描、报告、回测、优化或邮件。后续应以当前分支head为准继续核对调用链，不得重新引入这两套旧工具流。


## 8.63 ashare业务闭环与仓库外业务依赖收敛（用户确认，2026-12-05）

状态：`CONFIRMED_REQUIREMENT`；后续架构建设必须遵循。

- 继续完善 `ashare/` 内的完整业务系统；最终所有核心业务实现、业务规则、数据处理、分析、策略、回测/优化计算、报告内容和业务调用协调均由 `ashare/` 内对应模块承载。
- 开发或迁移时，只要发现 `ashare/` 调用了目录外的业务脚本/模块，必须核实其职责并处理：①按完整业务功能迁入 `ashare/` 对应目录；②将混合脚本拆分后，把各业务能力分别放入对应模块/层；③确有必要时调整调用入口或workflow，使业务执行改由 `ashare/` 内模块完成。不得把根目录旧脚本作为新架构的长期业务依赖。
- 共享技术能力只有在多个业务模块确实复用时才抽取；不为形式完整新建重复基础设施，不改变已确认的策略、数据口径、字段、时点、任务时间及运行行为。
- 根目录可保留非业务基础设施：项目配置/依赖、文档、测试、数据资产目录、GitHub workflow、必要维护脚本，以及迁移期间尚未退役的薄CLI兼容入口。它们不应承载核心业务规则或被ashare业务模块反向依赖。
- workflow仅负责触发、传参、运行环境和既定步骤衔接；核心业务调用统一进入 `ashare/`。不得为目录整齐而改变三条正式定时任务的职责、时间或启停状态。
- 旧根目录业务入口须先迁移其实现和所有调用方，再验证新调用链；确认不再被正式workflow/程序调用后，按已确认的legacy独立仓库封存政策处理。不得批量删除、覆盖或移动数据资产、历史文件、Runner资产或原始Git历史。
- 本次实施以最新 `main` 为基线。PR #16 已于2026-12-05合并；此前“PR #16仍为Draft”的历史记录不再代表当前状态。后续工作在短期分支 `refactor/ashare-business-system` 进行，验收后再按PR流程进入main。
- 当前main基线：`08b6028924c04c6c6c8e4e4b98da7cecf13ba8d3`。本次只登记架构约束并建立工作分支；未改动生产workflow、data分支、云端数据、Runner或正式任务状态，未触发采集、扫描、回测、优化或邮件。


## 8.64 定时任务2采集职责回归ashare（2026-12-05，离线验证待执行）

- 以main已合并的14:40扫描模块为基线，发现 `ashare/scanners/afternoon_1440.py` 仍直接请求Tencent目标5分钟K线、解析原始行，并直接请求Tencent日线图表数据；同时通过根目录 `storage_paths.py` 兼容门面读取存储路径。
- 已在短期工作分支 `refactor/ashare-business-system` 将两类Tencent数据获取/行解析迁入 `ashare/collectors/afternoon_1440.py`，endpoint/header/timeout集中使用 `ashare.providers.tencent`；scanner改为消费collector结果，并直接导入 `ashare.storage.paths`。
- 保留原请求参数、超时、响应字段、原始行异常计数、K线排序、图表日期截止/三个月窗口/至少30条数据门槛及MA5/10/20/60计算；不改14:40目标bar选择、策略条件、量纲换算、候选和报告。
- 新增collector离线mock测试，覆盖时间格式、5分钟行解析/坏行计数及图表日线窗口。代码已提交，测试尚未执行；不得标记验收通过。
- 本次不修改正式workflow、根目录生产入口、config.json、data分支、云端数据或Runner；未触发行情请求、扫描、报告、邮件或其他正式任务。


## 8.65 云端数据唯一运行落点与分支/工作流收敛（用户确认，2026-12-05）

状态：CONFIRMED_REQUIREMENT；本节覆盖此前允许未来运行数据写入GitHub仓库data目录/分支的旧设计，但不覆盖历史资产永久保留规则。

### 数据保存边界
- 未来新增的行情数据、股票池快照、采集原始数据、标准化数据、扫描结果、报告、回测结果、优化实验和运行日志，统一保存在腾讯云正式数据/运行目录；日常业务不得将这些运行数据提交到GitHub。
- GitHub只保留业务代码、配置、依赖、必要文档、测试、工作流和版本管理内容。仓库根目录data/不再作为正式运行数据目录，也不得作为生产数据读取fallback。
- 现有GitHub data分支、各分支历史数据文件、历史报告、manifest和提交记录继续永久保留；这是历史资产保护要求，不代表未来继续向GitHub写入新数据。
- data/boards/当前仍有四板块股票池目录；须先确认全部调用方已切换至云端ASHARE_DATA_ROOT、离线测试改用临时fixture、生产workflow无GitHub数据写入，再移除新主项目对仓库data/的运行依赖。不得删除历史data分支或既有历史资产。
- 云端路径缺失时生产运行应明确失败，不得静默退回GitHub仓库数据；本地测试通过临时目录/fixture注入数据。

### 分支治理
- main是唯一正式代码、配置和正式workflow来源。
- 架构重构阶段只保留一个当前活动的短期集成分支（当前为refactor/ashare-business-system）；完成验收并进入main后结束该分支的开发用途。
- data是历史数据资产分支，永久保留，不参与代码PR或代码发布。
- task/afternoon-1440-strategy目前仍被14:40正式workflow作为code_ref引用；在扫描器和全部依赖迁回main的ashare/、workflow切换并验证前，必须保留。
- 不再为单次数据回补、单次扫描、单次测试或单次运行创建长期分支。一次性任务通过手动workflow参数、云端独立工作目录及run_id/experiment_id隔离。
- 其余历史分支先按正式调用依赖、历史代码、一次性运行产物、可归档分类盘点。未确认分支用途、数据资产和Git历史保护方式前，不批量删除、不重置、不合并。

### 工作流治理
- workflow数量不等于业务模块数量；多个workflow可以调用同一套ashare模块。workflow只负责触发、环境、参数和调用顺序。
- 优先保留三条正式日常任务的既定职责与时序；10:00股票池刷新作为支持性维护任务；历史回补、历史回放、优化和诊断均按需手动触发，不因代码push自动启动。
- 四板块采集共用ashare内同一业务实现，通过板块参数表达差异。只有确有独立时点、资源隔离或并行执行需要时才保留多个薄workflow入口，不复制采集/分析代码。
- 两个_cloud-* workflow作为共享运行环境/启动模板可复用；不为每个业务层或每个板块重复建设bootstrap。
- 当前main盘点到26个workflow文件（含共享bootstrap、正式任务、支持性维护、手动回补/研究、历史验证等）；逐项审查触发器和调用方后再合并/停用/归档。不得因数量多就直接批量删除或改变正式任务状态。
- 已发现部分历史回补/研究workflow仍含push触发定义；在完成触发器、权限、写入路径和调用方审计前，不得把它们当作当前正式任务，也不得擅自启用或删除。

### 本次盘点证据
- main当前列出27个分支、26个.github/workflows/文件；其中包括main、data、当前架构分支、14:40策略兼容分支及多个历史/任务分支。
- 根目录data/目前包含boards/{main_sh,main_sz,chinext,star}四个板块目录；云端规范股票池已在既有台账中确认存在。
- PR #18离线验证Run 47527965214失败原因已定位为新增测试使用了不存在的2026-11-31日期（测试构造错误，不是生产采集失败）。已修正测试日期并恢复Tencent原有完整User-Agent；修复后验证尚待新Run确认。
- 本轮未删除分支、workflow、仓库data/目录或任何历史数据；未修改main、data分支、正式workflow触发器或云端资产。


## 8.66 15:30日线业务迁入ashare（2026-12-05）

- 已将15:30逐股分析与A/B形态、收盘涨停交集判断迁入\`ashare/analysis/daily_close.py\`；该模块只消费传入的日线数据和参数，不发起网络请求、不读写文件、不生成报告或发送邮件。
- 已将15:30流程入口迁入\`ashare/scanners/daily_close.py\`：负责读取规范股票池和云端日线文件、组织沪深主板候选与全量结果、调用报告模块并保存结果。存储路径直接使用\`ashare.storage.paths\`。
- 四板块日线采集继续复用既有\`ashare/collectors/daily.py\`，未复制采集实现；15:30 workflow改为通过\`python -m ashare.collectors.daily\`调用四板块采集，并通过\`python -m ashare.scanners.daily_close\`调用扫描入口。
- 根目录\`fetch_board_history.py\`和\`scan_four_boards_daily_close.py\`保留为兼容CLI/旧测试导入入口，不再承载业务实现；15:30 workflow不再调用它们执行正式业务。
- 保留原策略参数、主板范围、A/B形态、收盘涨停交集、独立全量涨停池、CSV字段、报告内容、邮件附件/图表、云端输出路径和错误退出行为；本次仅调整业务代码归属与workflow调用模块，不改变schedule、任务时间、数据范围或真实执行状态。
- 15:30 workflow改动仅在开发分支；未触发workflow、未运行真实采集/扫描/报告/邮件，未改main/data分支或云端资产。
- 待当前PR离线CI验证完成后，才能登记迁移验收通过。


## 8.67 09:25竞价链分层盘点与安全接线（2026-12-05）

- 现有采集层：\`ashare/collectors/auction.py\`，负责前一交易日沪深主板收盘涨停池、09:26来源行采集、标准化结果和质量报告；本次不重写采集器、不触发采集。
- 现有分析层：\`ashare/analysis/auction.py\`保留前一日特征构造；\`ashare/analysis/daily_close.py\`负责复用既有15:30 A/B与收盘涨停判断。两者不执行网络采集或邮件发送。
- 现有策略层：\`ashare/strategies/auction.py\`已实现09:25/09:26来源契约、前一日涨停池匹配、3%竞价涨幅硬门槛、A/B策略与普通涨停策略的适用范围区分；买入/风险条件和独立评分明确为\`NOT_CONFIGURED\`，不能把3%门槛通过等同买入。
- 本次新增\`ashare/scanners/auction.py\`，负责读取已保存的竞价池与标准化结果、复用前一日分析、连接两种策略并保留每只股票的数据/策略状态；缺失标准化记录按MISSING纳入全池结果。
- 本次新增\`ashare/reporting/auction.py\`，负责全池CSV、JSON摘要和报告正文文件；报告正文只展示可执行买入推荐。当前策略买入规则未配置，因此不会生成推荐，正文明确说明原因；CSV保留所有股票和失败原因。
- 竞价扫描器只读取既有云端数据，不调用AKShare，不发送邮件，不设置schedule，也不启用task1。任务1仍保持暂停。
- 新增离线测试覆盖全池报告不漏股票、策略未配置时不误报推荐、竞价采集/分析/策略/报告模块的连接；等待当前PR CI验证。
- 本次没有改变竞价采集对象、09:25业务信号/09:26来源时点、3%门槛、策略分支、评分公式或任何正式任务状态。


## 8.68 四板块日线采集调用统一（2026-12-05）

- 四板块共用实现已存在于\`ashare/collectors/daily.py\`，板块差异仅通过BOARD参数传递；不再复制四份采集业务逻辑。
- 15:30四板块流程已通过循环依次调用\`python -m ashare.collectors.daily\`。
- 四个单板块手动入口（沪主板、深主板、创业板、科创板）共同调用\`_cloud-runner-bootstrap.yml\`；本次将该共享调用模板改为直接编译并运行\`ashare.collectors.daily\`，不再执行根目录兼容脚本。
- 保留各入口原有板块参数、手动触发方式、并发组、云端路径、历史天数及runner配置；没有改变定时任务或增加workflow。
- 根目录\`fetch_board_history.py\`保留兼容用途，不再是正式四板块采集调用链的执行入口。
- 本次只调整开发分支共享调用模板，未触发任何板块采集或正式workflow；等待离线CI验证。


## 8.69 历史回补切换至ashare与云端（2026-12-05）

- 已确认历史回补业务实现已迁入\`ashare/collectors/daily_backfill.py\`、\`ashare/collectors/market_context.py\`和\`ashare/orchestration/historical_backfill.py\`。
- 开发分支中的\`market-context-history-backfill.yml\`已改为仅\`workflow_dispatch\`手动触发，使用云端runner与\`ASHARE_DATA_ROOT\`，直接调用\`python -m ashare.orchestration.historical_backfill\`。
- 删除了该workflow原有的push触发、ubuntu临时runner、checkout测试分支、向GitHub data目录提交/推送数据的步骤；权限改为contents:read。
- 历史回补数据、市场上下文、诊断报告由ashare模块写入云端正式数据/运行目录；不再写入或推送GitHub data分支。
- 仅修改开发分支workflow，未触发历史回补，未访问/修改云端数据或data分支；root旧脚本\`collect_market_context_history.py\`暂时保留，待剩余调用方核对和legacy归档阶段处理。


## 8.70 云端数据路径与根目录data依赖审计（2026-12-05）

- 已检查当前ashare业务模块：行情日线、竞价、历史回补、市场上下文、股票池和扫描模块均通过\`ashare.storage.paths\`获取数据根目录；云端运行时\`ASHARE_DATA_ROOT\`缺失或目录不存在会明确失败，不回退到GitHub checkout。
- 竞价collector不再接受旧\`DATA_ROOT\`环境变量覆盖，统一使用\`ashare.storage.paths.data_root()\`，避免生产环境绕过唯一云端路径配置。
- 15:30、四板块日线、10:00股票池刷新、14:40和创业板缺口修复等云端workflow均显式设置\`ASHARE_DATA_ROOT\`；四板块日线及历史市场上下文回补已改为调用ashare模块。
- 历史市场上下文回补旧根脚本\`collect_market_context_history.py\`已不再由其workflow调用；一次性初始化脚本\`initialize_history.py\`没有发现当前workflow调用，二者仍保留待legacy归档。
- 当前根目录\`data/\`在代码分支只含四板块目录及\`.gitkeep\`，没有业务数据文件。本次将\`data/\`加入.gitignore，防止本地/误操作生成的运行数据被提交；不删除已跟踪占位文件，不影响永久保留的GitHub data历史分支。
- 尚待处理的GitHub运行数据写入旧workflow包括：半年度四板块回补链、Hybrid V2/V3回放优化、THS备用源采集。它们仍引用旧分支/checkout并向GitHub分支推送数据，不能继续作为未来正式执行入口；须先迁移到ashare云端研究/回补模块，再逐项停用或归档。当前未触发或删除这些workflow。
- 根目录\`scan_four_boards_afternoon.py\`仍是14:40 workflow在\`task/afternoon-1440-strategy\`分支上的调用入口；根目录\`repair_chinext_history_gaps.py\`仍是手动缺口修复workflow入口。它们是后续业务迁移/legacy归档的明确依赖，暂不删除。
- 根目录\`scan_star_afternoon.py\`是旧STAR 5分钟扫描程序；当前workflow仅把它列为chart-validation的push路径过滤条件，实际执行的是\`validate_daily_chart.py\`，没有workflow直接运行该扫描程序。待最终确认历史用途后可随旧盘中工具一起归档，不恢复其执行。
- 本次仅更新开发分支的忽略规则、竞价路径统一和台账；未删除根data目录/历史资产，未修改main/data分支，未触发真实任务。


## 8.71 工作流触发器与分支依赖第一轮收敛（2026-12-05）

- 代码push不应启动迁移、历史回补、回放、优化或备用源研究任务。本轮仅调整开发分支的触发器，不运行这些workflow。
- 已移除以下workflow的push自动触发：cloud-migration、half-year-star、half-year-main_sz、hybrid-daily-v2-replay、market-context-source-audit、ths-board-akshare-only、ths-board-source-failover。
- cloud-migration-resume由仅push触发改为workflow_dispatch手动触发；hybrid-daily-v3-optimization由workflow_run自动接续改为workflow_dispatch手动触发，避免历史数据回补结束后自动启动优化。
- half-year四板块历史回补链仍保留STAR手动入口及其后续workflow_run串行接续；本轮只移除其push入口，没有更改历史任务代码、目标分支或运行参数。
- 上述旧workflow的部分执行步骤仍会向GitHub test/main分支提交历史数据或研究结果；在迁移至ashare云端研究/回补模块前，不得手动触发它们。本轮只切断代码push/自动接续，不代表这些旧执行体已经完成云端迁移。
- 分支当前共27条。已确认的关键引用：main为正式基线；data为永久历史资产；refactor/ashare-business-system为唯一当前架构开发分支；task/afternoon-1440-strategy仍被14:40正式workflow的code_ref引用；test/star-60session-100pct仍被半年度历史回补链checkout；test/ths-source-failover仍被THS备用源workflow checkout；dev/phase-gated-afternoon-1440保留历史Meoz/策略来源代码追溯。
- 其余历史分支（analysis、cleanup、develop、diagnostic、fix、integrate、ops、旧refactor、report、run、task、runner、strategy-dev、test等）尚未逐一完成代码/资产/PR/提交历史审计；不得批量删除。
- 仍保留的正式时序：14:40和15:30日常workflow、10:00股票池刷新；四个单板块手动更新、创业板缺口修复和历史回补均为支持/手动入口。没有更改正式schedule、runner、板块参数或任务启停状态。
- 本轮未合并PR、未删除任何分支/workflow、未触发数据采集/回测/优化/邮件，未修改main、data分支或云端资产。


## 8.72 采集层全任务盘点与分层迁移顺序确认（2026-12-05）

- 用户确认后续按层顺序重构：先完整厘清采集层任务并将业务代码独立归位到`ashare/collectors/`，再依次处理数据分析层、量化层、通知层、回测层；每层完成调用链迁移和离线验收后再进入下一层。
- 新增`docs/COLLECTION_LAYER_INVENTORY.md`，盘点四板块日线、股票池刷新、14:40目标bar、09:26竞价、行业/概念/资金流、历史日线回补、创业板缺口修复、一次性旧初始化，以及历史研究/诊断workflow中的采集依赖。
- 盘点确认：14:40 collector目前只有底层请求/解析函数，股票池读取、并发采集、目标bar识别、采集统计和落盘仍在scanner；正式workflow仍checkout旧分支并运行根目录入口，未完成迁移。
- 盘点确认：股票池刷新业务虽已在ashare，但位于`ashare/universe/refresh.py`，并且两个workflow仍调用根目录薄入口；后续需将外部数据采集职责归入collector，保留纯领域规则在universe目录。
- 盘点确认：创业板缺口修复业务仍在根目录`repair_chinext_history_gaps.py`，手动workflow仍调用旧脚本；需迁入`ashare/collectors/daily_repair.py`。
- 盘点确认：09:26竞价collector和兼容入口存在，但当前GitHub workflow目录没有可确认的调用者；仓库外任务触发方式/运行状态待核实，不擅自新增或恢复09:27辅助采集。
- 盘点确认：行业/概念/资金流历史采集已在ashare并由手动历史回补workflow调用；当前未发现每日增量workflow。若14:40分析要使用当日板块/概念强度和资金流，需先补齐时点和日常采集闭环。
- 半年度回补workflow仍checkout旧测试分支并运行旧采集入口；它们属于按需历史回补，须单独迁入ashare云端，不与日常采集混合。
- 本次仅新增采集层盘点文档和台账记录；没有改采集业务代码、正式workflow、任务schedule、main/data分支或云端数据，没有触发真实采集、分析、回测、邮件。


## 8.74 采集层第一批代码按职责归位（2026-12-05）

- 新增`ashare/collectors/universe.py`，承接股票池外部采集、校验和持久化；新增`ashare/universe/rules.py`保存纯板块映射、板块列表和最低数量规则。
- `ashare/universe/refresh.py`保留为兼容门面，现有导入契约不变；根目录`refresh_four_board_universe.py`仍是薄兼容入口，不承载业务实现。
- 将创业板历史日线缺口修复完整实现迁入`ashare/collectors/daily_repair.py`，把存储依赖改为`ashare.storage.paths`；根目录`repair_chinext_history_gaps.py`收敛为薄兼容CLI。
- 两个股票池workflow改为直接调用`python -m ashare.collectors.universe`；创业板缺口修复workflow改为直接调用`python -m ashare.collectors.daily_repair`。保持原schedule、手动触发、runner、环境参数、板块和业务规则。
- 新增缺口修复数据校验的离线单元测试；当前仅代码提交，CI待确认。未运行真实采集、股票池刷新、历史修复或任何正式workflow。


## 8.75 市场环境采集源切换至同花顺（2026-12-06，北京时间）

- `CONFIRMED_REQUIREMENT`：用户确认东方财富连续两次连接失败后，行业/概念市场环境采集改用同花顺；四板块日线采集与1+4编排不变；不采集板块资金流。
- `VERIFIED_EXECUTION`：1+4 Run [47592267378](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47592267378) attempt 2 已完成：market-context 失败，沪主板、深主板、创业板、科创板四个独立日线任务全部成功，analyze-and-report 因依赖失败跳过。日志确认代理连接 `push2.eastmoney.com` 被远端断开。
- `IMPLEMENTED`：开发分支新增 `ashare/collectors/market_context_ths.py`，使用 AKShare 的 THS 行业/概念列表及指数日线接口；当前成分快照从 THS 板块详情页读取。兼容入口 `ashare/collectors/market_context.py` 转为 THS facade。
- `IMPLEMENTED`：市场环境数据目录切换为云端 `market_context/ths_sectors/`；原 `eastmoney_sectors/` 数据不删除、不移动、不覆盖。分析层默认读取THS目录；保留既有字段契约，THS未提供的换手率和来源时间戳写为null；涨跌幅/振幅基于连续收盘值计算。
- `IMPLEMENTED`：增加 `akshare>=1.18.0` 依赖；更新市场环境数据字典及离线测试；市场环境任务只有在板块日线和当前成员快照均完整时才返回成功。当前成员快照明确标记非历史成员，不得回填历史。
- `TODO_OR_BLOCKED`：本次只完成代码迁移，尚未在腾讯云Runner实际调用同花顺接口。必须以迁移后首次真实1+4运行结果确认THS反爬Cookie、行业/概念列表、历史日线、当前成员快照、字段覆盖率和耗时；在此之前不得标记数据源迁移验收完成。
- 代码分支：`refactor/ashare-business-system`；主实现提交 `482d388dca8ded0f24262273d9a472519f1b1551`，解析与重试加固提交 `46f37bc67c1d4d790b6a93361a1043f8c781b180`。本轮不合并PR、不修改main/data分支、不触发真实采集、不更改四个日线任务、不触碰云端或GitHub历史数据。


## 8.76 历史市场环境回补入口同步切换THS（2026-12-06，北京时间）

- `IMPLEMENTED`：历史回补编排器 `ashare/orchestration/historical_backfill.py` 已同步改用THS市场环境采集，不再要求板块资金流PASS；验收条件改为股票日线、THS板块日线及当前成分快照均完整。
- `IMPLEMENTED`：根目录旧入口 `collect_market_context_history.py` 已收敛为兼容CLI，委托给ashare历史回补编排器，不再保留独立东方财富采集实现。
- `IMPLEMENTED`：东方财富旧source-audit模块明确标记为历史诊断用途，不属于生产采集链；生产采集统一走THS collector。
- 离线历史回补编排测试同步更新；不触发历史回补，不修改任何历史数据文件。


## 8.77 清除东方财富生产迁移遗留代码（2026-12-06，北京时间）

- `CONFIRMED_REQUIREMENT`：用户明确要求同花顺实测，并删除东方财富相关代码。
- `IMPLEMENTED`：从当前开发分支删除废弃的东方财富只读数据源审计workflow、审计模块、根目录审计入口、旧STAR东方财富端点对照脚本及其专属单元测试。
- `PRESERVED`：不删除Git历史中的旧代码记录，不删除`eastmoney_sectors/`历史数据、不修改data分支，不删除历史诊断输出/报告文件；保留台账中的东方财富连接失败证据。
- `LIVE_TEST_PENDING`：当前可用GitHub连接器支持读取/提交仓库及读取Actions，但不提供workflow_dispatch写操作；不能通过重跑旧run验证新SHA。需通过新SHA的1+4 workflow_dispatch在腾讯云Runner执行，才算真实THS验收。不得将旧run或离线测试冒充实测。
- `CI_BLOCKED`：本次清理提交触发PR #18的GitHub Actions validate（Run 47599257903），在全仓compile阶段失败，错误为既有`replay_hybrid_55day.py:100`缩进错误；storage contract tests因此跳过。该文件未被本次提交修改，属于既有阻塞，不能据此判定THS collector本身失败。
- 最新清理提交完成后核对：生产采集/分析/历史回补入口应仅引用THS；剩余`eastmoney`字符串只允许出现在历史决策/故障说明或保留的旧数据资产说明中。


## 8.78 市场环境采集去重与日内快照复用优化（2026-12-06，北京时间）

- `CONFIRMED_REQUIREMENT`：市场环境采集保留行业/概念完整分类、指数日线及当前成分股关系；分类主表和当前成分股快照改为每日一次，供0926/1440/1530三个时点共用；板块指数日线仍按时点分别采集。
- `IMPLEMENTED`：THS collector先读取当日共享行业/概念主表，已存在且结构有效时不重复请求分类列表；否则获取并保存当日共享主表。
- `IMPLEMENTED`：成分股快照统一写入`members/current_YYYY-MM-DD.csv`。首次时点抓取各板块成分；后续时点复用已存在板块，只对尚未覆盖的板块补采。快照仍标记`historical_membership=false`，不用于伪造历史成员。
- `IMPLEMENTED`：指数日线仍分别写入`daily/YYYY-MM-DD_0926.csv`、`_1440.csv`、`_1530.csv`，不合并时点数据；分析层改为读取每日共享主表和成分快照，以及指定版本的日线文件。
- `IMPLEMENTED`：审计报告增加分类缓存命中、成分股复用数、当次抓取数和缺失数，便于区分真正采集与复用。
- `TEST_ADDED`：增加离线测试，验证0926首次抓取、1440复用同日成分/分类，且两份时点日线仍分别保存；更新分析层和数据字典路径。
- 本次仅修改开发分支代码、测试和文档；不触发真实行情采集，不改四板块个股任务、正式schedule、云端数据、main或data分支。待CI通过后再进行真实采集耗时比较。


## 8.79 市场环境旧快照读取兼容（2026-12-06，北京时间）

- `IMPLEMENTED`：分析层优先读取新的每日共享行业/概念主表与成分快照；若历史日期只有旧版按时点命名的主表/成分文件，则回退读取对应版本旧文件。
- `TEST_ADDED`：增加旧版快照读取测试，确保本次目录结构优化不破坏既有历史数据分析；旧文件不迁移、不覆盖、不删除。
- 当前开发分支最新提交：`37b836a5eaa863d5d27883ae9046a2122098417c`。CI待新SHA验证；真实THS采集及优化前后耗时对比仍待腾讯云Runner执行。


## 8.80 THS行业/概念成分股改为每周独立采集（2026-12-06，北京时间）

- `CONFIRMED_REQUIREMENT`：用户将行业/概念成分股采集频率由每日一次调整为每周一次；原因是成分关系变化不频繁，当前全量THS详情页抓取耗时较长。每日09:26、14:40、15:30的行业/概念指数数据仍按各自时点独立采集、独立保存。
- `IMPLEMENTED`（开发分支）：新增独立的每周成分股快照采集方法，路径为`market_context/ths_sectors/members/weekly_YYYY-Www.csv`；仅当本ISO周尚无完整快照时才请求THS成分表。只有所有行业/概念板块均成功返回成员时才发布完整周快照；部分失败只生成诊断，不覆盖最近成功快照。
- `IMPLEMENTED`（开发分支）：每日指数采集只读取最近成功的周快照，不再调用成员详情接口；兼容读取旧`current_YYYY-MM-DD.csv`快照，避免迁移时丢失可用成员数据。
- `IMPLEMENTED`（开发分支）：15:30的1+4工作流新增独立`market-members-weekly`任务，作为每日市场指数采集的前置任务。任务每天启动时先检查本ISO周是否已有完整快照；若已存在则快速复用，不重新抓取；若尚无完整快照则执行一次全量采集。四板块个股日线任务及15:30 schedule不变。
- `TEST_ADDED`：增加周快照只采集一次、同周后续执行跳过、日内指数采集复用周快照且不触发成分股抓取的离线测试。
- 本次仅改开发分支代码、工作流和文档；不改main/data分支，不触碰云端数据资产，不取消或中止当前已运行的旧SHA任务。当前正在执行的旧版本任务仍可能继续耗时；新逻辑只有在新SHA被Runner实际执行后才生效。
- `LIVE_TEST_PENDING`：代码提交不代表THS真实采集已验证。仍需新SHA的云Runner执行确认周快照完整性、成员数量、采集耗时，以及日常指数任务不再调用成员接口。PR #18保持原状态，未合并main。


## 8.81 THS成分股与指数采集模块拆分、访问熔断（2026-12-06，北京时间）

- `CONFIRMED_REQUIREMENT`：成分股每周更新一次；行业/概念指数继续按09:26、14:40、15:30分别采集、分别保存。四板块日线采集、1+4整体职责和现有正式时点不变。
- `IMPLEMENTED`（开发分支）：将THS指数取数实现拆至`ashare/collectors/market_context_index_ths.py`，将每周成分股抓取、快照与成员版本读取拆至`ashare/collectors/market_context_members_ths.py`；`market_context_ths.py`保留共同初始化、分类主表及采集编排，并通过mixins复用两个独立模块。
- `IMPLEMENTED`（开发分支）：成分股采集遇到HTTP 401/403立即停止，不再对明确的授权/访问拒绝重试；HTTP 429作为限流立即停止；其他连续三次板块采集失败也触发熔断。诊断记录HTTP状态、失败URL、异常类型、已尝试/已完成/未处理板块数量和熔断原因。
- `IMPLEMENTED`（开发分支）：熔断或部分失败时不写入新的周度完整快照，保留上一份完整快照供指数分析使用。成功生成完整周快照后，与上一份完整快照对比并保存本地调入/调出差异文件；首次全量快照只建立基准，不把全部股票误记为新增。
- `SOURCE_LIMITATION`：目前公开可查的AKShare同花顺接口没有确认可直接读取通用行业/概念板块成分股变更日志的原生接口。当前每周任务仍需获取完整周度快照，差异文件是本地比较产生，不是同花顺官方变更日志，也不减少本周全量网页请求量。iFinD的板块/成分数据能力是否包含可用的增量变更函数，仍需核实具体函数、账号权限及云端鉴权配置；未确认前不伪装成原生增量。
- `VALIDATION_PENDING`：新增403立即熔断单元测试；最新PR验证需检查本次新增模块和测试。真实THS接口仍未在腾讯云Runner新SHA上实测；不能将离线测试或旧SHA运行结果视为真实数据源验收。
- 本轮仅在`refactor/ashare-business-system`开发分支修改代码和台账；不合并main、不修改data分支、不删除或覆盖任何历史数据，不主动触发1+4或云端采集，不更改四板块日线任务及正式schedule。


- `IMPLEMENTED`（补充）：同样的401/403/429即时熔断已应用于指数逐板块循环；连续三次其他采集异常也停止后续板块。熔断时不发布本次不完整的指定时点指数CSV，并在诊断中记录已尝试、已完成、未处理板块数。
- `TEST_ADDED`（补充）：增加指数403熔断测试，验证只尝试首个板块、不写入不完整的1530版本文件；成分股403测试验证保留上一份完整周快照。


## 8.82 成分股更新时点独立于每日指数采集（2026-12-06，北京时间）

- `CONFIRMED_REQUIREMENT`：成分股独立每周更新；指数仍按09:26、14:40、15:30各自采集。两类数据不再共用同一个每日工作流触发点。
- `IMPLEMENTED`（开发分支）：新增`.github/workflows/ths-members-weekly.yml`，每周一北京时间08:30（UTC 00:30）在云Runner更新成分股，另保留手动触发入口。该时间安排在当日09:26指数采集之前，使当日三个指数版本可读取最新周度成员快照。
- `IMPLEMENTED`（开发分支）：从每日15:30四板块日线工作流中移除成分股更新job；15:30指数任务不再等待或触发成分股采集，只读取最近一份完整周度成员快照。每日15:30原schedule、四板块日线job和分析报告依赖保持不变。
- `VALIDATION_PENDING`：新workflow与日常workflow改动等待PR验证；未触发新workflow或真实云端采集。若周度更新失败，旧完整成员快照继续保留；若此前从未建立完整快照，则市场环境分析应明确报告成员数据缺失，而不是伪造完整数据。


## 8.83 THS拒绝访问原因诊断字段补充（2026-12-06，北京时间）

- 成分股和指数两个独立采集模块的失败报告补充HTTP状态分类：401鉴权/会话拒绝、403访问拒绝或反爬、429频率限制、5xx上游服务错误，其余归为网络或解析错误。
- 记录安全的响应头白名单（server/content-type/retry-after/x-cache/via/date/location）及最多300字符响应正文片段；不记录Cookie、Set-Cookie或鉴权令牌。用于下一次真实云Runner运行时区分反爬页面、权限拒绝、限流和接口异常。
- 新增测试断言403被分类为access_denied_or_anti_bot；真实原因仍需新版本运行日志中的响应信息确认。


## 8.84 指数采集流水线完整归位与独立编排（2026-12-06，北京时间）

- `IMPLEMENTED`（开发分支）：将指数逐板块请求、标准化、涨跌幅/振幅计算、熔断诊断和按时点CSV落盘整体迁入`ashare/collectors/market_context_index_ths.py`的`collect_index_data`；不再只拆分底层单板块请求函数。
- `IMPLEMENTED`（开发分支）：`market_context_ths.py::collect`收敛为协调入口：分类主表读取、按需调用周度成分股collector、读取最近完整成员快照、调用独立指数collector、汇总报告。日常时点采集显式传`collect_members=False`，不触发成员抓取。
- `IMPLEMENTED`（开发分支）：历史市场上下文回补调用`collect`默认成员刷新时，也会委托独立周度成员collector，不再在指数逐板块循环中同步抓取成员。
- `TEST_STATUS`：独立py_compile在中间提交上通过；首次聚焦单测暴露旧测试仍假设指数时点内抓取成员、固定/tmp缓存污染和fixture缺少标准化trade_date等问题。已修正测试契约和fixture；最新分支完整聚焦测试仍待Actions队列执行，不得标记通过。


---

## 2026-12-06：市场数据采集重构（Sina 主数据源，双任务拆分）

### 目标架构（本次执行范围）

市场环境采集拆为两个互相独立的任务，不再由一个采集器同时刷新成分股和指数数据：

1. **市场成分股任务**
   - 数据源：新浪财经行业、概念板块。
   - 首次手动执行 market-constituents-baseline，建立行业/概念板块主表及完整成分股基准。
   - 后续 market-constituents-weekly 仅在每周最后一个交易日收盘后执行；通过 BaoStock 交易日历判断，不假设周五必然是最后交易日。
   - 新浪未发现可依赖的原生变更日志接口，因此每周重新读取当前板块成员关系，再与上一个完整快照比较，生成新增/移除 delta。这是全量读取、增量维护，不宣称为数据源原生增量接口。
   - 保存不可覆盖的完整周快照、成员变更文件、板块增删改名文件和 manifest；任何板块成员数量不匹配、请求失败或熔断均不发布新快照，保留上一个完整版本。
   - 板块成员数为0时，只有新浪 count 接口明确返回0才标记为 EMPTY_VALID；不能把请求失败当作空板块。

2. **市场指数/板块行情任务**
   - 数据源：新浪行业/概念板块行情接口。
   - 复用最新成分股任务建立的板块主表，不重复采集成分股。
   - 09:26、14:40、15:30分别写入 daily/YYYY-MM-DD_0926.csv、daily/YYYY-MM-DD_1440.csv、daily/YYYY-MM-DD_1530.csv，文件独立、不可互相覆盖。
   - 每个时点只读取板块行情并与最新板块主表对齐；缺失板块、重复板块或关键行情字段缺失时不发布部分快照。
   - 新浪该板块聚合接口提供公司家数、平均价格、涨跌额、涨跌幅、总成交量、总成交额及领涨股字段；不提供标准指数 OHLC，因此不伪造开高低收、换手率或源端时间戳。

### Sina 接口路径

- 行业板块行情/板块列表：newSinaHy.php
- 概念板块行情/板块列表：newFLJK.php?param=class
- 成分股总数：Market_Center.getHQNodeStockCount
- 成分股分页：Market_Center.getHQNodeData

### 熔断和数据保护

- HTTP 401/403/429立即熔断；其他请求失败最多重试3次，连续失败达到3次后熔断。
- 请求记录包含 URL、HTTP 状态、尝试次数、耗时和错误。
- 数据完整性门槛为100%；不以部分数据更新正式快照。
- 原有 THS 文件和历史数据保留；旧 THS 周任务改为仅手动回退，不再定时运行。
- 市场环境正式数据保存在云端 data/market_context/sina_sectors/；诊断报告保存在云端 diagnostics，不回传 GitHub。
- 本次代码仅在 refactor/ashare-business-system 研发分支；PR未合并前不改变 main 上的生产任务。

### 验收状态

- [ ] 新代码单元测试通过
- [ ] 云端只读新浪接口冒烟测试通过
- [ ] 完整成分股基准采集通过（单独手动执行）
- [ ] 三个时点的真实板块行情快照通过
- [ ] 确认后再合并 main 并启用生产计划任务



### 2026-12-06 补充：板块成员全集与可用指数列表必须分开

只读实测发现新浪的不同接口返回范围并不相同，不能把板块行情列表误当成完整成分股分类全集：

- getHQNodes 板块树此前实测为 1,118 个节点：行业 200、概念 918。
- newSinaHy.php 行业行情列表：49 条。
- newFLJK.php?param=industry 行业行情列表：84 条。
- newFLJK.php?param=class 概念行情列表：172 条。

因此当前实现修正为：
- 成分股任务以 getHQNodes 为主建立完整行业/概念成员全集，并将三个行情列表并入主表；每个板块记录 index_available 和 index_source。
- 指数任务只采集新浪确实提供聚合行情的板块；按 index_available 子集做100%完整性检查，不再要求所有成员分类节点都必须有官方聚合指数。
- 仅存在成员关系、没有新浪聚合指数的板块仍保留在成员主表和个股行业/概念映射中，不伪造指数行情。
- 后续冒烟报告必须同时记录完整树节点数、三类行情接口数量、去重后交集/差集；完整成员基准仍需独立全量采集验收。



### 2026-12-06 补充：市场指数任务的独立时点调度

- 09:26、14:40由独立的 market-indices-early-snapshots 工作流触发，分别调用同一个 MarketIndexCollector 的 0926/1440 版本。
- 15:30继续由 daily-close 工作流中的独立 market-context job 调用同一个 MarketIndexCollector 的 1530 版本。
- 14:40扫描任务不再自行发起板块行情采集，只读取已经保存的 1440 快照；避免把14:42才开始的扫描时间误标为14:40数据。
- 三个版本分别保存，互不覆盖。交易日历确认非交易日时跳过，不生成假行情文件。
- 市场指数任务不重新抓取成分股；只读取最近一次完整成员主表，并采集有官方聚合行情的板块。



---

## 8.85 新浪市场采集重构与THS旧代码清理（2026-12-06，北京时间）

- `refactor/ashare-business-system` 当前市场采集代码统一以新浪为唯一当前实现，严格拆成两项职责：成分股/板块分类基准任务、板块行情时点快照任务。09:26、14:40、15:30行情文件独立保存。
- 已清理THS采集实现：删除 `market_context_ths.py`、`market_context_index_ths.py`、`market_context_members_ths.py`；删除THS专属workflow、旧THS单元测试及THS迁移说明；删除THS专用依赖 `beautifulsoup4`、`lxml`、`py-mini-racer`；移除市场源诊断中的AKShare/东方财富板块探测代码。AKShare包依赖仅因独立竞价采集仍使用而保留。
- `ashare/collectors/market_context.py`不再转发THS历史采集；市场分析层不再回退读取THS旧快照。历史THS/东方财富数据目录、历史诊断报告、Git历史均未删除或更改。
- 历史回补编排已从“股票日线+THS市场上下文”拆为股票日线单一职责；workflow更名为 `stock-history-backfill.yml`。市场成分股与行情快照不再进入历史股票日线回补。
- 新浪基准采集加固：成员分页数与独立count接口核对；去重后唯一成员数也必须与count一致；分类树去重键改为板块类型+板块代码。
- **周度原生增量仍未完成**：目前新浪公开成员分页接口没有配置经过验证的变更事件流。为避免违背用户要求，周度全量重扫已在代码中阻断，状态为 `BLOCKED_SOURCE_INCREMENTAL_UNAVAILABLE`；不能把本地快照比较称为源端增量。找到并验证原生变更接口后再接入。
- 当前代码提交属于开发分支；PR #18仍保持Draft/open，不合并main。未触发任何workflow、未执行云端Runner、未采集真实市场数据、未修改data分支或云端历史数据。
- **验证状态**：代码修改已提交；尚未执行全仓编译、单元测试或新浪真实接口验收。必须以新SHA测试结果及100%数据完整性报告分别验收，不能以代码提交代替。


- 验证工作流同步：`.github/workflows/universe-validation.yml`已移除THS安装、编译和测试步骤，改为新浪聚焦单测、只读接口冒烟（失败不阻断离线验证）、当前包编译及全量单测；移除旧SHA专用的全量基准采集步骤。
- GitHub因PR更新自动排队验证：Run `47620159261`使用清理前SHA/旧workflow定义，Run `47620237700`使用Sina-only验证workflow（代码SHA `e21814f8607207b7eedae05e8d06fe07b5efa233`）。截至本记录，两者均为queued，尚无测试结论；没有手动dispatch任何采集workflow。


## 8.89 新浪市场环境架构清理后的验证修复（2026-12-06，北京时间）

- `IMPLEMENTED`：将遗留的THS市场环境分析单测迁移到新浪目录结构，测试使用不可变基准快照（`members/snapshots/<date>_baseline`）、`sector_master.csv`、`members.csv`及独立时点指数文件；不再构造旧THS平铺文件。
- `IMPLEMENTED`：修复日报通知单测的mock边界。SMTP发送函数属于`ashare.notifications.daily_close`，测试不再错误地mock已不负责发送邮件的`ashare.reporting.daily_close`。
- `VERIFIED`：Run [47620570600](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47620570600)（run 647，commit `266edc92b2106898fc05cfce9cc6797aa2d3aa0a`）中，新浪专项单测通过、只读Sina endpoint smoke通过、当前包编译通过、全量`unittest discover`通过。该结果只证明本次代码验证和只读接口冒烟通过，不代表全量基准采集100%完整。
- `DIAGNOSTIC`：前一轮Run [47620296601](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47620296601)的全量测试发现上述3个测试问题，已在本轮修复；此前通过的编译和新浪只读冒烟没有回归。
- `PRESERVED`：仅修改开发分支测试文件和本台账；未触发市场基准/指数/四板块真实采集、回测或报告任务；未修改`main`、`data`分支及云端历史数据；PR #18仍不合并。
- `TODO_OR_BLOCKED`：新浪周度原生增量feed仍未找到并验证，因此weekly成员更新继续保持安全阻断；不得用全量抓取加本地diff冒充原生增量。全量基准首次正式采集仍需单独授权和100%完整性验收。


## 8.90 清除无效本地diff并强化新浪计数异常报告（2026-12-06，北京时间）

- `IMPLEMENTED`：从新浪首次基准采集器删除不可达/误导性的本地成员diff和板块diff计算；基准不再生成`members_delta.csv`、`sector_delta.csv`，manifest不再输出虚假的`changes_added/changes_removed/sector_changes`。原生周度增量仍保持阻断，不以首次全量成员冒充变更事件。
- `TEST_ADDED`：增加回归断言，确认基准manifest明确`source_native_incremental=false`，不包含本地变化计数，也不生成两类delta文件。
- `IMPLEMENTED`：同步清理市场数据字典中的废弃delta文件说明；工作流清单补充当前开发分支新浪任务状态，明确前部旧表格为历史审计快照。
- `LIVE_SMOKE_EVIDENCE`：Run [47620807236](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47620807236)（run 650）完成：新浪专项测试、只读接口冒烟、包编译、全量单测均通过；全量单测161项通过。
- `DATA_SOURCE_WARNING`：该次只读冒烟11次HTTP请求全部200；新浪分类树1118项（200行业、918概念），三组行情列表共305项。行业/概念样本成员分别19/19、97/97匹配；但额外抽查板块`new_swzz`的数量接口返回153，分页返回155条、155个唯一代码，存在2条计数差异且无重复代码。故HTTP可达不代表成员数据一致，正式基准严格计数门禁必须保留，不得放宽或发布不完整快照。
- `IMPLEMENTED`：只读冒烟报告现在会把独立数量不一致标记为`PARTIAL`并列出警告，不再因HTTP均200而直接报告整体PASS；新增状态分类单测。
- `VALIDATION_PENDING`：Run [47620979875](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47620979875)（run 653）验证上述冒烟状态修复和新增测试；截至本记录，Runner仍在启动阶段，尚无测试结论。
- `PRESERVED`：没有执行正式全量基准、周度成员采集、09:26/14:40/15:30行情采集、四板块日线、回测或邮件；没有修改main/data分支或云端历史资产；PR #18不合并。


## 8.91 用户确认 new_swzz 按155只成分股验收（2026-12-06，北京时间）

- `CONFIRMED_REQUIREMENT`：用户明确接受新浪行业板块 `new_swzz`（生物制药）分页去重后的155只唯一股票作为基准；不再因独立数量接口返回153而阻塞市场成分股任务。
- `IMPLEMENTED`（开发分支待验证）：仅对 `industry:new_swzz` 增加固定验收数155；保留原始数量接口返回值153作为审计记录，实际分页仍须完整返回155只唯一股票。其他所有板块继续严格使用独立数量接口校验，不降低100%完整性门槛。
- 冒烟测试将分别记录源端报告数量、用户接受数量、实际唯一代码数量；当155只唯一代码齐全时，此已批准差异不再标记为PARTIAL。
- 不修改新浪分页逻辑、不跳过股票代码标准化、不允许其他板块套用该例外。
- `TODO_OR_BLOCKED`：周度原生变更feed仍未找到并验证；在用户未改变原生增量要求前，weekly任务继续安全阻断。首次正式基准仍须单独执行并完成全量100%验收。
- 本次仅修改开发分支代码、回归测试和台账；不启动正式全量基准、不修改main/data分支、不触碰云端历史数据，PR #18保持未合并。


---

## 8.92 工作流与业务代码分支隔离规则（2026-12-06，北京时间）

### 用户确认的固定规则
- 重构结束前，业务系统只在 `refactor/ashare-business-system` 分支开发。
- 业务代码固定放在该分支的 `ashare/` 对应模块目录；不得把业务实现复制到 `main`。
- `main` 只保留正式 GitHub Actions 工作流入口、触发时间、调度和必要的云端执行基础设施。
- `main` 工作流执行时，业务代码源固定为 `refactor/ashare-business-system` 分支；不允许使用触发工作流的 `GITHUB_SHA` 作为业务代码 SHA。
- 所有正式业务入口通过 `python -m ashare...` 或 `python -m ashare.orchestration.runner` 调用。根目录旧业务脚本不得作为正式 workflow 执行入口。
- 重构完成并经用户确认前，不合并 PR #18，不将业务代码切回 main。

### 本次已实施的 main 工作流调整
- `_cloud-code-bootstrap.yml`：不论调用方是否传入 `code_ref`，都必须通过 `git ls-remote` 解析 `refactor/ashare-business-system` 的最新 SHA；如果显式输入其他分支则失败关闭。不得回退到 `GITHUB_SHA`。
- `_cloud-runner-bootstrap.yml`：固定解析重构分支 SHA；增加最多3次、逐步等待的 HTTP/1.1 clone 重试；实际执行 `ashare.collectors.daily` 与 `ashare.orchestration.runner`。
- `universe-refresh-daily.yml`、`universe-initialize-cloud.yml`：改为调用 `python -m ashare.collectors.universe`，不再执行根目录 `refresh_four_board_universe.py`。
- 15:30、14:40、Sina 成分基准、Sina 指数行情等正式工作流通过固定分支 bootstrap 执行 ashare 模块。
- 以下旧工作流已在 main 改为仅手动触发的暂停提示，不再自动运行旧程序：四板块半年度旧回补（4个）、旧 v2/v3 回放优化、Eastmoney 历史回补、旧市场源审计、THS/AKShare实验（2个）、旧STAR图表校验、旧创业板缺口修复。
- 暂停旧工作流不删除旧脚本、Git 历史、数据分支或云端数据；相关业务能力须迁移进 ashare 后再建立正式入口。

### 安全边界与验收状态
- 本次只改 main 的 workflow YAML 和重构分支台账；未合并 PR #18，未修改 data 分支，未触发业务采集、历史回补、分析、回测、优化或邮件。
- 云端数据与历史资产没有被清理、覆盖或迁移。
- 代码源固定规则已落到 bootstrap 配置，但尚需一次真实 Runner 日志验收：日志必须同时显示 `CODE_REF=refactor/ashare-business-system`、解析出的 `TARGET_SHA` 与最终 `git rev-parse HEAD` 一致。
- 后续重构任务：将历史回补/缺口修复、回放、优化及图表验证等尚未迁入 ashare 的能力逐项迁移；每项保留原有数据契约并先离线测试，再接入统一 runner。未迁移完成前，对应 main 旧 workflow 保持暂停。


## 8.93 股票池任务纳入统一编排入口（2026-12-06，北京时间）

- `ashare.orchestration.runner`新增 `universe-refresh` 任务路由；CLI任务白名单与collection任务分发列表均包含该任务。
- `ashare.orchestration.collection_task`负责调用 `ashare.collectors.universe.refresh()`，统一输出结构化结果，并将SUCCESS/SKIPPED视为成功、其他状态返回非零退出码。
- 新增 `tests/unit/test_collection_task_dispatch.py`，覆盖runner路由、collector调用和失败状态退出码。
- main上的 `universe-refresh-daily.yml` 与 `universe-initialize-cloud.yml` 改为调用 `python -m ashare.orchestration.runner --task universe-refresh`，不再绕过统一编排层直接调用collector。
- 以上仅完成代码与工作流接线；尚未在Runner执行测试或真实股票池更新。必须在PR验证通过后，再做云端只读/模拟验证；未经单独授权不触发真实股票池覆盖更新。


## 8.94 股票池runner路由复核与验证状态（2026-12-06，北京时间）

- 复核发现首次接入 `universe-refresh` 时runner任务白名单出现重复项，且collection分发列表未接入，已修正。
- 当前 `ashare/orchestration/runner.py` 中 `universe-refresh` 在CLI白名单中仅出现一次，并明确进入 `ashare.orchestration.collection_task.main("universe-refresh")`；collector任务再调用 `ashare.collectors.universe.refresh()`。
- 对应单元测试已加入，覆盖runner分发、collector成功和失败退出码。
- 当前PR head为本轮重构提交；GitHub Actions没有返回该head对应的PR验证run。当前环境没有可用的workflow_dispatch写入接口，因此尚未执行真实CI；不得把静态复核说成测试通过。
- 下一步先取得最新head的PR离线验证结果，再验证main bootstrap日志中的固定分支、目标SHA与实际checkout SHA一致；未通过前不运行真实股票池更新。


## 8.95 本轮分支隔离调整后的状态快照（2026-12-06，北京时间）

- main HEAD：`dfa89da20bbf1b9a782663f2255b3f1983a034d3`。
- 重构分支/PR #18 HEAD：`0a28ed7f37abc9ed21430dd2045d0ac203cc15ce`；PR仍open、Draft、未合并。
- 已复核正式活跃工作流：15:30、14:40、Sina基准、Sina三时点指数、股票池初始化/刷新、四板块单板更新及市场源对比均从固定重构分支取代码，并执行ashare模块/统一runner；没有发现这些活跃业务工作流再调用根目录业务脚本。
- 旧回补/回放/优化/THS/图表/缺口修复工作流已改为手动暂停提示，不再保留push或workflow_run自动执行路径。
- main在连续更新工作流配置期间出现4个push事件的14:40 workflow失败记录；逐一查询均为0个job，未执行bootstrap或业务步骤，也未产生采集结果。具体触发原因仍待查，不把它们算作业务测试。
- 最新PR head没有对应Actions验证run；代码编译、单测和云端固定SHA验证仍待执行。没有运行任何真实采集/回补/回测，没有修改云端数据资产。

## 9.96 新浪市场环境采集与主执行入口（2026-12-06，北京时间）

- CONFIRMED_REQUIREMENT：新浪行业/概念及成分股必须先完成一次全量基准采集；仅当全部板块采集成功、完整性覆盖达到100%时发布基准。未完成前，三个时点的市场快照不得视为已具备完整基准。
- IMPLEMENTED：main现有的三时点市场快照调度入口 .github/workflows/market-indices-sina.yml。北京时间09:26、14:40、15:30（GitHub UTC cron分别为01:26、06:40、07:30，周一至周五触发）；任务代码固定从 refactor/ashare-business-system 分支的 ashare/ 目录获取，并记录实际SHA。三时点分别保存0926、1440、1530版本。
- CONFIRMED_REQUIREMENT：竞价采集属于定时任务1（09:26任务链），不是独立的09:27辅助任务。任务1的采集/分析/报告调用链保留；正式触发链等待交易日再确认。本次不创建、不启用竞价schedule，也不运行竞价采集。
- 新浪公开资料及当前已配置接口审查未找到可验证的行业/概念成分变更日志接口。现行新浪接口提供板块目录、当前成分股分页及数量查询，不能证明存在原生变更日志。
- IMPLEMENTED：采用每周全量成分快照，不再等待未验证的原生增量接口。main新增 .github/workflows/market-constituents-sina-weekly.yml，北京时间工作日16:10触发；collector用交易日历识别每周最后一个交易日，仅在该日执行完整板块/成分股抓取。非最后交易日跳过。每周快照按日期独立保存，只有100%板块采集成功才发布；不覆盖旧快照，并明确标注 weekly_full_snapshot、source_native_incremental=false，不得称为源端增量。
- 全量基准工作流仅保留在main作为手动执行入口 .github/workflows/market-constituents-sina-baseline.yml；实际业务代码来自固定重构分支。
- main只保留触发/调度/云Runner启动工作流；对应三个采集工作流不再放在重构分支，避免PR合并后产生重复调度。
- 当前状态：新浪全量基准尚未取得本轮实际采集Run及云端产物证据，不能标记为完成；三个时点及每周任务已提交调度配置，已存在调度配置，尚未验证实际执行；任务1触发链保持待交易日确认。

- 每周更新必须以已发布的PASS全量基准为前置；无基准时返回BLOCKED_BASELINE_NOT_INITIALIZED，不允许直接执行weekly快照。


## 9.97 数据分析层重构启动与跨对话执行基准（2026-12-06，北京时间）

### 用户确认的阶段边界
- 采集层重构已经结束，正式冻结。后续任何涉及采集层代码、目录、数据源、采集路径、采集数据结构、采集工作流/调度/运行行为的改动，必须先向用户说明拟改内容、原因、影响与风险，并取得用户二次确认；未确认不得执行。分析层重构不得顺手改动采集层。
- 当前阶段转入数据分析模块重构。业务代码只在 `refactor/ashare-business-system` 分支的 `ashare/` 对应目录内调整；`main` 仅保留GitHub Actions入口、调度及云Runner bootstrap/编排，不复制业务实现；PR #18不得合并，除非用户另行确认。
- 本阶段的总体方向、模块职责、目录建议、接口原则和测试要求以本条记录为准。每次开启新的相关对话，助手必须先重读本条及本台账相关约束，再继续执行；用户会在新对话提醒重读本条记录。

### 本阶段目标与工作项
1. **代码归位**：把现有分析、特征提取、历史回放、参数优化等对应业务代码迁移到正确分支和目录。分析/特征代码归入 `ashare/analysis/`、`ashare/features/`；历史回放、参数优化和策略效果评估归入独立研究目录（建议 `ashare/research/replay/`、`ashare/research/optimization/`、`ashare/research/evaluation/`）。迁移前先梳理引用关系和真实职责，避免仅移动文件而留下职责混杂或断裂入口。
2. **数据访问与分析工作流重构**：统一分析层对既有数据资产的读取路径、日期/版本选择、数据对齐、预处理、缺失数据处理和特征提取流程。不得改变采集层的存储位置、格式或采集行为；如发现必须改变采集层才能满足分析需要，先停下并请求用户二次确认。
3. **策略专属接口**：分析层输出给策略层的数据契约按策略区分，不强迫所有策略共用一份输入。至少分别梳理14:40盘中策略、次日竞价策略、15:30收盘策略、历史回放/研究任务的输入字段与输出字段。接口应包含交易日期、数据版本/时点、数据完整性状态等元信息；策略层负责规则判断、候选筛选、信号与评分，分析层负责原始数据整理和通用/策略所需特征计算。防止未来数据泄漏，历史选择数据只能使用决策时点可见的数据，未来数据仅用于事后评价。
4. **有效性验证**：基于已经存在的历史数据做测试，验证路径读取、数据覆盖、特征计算正确性、策略接口字段完整性和时间切分正确性。测试应尽量只读现有数据，不触发采集、不覆盖或删除数据，不在云端留下测试文件。记录每次测试的北京时间起止时间、代码SHA、数据日期范围/版本、样本数、缺失数/覆盖率、测试项目、结果和问题。静态编译/单测、已有数据验证、策略接口验证应分开报告；没有实际执行的数据验证不得宣称通过。
5. **分析层职责清单**：持续梳理可能由分析层/研究层承担的任务，包括市场状态识别、行业/概念强度与轮动、个股相对强度、成交量价行为特征、事件与未来收益标签、波动/跳空/流动性风险特征、策略效果评估（胜率、盈亏比、收益分布、回撤及市场状态分组）、参数优化样本准备等。报告/图表/CSV/邮件仍属报告层；编排层只负责工作流时序与调用；历史回放、参数优化、效果评估属于研究层，依赖分析层特征，不应混入生产采集或通用分析模块。

### 初步职责边界
- 数据访问/预处理：读取已落盘数据、按时点/日期/版本选择、去重、对齐、校验、缺失处理；不采集新数据。
- 分析层：市场环境、日线/盘中特征、竞价相关特征、通用特征计算。
- 特征层：可复用的价格、成交量、市场宽度及后续风险/强度等特征。
- 策略层：策略特有规则、候选筛选、信号、评分及策略输出契约。
- 研究层：历史回放、收益标签、绩效评估、参数搜索/优化。
- 编排层：调用顺序、依赖、任务时点，不承载策略规则。
- 报告层：图表、CSV、JSON报告、邮件通知。

### 已识别的待梳理代码（仅为初步盘点，不代表已迁移）
- `ashare/analysis/afternoon_1440.py`：需拆分通用特征计算与A/B策略判断。
- `ashare/analysis/daily_close.py`：需拆分收盘特征准备与策略规则。
- `ashare/analysis/auction.py`：需梳理竞价分析特征与策略规则边界。
- `ashare/analysis/market_context.py`：保留市场环境分析职责，重构数据访问方式。
- `ashare/features/`：已有日线价格、成交量、市场宽度特征，需统一输入/输出约定并补齐必要特征。
- 根目录 `replay_daily_v2.py`、`replay_four_boards_historical.py`、`replay_hybrid_55day.py`：待迁入研究层回放目录。
- 根目录 `optimize_daily_v3.py`：待迁入研究层参数优化目录。
- 迁移前必须重新核对分支当前文件树、所有引用和工作流调用；不要依据旧聊天片段直接假设文件仍存在或职责未变化。

### 执行顺序
A. 重读本台账及采集层冻结规则；盘点分析/特征/策略/研究/编排/报告代码和所有引用。
B. 先形成迁移映射与依赖图，逐项归位分析及研究代码；保持业务代码只在重构分支的 `ashare/` 内，根目录不保留兼容入口（除非用户明确另行批准）。
C. 重构分析数据访问路径、时点/版本选择和预处理流程。
D. 定义并实现各策略独立的数据输入/输出契约，明确分析层与策略层职责。
E. 使用既有数据执行验证，记录实际测试时间和证据；不触发正式采集、不改动云端原始数据、不留下云端测试产物。
F. 输出尚未完成事项、阻塞和建议纳入分析/研究层的任务清单。

### 安全限制与当前状态
- 本条是方向与执行基准的记录，不代表以上代码迁移、接口实现或测试已经完成。
- 目前仅完成代码初步盘点和方案设计；尚未执行本阶段代码迁移、数据路径重构、策略接口实现或已有数据有效性测试。
- 用户要求的“测试时间”必须是实际测试运行的北京时间，不得使用提交时间或计划时间冒充。
- 现有云端历史数据与原始数据永久保留；测试默认只读，禁止清理、覆盖、迁移或删除。
- 不因分析层工作需要而修改采集层；任何采集层改动均须先二次确认。


## 9.98 分析层重构第一阶段：研究脚本归位与只读日线访问层（2026-12-06，北京时间）

- `IMPLEMENTED`：将纯日线历史回放 `replay_daily_v2.py` 移入 `ashare/research/replay/daily_v2.py`；将动态参数优化 `optimize_daily_v3.py` 移入 `ashare/research/optimization/daily_v3.py`。原根目录文件已删除，不保留兼容入口。
- `IMPLEMENTED`：两项研究任务改用 `ashare.storage.paths.data_root()` 读取已存在的四板块日线数据，输出改用 `research_root()` 独立研究结果目录；不再把仓库根目录 `data/` 或 `output/` 写死为数据/结果路径。
- `IMPLEMENTED`：新增 `ashare/analysis/data_access/daily_bars.py`，提供只读的四板块日线分片读取、字段校验、数值标准化、日期过滤、重复股票/日期去重、按代码分组，以及股票池快照读取。该模块不请求网络、不写入数据目录。
- `IMPLEMENTED`：14:40和15:30分析编排中的重复日线/股票池读取逻辑改为调用共享只读数据访问模块；没有修改 `ashare/collectors/` 内任何文件、采集数据路径、数据格式、数据源或采集工作流。
- `TEST_ADDED`：新增 `tests/unit/test_analysis_daily_data_access.py`，覆盖日期过滤、重复记录取最后值、按股票分组、股票池板块过滤和非法板块拒绝。
- `IMPLEMENTED`：更新研究脚本的单元测试导入路径，分别从新的research package导入。
- `BLOCKED_VALIDATION`：本轮未实际运行编译或单元测试。PR #18当前head为 `928ccd3873620c07d38d3253de4659cfef6a6450`，该SHA尚无GitHub check run；现有验证workflow使用self-hosted云Runner，按用户“测试不占用云空间/不在云端留下测试文件”的要求，本轮没有触发它。未在云端写入测试文件或数据。
- `NOT_YET_MIGRATED`：`replay_hybrid_55day.py` 和 `replay_four_boards_historical.py` 暂不移动。前者直接调用collector进行腾讯5分钟K线网络抓取，后者直接复用14:40生产编排（其中包含采集调用）；在改造成严格只读的历史数据回放前直接搬家会保留跨层依赖并可能触发网络采集，故先列为待拆分项。此处没有改动collector。
- `NEXT`：继续盘点并拆分14:40、竞价、15:30分析计算与策略判断；定义各策略独立输入契约；将市场环境读取纳入统一数据访问/快照版本选择；随后再迁移其余历史回放并建立历史收益评价层。
- 当前分支提交：`928ccd3873620c07d38d3253de4659cfef6a6450`。本条记录的提交时间不等于测试时间；目前没有可记录的测试运行时间，因为测试尚未运行。


## 9.99 分析层第二阶段：生产策略拆分、独立输入契约、市场快照访问与研究归位（2026-12-06，北京时间）

### 用户本轮确认
- replay_hybrid_55day.py 不再需要。
- replay_four_boards_historical.py 不再需要。
- 测试数据访问模块，并继续拆分14:40、15:30、竞价分析/策略接口，建立策略独立输入契约，统一市场快照访问，并迁移剩余研究模块。

### 已执行的代码变更
1. **删除废弃研究脚本**：删除根目录 replay_hybrid_55day.py、replay_four_boards_historical.py。此前已归位的 replay_daily_v2.py 根入口继续不保留；正式研究入口为 ashare/research/replay/daily_v2.py。
2. **14:40分析与策略彻底分开**：
   - ashare/analysis/afternoon_1440.py 只负责14:40时点数据截断、成交量单位归一、日线/盘中量价特征、MA5和K线几何特征；不再含A/B判定、基础筛选或评分。
   - 新增 ashare/strategies/afternoon_1440.py，负责基础硬条件、A/B形态、涨停标签、候选资格、失败原因和14:40评分。
   - 编排层改为构造 Intraday1440Input 后依次调用分析和策略。
   - 候选图表改用已落盘日线历史并追加14:40部分交易日K线，不再从分析模块另发日线网络请求。
3. **15:30分析与策略分开**：
   - ashare/analysis/daily_close.py 只计算目标日OHLCV、量比、缩量、MA5偏离、K线位置等特征。
   - 新增 ashare/strategies/daily_close.py，负责ST/退市排除、主板范围、收盘涨停、基础条件及A/B交集策略判断。
   - 编排层改为构造 DailyCloseInput 后调用分析与策略。
4. **竞价接口**：
   - AuctionInput 明确区分09:26来源快照、09:25业务信号时点、竞价结果、前一交易日冻结涨停池、A/B交集池和前序日线历史。
   - analysis.auction.analyze_auction_input() 计算前序日线特征并单独记录无效历史。
   - strategies.auction.evaluate_auction_input() 连接两个独立竞价策略；保留既有3%竞价涨幅公共门槛。策略专属买入、风控和评分仍标记为未配置，不生成未经确认的买入建议。
   - 对竞价输入增加未来日期防护：前序日线不得达到或晚于竞价交易日，冻结池/AB池信号日期必须早于竞价交易日。
5. **独立数据输入契约**：新增 ashare/analysis/contracts.py，定义 DataVersion、Intraday1440Input、DailyCloseInput、AuctionInput、HistoricalReplayInput；新增 docs/analysis/INPUT_CONTRACTS.md 记录字段、决策时点、职责和输出边界。
6. **市场环境快照统一访问**：新增 ashare/analysis/data_access/market_snapshots.py，负责解析精确交易日+0926/1440/1530版本、最新完整清单式行业/概念成分股快照，以及同版本且严格早于目标日的前一日快照。analysis.market_context 改为通过该数据访问层读取；不允许跨时点或跨日期静默回退。
7. **研究模块归位与统一数据访问**：
   - daily_v2回放及daily_v3优化位于 ashare/research/ 下。
   - 新增 ashare/analysis/daily_replay.py 与 ashare/strategies/daily_replay.py，将日线历史回放的特征提取与A/B/硬条件/评分分开；历史输入严格过滤到决策日期，未来数据仅用于后续收益评价。
   - 回放和优化统一通过 analysis.data_access.daily_bars 读取四板块日线数据；新增按板块列出现有日线分片文件的只读函数。
   - 更新v2回放、v3回放/优化工作流：固定通过云端代码bootstrap使用 refactor/ashare-business-system 业务代码，运行新包入口，研究结果保留云端研究目录，不再回传GitHub或上传常规运行结果Artifact。
8. **采集层保护**：对比9.97基准至当前分支的文件变化，ashare/collectors/ 变更数为0；没有修改采集源、采集目录、采集数据格式、采集调度或采集工作流。采集层冻结规则继续生效。

### 测试记录与限制
- **本地隔离测试**：北京时间 2026-12-06 23:18:14–23:18:15；Python 3.13.5、pandas 2.2.3；在临时隔离测试目录使用合成样本执行22项单元测试及相关模块编译检查，22项通过。覆盖日线数据访问4项、市场快照解析3项、14:40回归4项、15:30回归4项、输入契约4项、历史回放时点隔离3项。
- 该隔离测试不是对云端真实历史数据的覆盖率/数据完整性验证，也不是完整仓库在Python 3.11环境的端到端测试。数据访问测试使用临时目录合成CSV，不读取或写入云端资产。
- GitHub Actions验证工作流已添加并尝试由GitHub托管Runner执行；最近一次运行47666275008在分配Runner前失败，返回的job无runner名称、无执行步骤，因此不能记为通过。没有触发云端Runner。
- 本轮未触发正式采集、生产扫描、回测或邮件；未读写云端原始数据。
- 当前代码提交SHA：c0bcbddf640f63ad176d14a3dea358d0371e2c91。测试运行时间与提交时间分别记录，不互相替代。

### 尚待完成
1. 在可用的非云端Python 3.11环境对当前完整仓库提交执行编译和单元测试；当前GitHub托管Runner未成功分配，需解决测试执行环境。
2. 对现有云端日线和市场快照做严格只读集成验证：记录四板块日期范围、分片数、股票数、缺失/重复/异常行数；验证0926/1440/1530快照版本与成分股manifest。不得写入、覆盖或清理云端数据。
3. 对 daily_v3 优化器内部的事件特征计算与A/B事件标注继续做职责拆分，确认与独立策略层的复用边界。
4. 对竞价输入适配器执行单元测试，并在明确的分析任务编排接入前，继续保持现有09:26采集任务为纯采集任务。
5. 不得因以上待办改动采集层；任何采集层变更仍需用户二次确认。


## 9.100 分析层专项优化：14:40均线、竞价特征与daily_v3职责拆分（2026-12-07，北京时间）

### 用户确认的执行顺序与边界
1. 14:40分析层增加当日临时MA5、MA10、MA25计算；只输出结构化数值和所需历史输入，不生成图表、不绘制均线、不写报告。三个月历史K线、均线连线和图表全部属于报告层。
2. 竞价分析层完整计算09:26标准化竞价数据的量价特征、市场环境、行业/概念关联及个股阶段位置，输出独立分析数据。分析层不放竞价涨幅门槛、买入条件、策略评分权重或策略剔除规则。
3. 竞价策略代码和已确认参数只配置在 `ashare/strategies/auction.py`；当前只完成策略设置，不继续做参数优化或回测。既有3%公共竞价涨幅门槛保留为策略层参数；未确认的买入/风控/评分规则不擅自补造。
4. 拆分daily_v3：分析层负责市场/板块上下文、信号日个股特征及A/B识别；未来收益标签、涨停次日开盘可成交代理迁入回测层；参数池、profile评分、训练/样本外选择和搜索留在优化层。

### 本次代码调整
- `ashare/analysis/afternoon_1440.py`：MA5/MA10/MA25均以14:40临时信号价作为当日值，分别使用前4/9/24个已完成日线收盘价；历史不足25个完整交易日时明确返回数据不足。仅返回结构化字段，不处理图表。
- `ashare/analysis/auction.py`：增加竞价记录逐股量价特征、竞价价相对前收/均线位置、前日MA5/10/20/25/60、5/10/20日收益、20/60日区间位置和阶段位置事实；连接精确0926市场快照，附加市场摘要、行业/概念关联及其涨幅/量能变化。保留原始数据状态，不把数据缺失转成策略失败；不作策略筛选。
- [已由9.101纠正并废止] 9.100当时误将3%记录为竞价涨幅默认门槛；当前规则以9.101为准：不设固定涨幅上限或3%排除线，竞价涨幅仅作为连续特征。
- `ashare/analysis/daily_v3.py`：承接市场/板块上下文、信号日个股价格量能特征和A/B标签，不计算未来收益。
- `ashare/research/backtest/daily_v3.py`：承接未来1/2/3/5日收益标签及涨停次日开盘成交代理。
- `ashare/research/optimization/daily_v3.py`：保留参数搜索、profile评分、训练/样本外切分及优化结果；事件生成改为调用分析层特征和回测层标签。
- 更新 `docs/analysis/INPUT_CONTRACTS.md`，明确daily_v3与竞价输出边界。

### 本轮明确未执行
- 未运行单元测试、编译、真实历史数据读取、数据完整性验证或回测。
- 未触发采集、生产扫描、竞价业务链、报告或邮件。
- 未修改 `ashare/collectors/`、采集工作流、调度、数据源、存储路径或既有数据资产。
- 未修改main、未合并PR #18。

### 验证状态
`NOT_RUN_BY_USER_REQUEST`。代码变更已提交不代表测试、真实数据验证或策略有效性通过。


## 9.101 竞价涨幅取消固定3%门槛及云端Runner验证（2026-12-07，北京时间）

### 竞价涨幅规则纠正（优先级高于9.100中的旧描述）
- 3%不是策略默认参数，不是上限，不是统一强弱界线，也不得作为超过即剔除的硬门槛。
- 不设固定最高竞价涨幅。竞价涨幅仅作为连续特征，必须结合市场环境、行业/概念强度、个股阶段地位、竞价量能/成交额、竞价价格轨迹和预期差综合判断。
- 研究分组：低开、平开、2%–5%、5%–7%、7%–9%、9%以上。分组是研究观察区间，不是买入区间、筛选条件或策略阈值。
- 其他竞价研究维度沿用此前已确认范围：竞价量/昨量分档（不设统一最低值）；竞价额/昨额3%–20%作为候选研究区间而非硬门槛；昨日成交额按<2亿、2–4亿、4–8亿、8–12亿、>12亿分组；竞价量能对昨日涨停爆量参考0.5、0.67、1.0及更高档；保留9:15–9:20与9:20–9:25价格轨迹；个股阶段位置区分首板、连板、阶段龙头、分支龙头等。
- 强弱判断还要结合行业/概念1日与5日涨幅、成交额变化、板块排名、主力净流入估算、领涨股表现、上涨比例、个股相对行业/概念表现；加入前一交易日个股/行业/概念反转K线、收盘位置、成交量与成交额相对前日及5日均值、量价关系和相对板块量能。
- 严格区分09:26前已知信息与盘中信息，禁止未来函数。

### 本次纠正代码
- 删除 `ashare/strategies/auction.py` 中 `DEFAULT_MAX_AUCTION_CHANGE_PCT=3.0`、可配置最大涨幅参数及超过阈值拒绝逻辑。
- 竞价涨幅保留为特征字段；输出明确 `auction_change_is_hard_gate=false`，策略输入状态为 `READY_FOR_CONTEXTUAL_EVALUATION`。
- 更新竞价策略单元测试：低开、平开、2%–5%、5%–7%、7%–9%、9%以上均不因涨幅本身被拒绝。
- 策略专属买入、风控和评分规则仍未配置，不擅自给出买入建议。

### 云端Runner验证计划
- 更新 `.github/workflows/analysis-layer-tests.yml`，使用腾讯云 self-hosted Runner（`self-hosted,tencent-cloud,Linux,X64`），通过云端代码Bootstrap取得重构分支精确SHA。
- 在云端执行分析/特征/策略/回测/优化/编排包编译、分析层和策略层单元/回归测试。
- 只读读取四板日线、四板股票池和已有0926/1440/1530市场快照，检查数据行数、股票覆盖、重复键、OHLCV异常和市场上下文覆盖。
- 本次验证生成文件统一存放于 `/var/lib/ashare-cloud-assets/runtime/diagnostics/analysis-layer-validation/<run_id>/`，包括编译日志、单元测试日志、数据验证日志/JSON、summary及临时Python/Pip缓存。
- 验证不写入原始数据目录、不触发采集或生产扫描；验证产物留在上述唯一目录，待用户后续确认后统一删除。
- 该工作流只在重构分支触发，不修改main和采集工作流。


### 云端首轮测试问题及修正记录（2026-12-07）
- 云端Runner成功完成代码Bootstrap和编译；首轮87项测试中80项通过、4项失败、3项异常。数据读取步骤因单元测试失败而按工作流依赖顺序跳过。
- 14:40模块修正：MA5/MA10/MA25分别按各自所需历史长度计算；历史不足只将对应均线置为缺失，不再拒绝整条特征记录；保持原有MA5及K线特征行为。
- daily_v2回放集成测试夹具补齐明确交易日期，以符合HistoricalReplayInput/DataVersion契约；不修改未来函数或回放生产逻辑。
- 竞价策略测试夹具修正非数值涨幅样本的价格构造；生产策略不变。
- 后续必须重新执行完整云端验证，首轮结果不得标记为通过。


### 第二轮云端验证结果（2026-12-07）
- 精确提交 `8195b8949215ca1901a2bb674780d9efd3eeca02` 已在腾讯云Runner完成编译，87项单元/回归测试全部通过。
- 数据读取步骤实际读取沪市主板：209,150行、1,634只股票，覆盖2026-06-01至2026-12-04；股票池1,633只；重复键0；发现258行OHLCV异常，因此按严格规则未继续读取其他板块/市场快照。
- 当前数据验证脚本遇到首个板块异常即退出，无法形成四板完整诊断。已调整为四板全部读取、分别列出异常类型/样本、股票池差异及市场快照覆盖，再统一写出JSON报告。
- 股票池与历史股票数差异仅作差异报告，不自动判错（历史数据可能包含已退市/当前股票池不再包含的代码）。
- 增加14:40 MA5/MA10/MA25完整历史与不足历史单元覆盖。


### 第三轮数据验证修正规则（2026-12-07）
- 2026-12-07云端验证已确认四板数据目录均可读取，总计644,092行；各板重复键均为0。
- 首轮数据校验将项目明确约定的上市前整行 `-1` 标记误判为负价格/负成交量。四板被误计数分别为沪主板258、深主板274、创业板945、科创板694，样本均为OHLCV整行-1的上市前占位记录。
- 校验器已调整：只有open/high/low/close/volume五个字段同时为-1时才识别为上市前占位；该类单独计数，不当作有效成交，也不当作异常。部分字段为-1、非正价格、负成交量仍计为异常。
- 当前市场快照目录下未找到0926、1440、1530三种快照，需在最终数据验证中保留为缺失警告，不得宣称市场上下文数据验证通过。


## 9.102 分析层云端Runner验证完成与数据检查结果（2026-12-07，北京时间）

### 执行版本与结果
- 分支：`refactor/ashare-business-system`
- 验证提交：`d08fc4abf0d732eb5b4004d63debc928a37ff8f5`
- 腾讯云Runner工作流：`Analysis Layer Unit Tests and Cloud Data Validation`
- Run ID：`47679986896`
- 编译：PASS（compileall覆盖analysis/features/strategies/research/orchestration）
- 单元/回归测试：88项全部通过。
- 数据读取验证：四板日线及四板universe全部成功读取；四板重复(code,date)键均为0；识别的非上市前占位OHLCV异常均为0。
- 市场快照：0926、1440、1530均未在当前数据根目录找到，结果为`PASS_WITH_WARNINGS`，不能视为市场上下文数据已验证。

### 四板数据读取统计
| 板块 | 日线行数 | 股票数 | 当前股票池 | 上市前-1占位行 | 其他异常行 | 重复键 |
|---|---:|---:|---:|---:|---:|---:|
| main_sh | 209,150 | 1,634 | 1,633 | 258 | 0 | 0 |
| main_sz | 181,760 | 1,421 | 1,420 | 274 | 0 | 0 |
| chinext | 175,360 | 1,370 | 1,370 | 945 | 0 | 0 |
| star | 77,822 | 608 | 607 | 694 | 0 | 0 |
| 合计 | 644,092 | — | — | 2,171 | 0 | 0 |

- 四板日线共同覆盖区间：2026-06-01至2026-12-04。
- 历史股票数比当前股票池多1只的板块为main_sh、main_sz、star；该差异单独报告，不判为错误，历史数据可能含已退市/不在当前池的证券。
- 有效交易行的零成交量分别为220、197、162、73条，保留为单独数据现象，不与上市前-1占位混淆。

### 验证产物唯一存放位置
`/var/lib/ashare-cloud-assets/runtime/diagnostics/analysis-layer-validation/47679986896/`
- `compile.log` / `compile.status`
- `unit-tests.log`
- `data-validation.log`
- `data-validation.json`
- `summary.txt`
- `pycache/`、`pip-cache/`

所有验证生成文件和缓存均限制在同一父目录 `analysis-layer-validation/` 下的run-id子目录。没有回传GitHub，没有写入原始数据目录；暂不删除，等待后续统一清理。


## 9.103 分析层剩余任务闭环与文件/工作流接口核对（2026-12-07，北京时间）

### 用户本轮授权及明确限制
- 完成竞价分析编排入口、持久化输入读取、分析结果传递策略层、独立结果保存和数据完整性状态、竞价工作流、过期测试修正。
- 完成14:40工作流优化及明显错误修复，核对数据接口、文件接口、文件分布和职责归属。
- 补齐15:30分析执行工作流及daily_v3研究评价实现。
- 可以清理已确认的旧代码；不做大规模测试，不做竞价真实数据验证。
- 不执行竞价策略回测、参数优化或任何未经确认的买入规则；不把3%当作竞价涨幅门槛。
- 不改main，不清理原始数据，不回传云端运行结果。

### 本轮实际代码变更
1. **竞价分析编排**
   - 新增 `ashare/orchestration/auction_analysis_task.py`。
   - 从 `data/auction_daily/<trade_date>_final.csv` 读取已落盘09:26标准化竞价结果。
   - 从 `data/auction_daily/<signal_date>_pool.csv` 读取前一交易日冻结主板涨停池。
   - 从15:30收盘分析结果目录读取精确signal_date对应的 `close_candidates.csv`，作为前序A/B交集池；按报告日期匹配，不取其他交易日文件。
   - 通过 `ashare/analysis/data_access/daily_bars.py` 读取前序四板日线数据，仅使用主板竞价池涉及股票的历史记录；校验两主板前序交易日期一致。
   - 构造 `AuctionInput`，调用 `analyze_auction_input()`，再调用 `evaluate_auction_input()`，按board/code合并分析事实与策略输入状态。
   - 输出独立JSON、CSV及manifest，保存于云端 `runtime/results/auction-analysis/<run_id>/`；记录输入完整性、缺失来源、市场上下文状态、来源文件、分析数量、策略输入准备数量。无通知、无回测。
   - 代码规范化兼容 `SH.600001`、`600001.SH` 和六位代码。
2. **竞价工作流及上游冻结池**
   - 新增 `.github/workflows/auction-analysis.yml`，09:30北京时间启动；先调用现有纯采集入口 `--task auction`，再在依赖任务中调用 `--task auction-analysis`。分析任务本身只读已持久化数据，不调用采集器。
   - 更新 `.github/workflows/four-board-daily-close.yml`：四板日线矩阵采集完成后新增 `auction-pool` job，调用现有 `--task auction-pool`，冻结前一交易日主板涨停池，供下一交易日竞价采集使用。
   - 保留 `ashare/orchestration/auction_task.py` 作为09:26纯采集入口；分析入口独立于采集入口。
3. **14:40工作流与分层修复**
   - 修正 `.github/workflows/four-board-afternoon-scan.yml` 对不存在的 `ashare/collectors/market_context.py` 的引用，改为实际存在的 `market_context_sina.py`。
   - 修正不存在的 `test_market_context_persistence.py` 测试路径，改为仓库真实存在的 `test_market_context_sina.py`；保留真实存在的 `test_market_context_analysis.py`。
   - 移除与竞价验证无关的竞价测试/编译步骤，避免14:40工作流顺带执行竞价验证。
   - 将14:40调度时间从北京时间14:42调整至14:46，等待14:40–14:45目标5分钟K线结束。
   - 修正14:40 runner入口：`ashare/orchestration/runner.py` 新增 `afternoon-1440`、`daily-close-analysis`、`auction-analysis` 任务分发。
   - 将三个月K线图及MA连线生成函数从 `ashare/orchestration/afternoon_1440_task.py` 移至 `ashare/reporting/afternoon_1440.py`；编排层只调用报告层图表接口。
   - 四板扫描改为4个板块并行任务，每板块采集并发3，保持总采集并发上限12；matplotlib图表统一在主线程顺序生成，避免多线程绘图冲突。候选图表在报告层生成，图表输出仍位于14:40任务结果目录。
   - 删除14:40编排层未使用的旧诊断字段常量和绘图依赖。
   - 14:40工作流编译清单增加真实运行入口、报告模块和图表模块；修正后的工作流入口与runner choices一致。
4. **15:30收盘分析**
   - 新增 `.github/workflows/four-board-daily-close-analysis.yml`，北京时间17:10运行，独立于15:30采集工作流；支持手动指定交易日。
   - 调用 `ashare/orchestration/runner.py --task daily-close-analysis`，实际执行 `ashare/orchestration/daily_close_task.py`，消费已持久化市场快照和四板日线，生成收盘分析、CSV/JSON报告和邮件。
   - 原 `four-board-daily-close.yml` 保持采集职责，并新增冻结竞价池job，不将收盘分析混入采集层。
5. **研究评价层**
   - 新增 `ashare/research/evaluation/daily_v3.py`，消费回测层未来收益标签，提供1/2/3/5日胜率、均值/中位数、盈亏因子、复合收益、最大回撤，以及按调用者指定事实字段分组的描述性统计。
   - 评价模块不做选股、不定义策略阈值、不搜索参数、不改变未来收益标签；本轮没有启动回测或优化。
6. **测试文件修正**
   - 重写 `tests/unit/test_auction_analysis_orchestration.py`，导入真实的 `auction_analysis_task.run_auction_analysis`，使用隔离临时目录和模拟输入覆盖持久化输入读取、分析/策略调用、结果文件保存和完整性状态。
   - 修正测试历史数据日期为6个有效交易日期；不再引用不存在的函数或错误的收盘分析策略接口。

### 已核实的实际文件/目录归属
- 竞价分析：`ashare/analysis/auction.py`
- 竞价策略：`ashare/strategies/auction.py`
- 竞价输入契约：`ashare/analysis/contracts.py`
- 竞价数据访问：`ashare/analysis/data_access/daily_bars.py`、`ashare/analysis/data_access/market_snapshots.py`
- 竞价采集编排：`ashare/orchestration/auction_task.py`
- 竞价分析编排：`ashare/orchestration/auction_analysis_task.py`
- 竞价分析测试：`tests/unit/test_auction_analysis_orchestration.py`
- 竞价分析工作流：`.github/workflows/auction-analysis.yml`
- 竞价前序涨停池生成：`ashare/collectors/preparation/auction_pool.py`，由15:30采集工作流的新增job调用
- 14:40分析：`ashare/analysis/afternoon_1440.py`
- 14:40策略：`ashare/strategies/afternoon_1440.py`
- 14:40编排：`ashare/orchestration/afternoon_1440_task.py`
- 14:40图表/报告：`ashare/reporting/afternoon_1440.py`、`ashare/reporting/charts.py`
- 14:40工作流：`.github/workflows/four-board-afternoon-scan.yml`
- 15:30分析：`ashare/analysis/daily_close.py`
- 15:30策略：`ashare/strategies/daily_close.py`
- 15:30编排：`ashare/orchestration/daily_close_task.py`
- 15:30分析工作流：`.github/workflows/four-board-daily-close-analysis.yml`
- 15:30采集及竞价池冻结工作流：`.github/workflows/four-board-daily-close.yml`
- daily_v3评价：`ashare/research/evaluation/daily_v3.py`
- 统一入口：`ashare/orchestration/runner.py`

### 文件输出接口
- 竞价冻结池：原始数据资产目录 `data/auction_daily/<signal_date>_pool.csv`。
- 竞价采集原始/标准化文件：原始数据资产目录 `data/auction_daily/<trade_date>.csv`、`<trade_date>_final.csv`；本轮未修改其格式和采集实现。
- 竞价分析结果：云端 `runtime/results/auction-analysis/<run_id>/auction_analysis.json`、`auction_analysis.csv`、`manifest.json`。
- 15:30收盘分析结果：云端 `runtime/results/four-board-daily-close/<run_id>/`，其中 `close_candidates.csv` 是次日竞价分析读取的前序A/B交集池。
- 14:40报告和图表：云端 `runtime/results/four-board-afternoon-scan/<run_id>/`，图表在其 `charts/` 子目录。
- 本轮没有把运行数据、报告或测试产物写入GitHub，也没有清理原始数据。

### 清理及未执行事项
- 已删除/移出14:40编排层的旧图表实现；删除未使用的诊断字段常量；修复旧竞价测试的过期入口。
- 9.99已删除的根目录旧研究脚本 `replay_hybrid_55day.py`、`replay_four_boards_historical.py` 继续保持删除状态；本轮没有发现其他可以在不影响调用链的前提下安全删除的生产模块。
- 未运行任何竞价真实数据验证、竞价策略回测或参数优化。
- 未运行大规模测试。仅完成代码、路径、函数名、runner任务名和工作流引用的静态核对；本轮新代码尚未在云端执行编译或运行测试，不能宣称运行验证通过。
- 市场快照缺失问题仍按9.102记录处理；本轮未补造数据或宣称市场上下文完整。
- 采集器实现和原始数据结构未修改；只在15:30工作流中增加对既有冻结池生成函数的调用。


## 9.104 分析层接口收口与工作流静态核对补充（2026-12-07，北京时间）

### 追加修正
- 竞价完整性不再只检查文件是否存在：增加冻结池与09:26结果逐股键覆盖、非COMPLETE记录数量、逐股前序日线缺失数量和历史读取错误；这些状态写入JSON及manifest。
- 市场上下文只有 `PASS` 或 `AVAILABLE` 才计入完整；缺失/部分市场快照写入最终 `missing_sources`。
- 允许竞价采集结果为 `PARTIAL` 时继续执行分析，以便输出完整性诊断；不再因市场上下文部分缺失而跳过竞价分析。
- 空冻结池属于合法零股票日：没有非空09:26 final文件不视为错误；报告明确 `empty_pool_expected`。
- 过滤15:30报告CSV中的message-only空结果标记，避免将其误当成股票记录传入策略接口。
- 前序日线加载失败时保留竞价分析结果和错误状态，不因历史数据缺失而直接中断整份报告。
- 修正15:30分析runner对空 `TRADE_DATE` 环境变量的处理，自动使用北京时间当前日期。
- daily_v3评价指标将复合收益/回撤明确命名为event-sequence描述统计，不冒充组合回测收益。
- 更新 `docs/analysis/INPUT_CONTRACTS.md`，记录09:26竞价链、14:40报告层图表边界、15:30收盘分析、结果文件位置和数据完整性定义。

### 静态文件/接口复核
以下引用均已对当前重构分支实际文件目录和文件内容复核：
- 竞价分析入口：`ashare/orchestration/auction_analysis_task.py`，函数 `run_auction_analysis()` / `main()`。
- 竞价分析函数：`ashare/analysis/auction.py::analyze_auction_input()`。
- 竞价策略输入函数：`ashare/strategies/auction.py::evaluate_auction_input()`。
- 统一runner任务名：`auction`、`auction-pool`、`auction-analysis`、`afternoon-1440`、`daily-close-analysis` 均已在 `ashare/orchestration/runner.py` choices 和分发分支中存在。
- 14:40报告图表函数：`ashare/reporting/afternoon_1440.py::save_candidate_chart()`；编排层不再包含图表渲染实现。
- 15:30任务入口：`ashare/orchestration/daily_close_task.py::main()`。
- daily_v3评价入口：`ashare/research/evaluation/daily_v3.py::evaluate_labeled_events()`。
- 竞价测试：`tests/unit/test_auction_analysis_orchestration.py` 已改为导入实际编排入口；使用6个有效历史日期的隔离夹具。
- 14:40工作流引用的collector、analysis、strategy、runner和reporting文件均在仓库当前目录实际存在；已移除不存在的market_context collector路径、旧测试路径和竞价测试步骤。生产扫描工作流仅保留实际运行接口的py_compile，不在每日生产扫描前重复执行单元测试；竞价编排测试文件保留供后续按需定向执行。
- 15:30采集工作流的 `auction-pool` job 在四板日线矩阵完成后执行；15:30分析工作流与竞价分析工作流均引用真实runner任务名。
- 竞价涨幅仍仅为连续特征，无3%门槛、固定最高值或超限剔除规则。

### 执行状态与限制
- 本轮没有触发任何工作流，没有执行竞价真实数据验证、云端数据验证、策略回测或参数优化；没有运行大规模测试。只进行了GitHub文件/目录/函数/工作流引用的静态核对。
- 因此新编排代码和新工作流尚未取得运行时PASS，不能标记为已通过云端编译或端到端验证。
- 当前仓库默认分支仍为 `main`；本轮所有代码、文档和工作流定义仅提交在 `refactor/ashare-business-system`，没有修改main或合并。GitHub定时工作流从默认分支触发，因此这些新工作流在重构分支内已具备定义，但在合并/迁移到默认分支前不会自动按schedule执行。此限制不通过擅自修改main来绕过。
- 9.102记录的0926/1440/1530市场快照缺失仍然有效；没有真实数据就绪证据，不宣称竞价市场上下文完整。
- 当前分支代码提交（本节追加前）：`8e25e21661785d3cd90177064e575fcbeff15c34`。本节提交后SHA以GitHub分支最新HEAD为准。

- 后续简化：应用户“不需要很多测试验证”的要求，14:40生产工作流的离线单元测试步骤已移除，仅保留真实运行模块的定向编译检查；竞价工作流也只做接口编译检查，不读取真实竞价数据作验证。

## 9.105 工作流部署分支纠正与主执行入口归位（2026-12-07，北京时间）

### 用户确认的最终分工
- `main` 是唯一GitHub Actions工作流入口/调度分支：保存生产工作流YAML、定时/手动触发定义，以及必要的云端Runner启动基础设施。
- `refactor/ashare-business-system` 是唯一业务代码来源：工作流必须通过 `main` 上的 `_cloud-code-bootstrap.yml` 拉取该分支的代码，固定执行 `ashare/` 下的业务实现。
- 不将本轮业务代码合并到 `main`；不从 `main` 检出或执行Python业务程序。
- 工作流定义放在 `main` 不代表恢复旧业务程序；`main` 只负责入口和调度。

### 本次纠正的实际变更
- 已将以下4个生产工作流定义部署到 `main`：
  1. `.github/workflows/four-board-daily-close.yml`：四板日线采集完成后执行 `auction-pool` 冻结池生成任务。
  2. `.github/workflows/four-board-afternoon-scan.yml`：14:40扫描与报告工作流。
  3. `.github/workflows/auction-analysis.yml`：09:26竞价采集后，独立执行竞价分析。
  4. `.github/workflows/four-board-daily-close-analysis.yml`：15:30收盘数据的独立分析与报告工作流。
- 四个工作流均显式调用 `./.github/workflows/_cloud-code-bootstrap.yml`，并传入 `code_ref: refactor/ashare-business-system`；main现有bootstrap已核实会解析该分支实际SHA、下载该SHA代码，并将业务工作目录交给后续任务。
- 15:30采集工作流采用本轮重构分支中的最新版本，保留市场上下文采集、股票池刷新、四板日线矩阵和日线完成后的 `auction-pool` job。
- 上述4个工作流定义已从 `refactor/ashare-business-system` 删除，避免生产工作流入口在两个分支重复维护。其他研究/测试工作流未在本次范围内迁移或删除。
- 未修改main上的Python业务代码、主台账以外的业务程序或原始数据；未合并业务分支。

### 提交记录
- main工作流部署提交：`ce84442c411dad32a1a7bb904cc7bcdbe4c4c7ce`
- main提交链接：https://github.com/Mingo-000/ashare-market-scanner/commit/ce84442c411dad32a1a7bb904cc7bcdbe4c4c7ce
- 重构分支移除重复生产工作流定义后的提交：`cc70c8614f88979be4f66512d5ad26b1c2d17674`
- 当前业务代码仍来自 `refactor/ashare-business-system`；本次没有修改该分支的业务模块。

### 状态及边界
- 状态：工作流定义已部署到main；工作流未触发，未启动云端采集、竞价分析、14:40扫描、15:30分析或邮件任务。
- 仅完成GitHub文件和bootstrap调用关系的静态核对；不代表工作流运行时验证通过。
- 本节覆盖并纠正9.104中“本轮工作流定义仅提交在重构分支、尚未修改main”的部署状态描述；业务代码仍只在重构分支。


## 9.106 策略层重构启动基准与八阶段执行计划（2026-12-07，北京时间）

### 用户明确确认的硬性边界
- 采集层与分析层已完成；本轮策略层重构不得修改采集层或分析层的任何代码、配置、目录、数据口径、工作流或既有接口。
- 若策略层需要采集层新增数据、分析层新增字段/接口或调整既有数据路径，必须暂停相关修改，列明具体文件、原因、影响及替代方案，向用户二次确认；未经明确确认不得实施，也不得通过复制逻辑、旁路或兼容入口变相修改其职责。
- 业务代码仅在 `refactor/ashare-business-system` 分支的 `ashare/` 目录内实施；`main` 仅为工作流入口/调度，不在本任务中修改main业务代码，不合并PR，不启动生产采集、实盘策略、正式报告邮件或云端任务。
- GitHub原始数据、data分支、云端数据和历史输出继续遵守本台账既有永久保留规则。
- 分析层只提供已完成的结构化特征；策略层消费其现有输入，不将策略筛选、评分、参数或报告逻辑放回分析层。报告层只消费策略层标准输出；回测计算与评价属于研究层，策略层只负责接口和调用联动。
- 已确认的策略硬条件不得被评分机制替代；评分只用于通过硬条件后的排序。正式参数不得由优化器自动覆盖，参数发布须经过既定验证和用户批准。

### 本轮策略层目标
将策略层建设为独立业务模块，负责策略注册、策略参数定义/版本/启停、策略筛选、评分排序、标准化结果输出，以及与研究层回测/优化的调用接口。不同策略的输入、输出、规则和参数允许不同，不强制统一成同一套策略逻辑；统一的是注册、生命周期、版本追溯和运行接口。

### 八阶段实施与验收标准
1. **盘点现有代码及迁移**：盘点策略相关文件、历史入口、调用关系、配置、工作流和测试；按职责迁移/拆分/重构。验收：每个策略功能归属正确，文件真实存在，引用关系正确，无重复或失效入口。
2. **重建数据接口**：策略层通过明确的数据契约读取现有分析层输出，确认字段、日期、股票键、缺失/异常状态及路径。验收：只读消费现有分析层数据并正确读取；不得改分析层。发现缺字段/路径不适配必须二次确认。
3. **建立策略注册与参数管理**：建立注册、独立配置、版本、启停、默认值/必填项校验及运行参数隔离。验收：策略可独立注册、配置、启停和追溯；优化结果不能自动覆盖正式参数。
4. **重构筛选与评分**：各策略独立筛选、硬条件、评分明细和排序；评分不得改变硬条件；明确策略冲突/重复候选处理。验收：不同策略独立执行，结果可解释且可复现。
5. **建立标准输出接口**：输出策略标识、版本、参数版本、交易日期、股票键、通过状态、分项/总分、排名、买入条件、风险标记、拒绝原因和数据状态等；允许策略专属扩展字段。验收：报告层可直接读取，不重复计算策略规则。
6. **建立回测联动工作流**：策略层调用研究层既有回测/评价/优化入口，支持按策略独立启停和配置；回测计算仍由研究层负责。验收：可调用研究层并固定代码/数据/参数版本；不得自动发布优化参数。
7. **建立策略测试体系**：按策略开展接口、逻辑、历史回测和不同市场环境验证，记录测试时间（北京时间）、代码SHA、策略/参数版本、数据范围、样本、结果及状态。验收：每种策略独立验收；代码测试通过与策略有效性通过分开标记。
8. **完成台账与文档**：更新主台账、策略专项文档、目录/接口/运行说明和测试记录。验收：记录代码位置、接口、版本、测试时间、未完成项和阻塞，供新对话按主台账恢复。

### 初始代码盘点（只读核对，基于分支HEAD）
- 当前重构分支：`refactor/ashare-business-system`；核对时HEAD：`9c0f8ba228ebffc9dfc59d6b6bdc34cbaf515593`（2026-12-07 00:16:52 UTC / 北京时间08:16:52）；PR #18为Draft/Open，未合并。
- `ashare/strategies/` 已存在，当前文件：`__init__.py`、`adapters.py`、`afternoon_1440.py`、`auction.py`、`daily_close.py`、`daily_replay.py`、`patterns.py`、`scoring.py`。因此本轮是盘点现有模块后按实际职责重构，不是直接新建一套空目录。
- 14:40策略已有筛选/A-B判定/评分；`afternoon_1440.py` 含筛选条件及回退评分，`scoring.py` 有独立14:40评分函数，存在重复/回退路径需审计。
- 15:30日线策略已有涨停/A-B筛选；`daily_close.py`。
- 日线回放策略已有独立筛选和评分；`daily_replay.py` 中部分阈值/评分规则为函数内常量，需确认与正式参数/研究实验的边界。
- 竞价策略已有输入契约校验和前序池适用性判断；`auction.py` 当前将竞价涨幅保留为连续特征，不设固定3%或其他最高门槛；A/B次日竞价及普通涨停次日竞价的买入规则/评分仍标记为 `PENDING_RULES` / `NOT_CONFIGURED`，不得自行补写买卖规则。
- `ashare/config/strategy_params.json` 当前同时包含策略参数（如量比、MA5偏离、缩量、影线、A/B形态参数）和运行参数（如max_candidates、workers、retries、history_days、exclude_prefixes），需要分离职责并建立版本管理；调整前先确认现行参数语义与引用点。
- `ashare/strategies/adapters.py` 目前作为旧记录契约适配器，并只读调用 `ashare.analysis.patterns` 的A/B特征判定；分析层属于受保护边界，不在本轮修改。
- 当前未见独立的策略注册表/统一策略接口/策略参数版本注册实现；`ashare/orchestration/runner.py` 有现有任务入口，但尚未见策略层专属回测任务注册。研究层已有 `ashare/research/backtest/daily_v3.py`、`ashare/research/optimization/daily_v3.py` 等入口，后续需核实其契约后联动。
- 报告层已有 `ashare/reporting/` 模块；策略输出与报告消费契约需要专项审计，不把图表/报告代码迁入策略层。
- 目录核对已确认 `ashare/analysis/`、`ashare/collectors/`、`ashare/reporting/`、`ashare/research/`、`ashare/orchestration/`、`ashare/config/` 均存在；本节只记录观察，不授权修改受保护目录。

### 阶段状态
- 阶段1“盘点现有代码及迁移”：`IN_PROGRESS`。已完成第一轮策略目录、配置、分析层契约位置、研究层目录、报告层目录和runner入口只读盘点；完整调用关系/旧入口/测试引用/文件迁移映射尚未完成。
- 阶段2至阶段8：`TODO_OR_BLOCKED`（按顺序等待阶段1验收后推进）。
- 本次仅进行GitHub只读盘点及本台账/策略专项文档记录；尚未迁移或修改任何策略业务代码，尚未修改采集层、分析层、报告层、研究层、工作流、main、数据分支或云端资产；未触发任何工作流或生产任务，未运行测试。
- 本轮没有确认任何策略的有效性，也没有记录策略测试时间；待实际测试后按北京时间记录，不能用文档提交时间冒充策略测试时间。

### 跨对话恢复指引
新对话必须先读取 `docs/MASTER_LEDGER.md` 本节（9.106）和 `docs/STRATEGY_LAYER_REFACTOR.md`，再核对 `refactor/ashare-business-system` 最新HEAD；从阶段1未完成处继续。若分支HEAD变化，先重新核对差异，不得沿用旧SHA猜测。所有触及采集层/分析层的需求一律先暂停并向用户二次确认。


## 9.107 策略层阶段1调用链与测试盘点进展（2026-12-07，北京时间）

- 当前策略专项文档已补充跨层调用链、报告消费字段、研究层调用观察和现有测试文件清单：`docs/STRATEGY_LAYER_REFACTOR.md` 第7节。
- 已确认14:40、15:30和09:26当前调用方分别位于 `ashare/orchestration/afternoon_1440_task.py`、`ashare/orchestration/daily_close_task.py`、`ashare/orchestration/auction_analysis_task.py`；这些属于跨层编排，不迁入策略层。策略层改造应通过接口供编排调用。
- 已确认报告层消费当前策略字段；报告/图表/邮件代码留在 `ashare/reporting/`。
- 已确认研究回测/优化入口位于 `ashare/research/backtest/daily_v3.py`、`ashare/research/optimization/daily_v3.py`；阶段6只建立调用适配，研究计算仍留研究层。
- 已发现策略相关测试位于 `tests/unit/`，尚未运行。具体文件清单见策略专项文档7.4。
- 阶段1继续为 `IN_PROGRESS`；尚未完成函数级输入输出清单、参数加载器/配置引用盘点、全部调用者及逐文件迁移映射。阶段2—8未启动。
- 本轮只更新文档；没有修改任何 `ashare/collectors/`、`ashare/analysis/`、`ashare/reporting/`、`ashare/research/`、`ashare/orchestration/` 业务代码、配置或工作流；没有运行测试/回测或触发任务。


## 9.108 策略层八阶段实施提交与CI验收记录（2026-12-07，北京时间）

### 用户本轮执行授权与硬边界
- 用户要求不再逐阶段等待确认，直接完成策略层八阶段实施并最终报告。
- 采集层、分析层已完成且为严格保护范围：策略层实施不得修改其代码、配置、目录、数据口径、工作流或接口；如确需修改，必须暂停并向用户二次确认。
- 本轮允许修改策略层、必要的通用配置兼容入口、编排调用适配、研究层归属错误的优化评分，以及策略层测试/文档；不允许触发生产采集、实盘、正式报告邮件或自动参数发布。
- 执行分支固定`refactor/ashare-business-system`；不修改`main`业务代码、不合并PR。

### 实际代码实施
详见`docs/STRATEGY_LAYER_REFACTOR.md`第8节。主要完成：
1. 策略注册和生命周期：`ashare/strategies/registry.py`、`config/registry.json`；14:40和15:30启用，竞价基础启用但仅为FOUNDATION_ONLY资格校验，不进入ACTIVE自动策略批次，历史回放标记RESEARCH_ONLY并默认关闭。
2. 参数中心：`ashare/strategies/parameters.py`及`config/strategy_params.json`；策略独立参数、active_version、历史版本读取、SHA256快照。通用`ashare.config.load_strategy_params()`保留原签名并委托策略层；通用配置JSON仅保留运行参数。
3. 分析输入契约适配：`ashare/strategies/inputs.py`，按策略校验现有分析输出；不读取或修改分析层文件路径。
4. 统一执行和结果接口：`engine.py`、`outputs.py`、`workflows.py`；标准`strategy_result_v1`并保留原始payload。
5. 14:40、15:30编排改为调用策略执行器，并通过`to_report_payload`向既有报告构建器提供原字段；未修改报告层。
6. 策略评分边界：14:40回退评分集中在策略层；参数优化专属评分移动至`ashare/research/optimization/scoring.py`，研究层`daily_v3.py`改为从研究层调用。
7. 历史回放阈值由策略参数中心提供，保留原阈值和原评分公式。
8. 研究联动预留：`ashare/strategies/research_bridge.py`只委托研究层前向标签和优化入口，不复制回测计算、不自动执行。
9. 新增`tests/unit/test_strategy_layer_architecture.py`和`.github/workflows/strategy-layer-tests.yml`，覆盖策略注册、启停、参数版本、分析输入、标准输出、执行器及既有策略回归。

### 竞价规则冲突处理
- 发现`docs/AUCTION_0925_STRATEGY_CONTRACT.md`旧文本仍写固定3.0%涨幅硬门槛，与较新的策略约定和`ashare/strategies/auction.py`实现冲突。
- 已将专项契约更新为竞价涨幅连续特征、不设固定3.0%硬门槛；低开、平开、2–5%、5–7%、7–9%、9%以上作为研究分组，结合市场/板块/个股阶段、竞价量能和预期差综合评价。
- 买入、止损止盈、评分规则仍未确认；竞价策略默认关闭，不生成交易建议。

### 八阶段状态
- 阶段1代码盘点及归属迁移：完成。
- 阶段2策略输入接口：完成（只读消费现有分析输出；原始路径解析仍归分析层，未改分析层）。
- 阶段3注册与参数版本管理：完成。
- 阶段4筛选和评分边界：完成（保持现有已确认策略规则；竞价买入规则仍待确认）。
- 阶段5标准输出接口：完成（14:40和15:30编排已接入）。
- 阶段6研究层联动接口：完成（桥接代码存在；未启动真实回测/优化运行）。
- 阶段7测试：等待GitHub Actions执行结果；只有取得测试结果后才标记完成。
- 阶段8文档和台账：本轮更新完成，CI结果需回填。

### 保护范围与测试边界
- 本轮拟提交文件不包含`ashare/collectors/**`或`ashare/analysis/**`；提交前后必须用commit compare核对这一点。
- 不修改`ashare/reporting/**`；只修改两个编排调用方及研究优化评分归属。
- 新增策略单元工作流使用云Runner，不访问云端数据；既有`analysis-layer-tests.yml`因策略/编排文件路径变化可能自动触发，其数据验证部分为只读，需单独查看运行结果。没有手动触发任何生产工作流。
- 代码提交和工作流自动触发后，记录实际CI run ID、测试时间（北京时间）、结论和commit SHA；不能把提交时间当作测试时间。
- 策略盈利有效性尚未验证；本轮只做代码/接口/回归测试，不运行六个月优化器、历史回测或实盘。

### 跨对话恢复
新对话读取9.106–9.108和`docs/STRATEGY_LAYER_REFACTOR.md`第8节，核对最新HEAD、commit compare、策略测试工作流及既有分析验证工作流结果。阶段7以真实CI结果为准；若CI失败，只修复策略层/测试代码，绝不改采集层或分析层。


## 9.109 策略层最终验收与CI结果（2026-12-07，北京时间）

### 最终代码版本
- 策略层代码最终验收SHA：`5e4029607ee504352e0f5e48199f7cf2f4587c5d`。
- 分支：`refactor/ashare-business-system`。
- PR #18保持Draft/Open，未合并；未修改main业务代码。

### 测试与验证结果
- 策略专项CI Run `47728857039`：SUCCESS；Python 3.11初始化、compileall通过；**46项策略架构/策略回归测试全部通过**。测试时间：2026-12-07 09:25（北京时间）；运行日志：`https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47728857039`。
- 既有分析层验证CI Run `47728856956`：SUCCESS；compileall通过；**88项分析/策略/研究回归测试全部通过**。云端数据只读校验为`PASS_WITH_WARNINGS`，critical findings=0、invalid rows=0。运行日志：`https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47728856956`。
- 数据校验警告：0926、1440、1530市场快照均未找到；1个历史代码`sh.688059`不在当前股票池。无critical findings，未修改数据。
- 策略专项CI的临时缓存位于`/tmp`并已清理。既有分析验证CI将约22KB只读诊断文件保留于`/var/lib/ashare-cloud-assets/runtime/diagnostics/analysis-layer-validation/47728856956`；该目录由既有验证工作流生成，本轮未删除或修改其工作流。
- 中间提交曾出现两类失败：Python未初始化、14:40 fallback评分路径回归；分别通过增加Python 3.11 setup、恢复原fallback算式修复。最终SHA上策略46项及全量88项均通过。
- 中间SHA `bd81d642...`的既有分析验证Run `47728688811`仍为in_progress；最终SHA Run `47728856956`已完整成功，验收以最终SHA为准。

### 八阶段最终状态
1. 代码盘点及归属迁移：完成。
2. 策略输入接口：完成；策略只读消费分析层结果，源路径仍由分析层管理。
3. 策略注册和参数版本：完成。
4. 筛选评分独立化：完成；保留正式参数和硬条件。
5. 标准报告输出：完成；14:40、15:30、09:26均通过统一执行器/适配器提供旧报告payload。
6. 研究层联动接口：完成；研究层回测/优化可通过bridge显式调用，但本轮未执行真实回测或优化。
7. 策略代码与接口测试：完成；46项策略专项测试、88项既有综合回归全部通过。
8. 台账和专项文档：完成。

### 未完成的策略研究事项（不属于本轮代码验收失败）
- 09:26两条竞价策略仍为FOUNDATION_ONLY；买入、止损止盈和评分规则需要用户确认后才能开发和回测。
- 历史回测、跨行情验证、参数优化、实盘模拟与策略收益有效性评估尚未执行；不能把本轮代码测试通过理解为策略已盈利。
- 报告层保留原有图表/邮件实现；策略层通过标准结果payload供报告编排消费。
- 云端数据验证的市场快照缺失警告需由既定采集/分析流程另行排查；本轮不触碰受保护层。

### 最终保护范围核对
以策略重构开始前SHA `8e1cce558fc73d7ac822cf703fe9a031d97c8bff`与最终代码SHA比较，变更文件清单不含：
- `ashare/collectors/**`
- `ashare/analysis/**`
- `ashare/reporting/**`

本轮未修改采集层、分析层、报告层任何代码或配置；未修改数据资产；未触发生产采集、正式报告邮件、实盘策略或参数自动发布。PR未合并。

### 跨对话恢复
新对话先读9.106–9.109和`docs/STRATEGY_LAYER_REFACTOR.md`第8节。当前八阶段代码重构和CI验收已完成；后续进入策略研究/新策略规则设计前，先确认未完成的竞价规则和历史验证范围，不得回头修改采集/分析层。


## 9.110 报告层重构启动与第一项修正（2026-12-07，北京时间）

- 用户确认策略层结束，下一阶段进入报告层重构；报告层应读取采集/分析/策略/研究结果，负责报告模板、图表、CSV/JSON/Markdown/HTML产物、邮件草稿、质量检查、归档追溯；不得重新计算上游分析/策略或研究结果。
- 采集层、分析层、策略层继续冻结；不得修改其代码、配置、目录、接口、数据口径或工作流。研究层计算继续留在研究层。编排层只负责调用顺序。
- 本轮只在 ashare/reporting/**、必要的 ashare/notifications/**、测试及报告专项文档内实施；不改main、不合并PR、不触发生产工作流、正式邮件、回测或优化。
- 已盘点现有报告模块：afternoon_1440.py、daily_close.py、auction.py、charts.py、files.py、mime.py、smtp.py、replay.py、optimizer.py。已有图表底层绘制、文件序列化和MIME/SMTP技术能力，不重复造轮子。
- 发现14:40/15:30通知模块仍混有邮件正文、HTML、图表选择及附件组织；后续将邮件草稿和模板归Reporting，发送凭据/SMTP交付归Notifications。MIME/SMTP文件归属需在本轮职责边界内确认并同步迁移调用方/测试。
- 已修正 ashare/reporting/auction.py 旧报告文案中固定3%竞价涨幅门槛的错误表述；新增 ashare/reporting/templates/auction.py 和 tests/unit/test_reporting_auction.py。报告根据策略输出区分规则未配置/已配置无买入信号，不由报告层推导买入建议。
- 报告专项台账：docs/REPORTING_LAYER_REFACTOR.md。当前报告层整体仍为 IN_PROGRESS；竞价模板为 IMPLEMENTED，测试尚未运行。其余模板、质量检查、manifest和邮件草稿拆分待完成。
- 当前阶段提交序列：8a1643c（模板包）、22f4b2b（竞价模板）、4ad68a4（固定样本测试）、6efbf44（竞价报告接入模板并修正旧文案）；后续提交以本分支最新HEAD为准。
- 跨对话恢复：先读本节及 docs/REPORTING_LAYER_REFACTOR.md，核对分支最新HEAD和受保护路径diff；继续完成邮件草稿/通知分离、报告质量检查、manifest和离线测试。不得触发正式邮件或生产任务。


- **9.110执行补充：** 已新增报告层定向测试workflow `.github/workflows/reporting-layer-tests.yml`，固定使用云端self-hosted Runner bootstrap，仅编译Reporting/Notifications并运行报告单测；不调用生产任务或邮件。当前未取得该workflow的Run ID，故不宣称测试已执行。与策略层最终验收SHA `5e4029607ee504352e0f5e48199f7cf2f4587c5d`比较，本轮报告层变更未触及采集层、分析层、策略层及研究层业务代码。报告层当前最新已知代码提交为 `9818ee3ab06d76f98dd9e09114cb9300ff92f536`；后续台账更新提交不改变该代码状态判断。


## 9.111 报告层范围确认、通知职责迁移与GitHub归档（2026-12-07，北京时间）

### 用户确认的固定方向
- 报告层固定为六个业务模块，不再无限制增加模块：①结果读取与适配；②图表生成；③报告内容与模板；④文件与附件生成；⑤邮件草稿/通知交付；⑥报告归档与追溯。
- 质量检查、版本溯源和报告重生成是对应模块的内置能力，不另设独立业务模块：输入完整性/字段一致性检查放在结果读取适配及报告产物校验流程；版本和SHA追溯放在归档manifest；重生成使用已保存的上游结果重新执行报告构建，不重跑分析/策略。
- 用户明确要求：已确认完成的功能不重复优化。后续只处理缺失功能、明确问题和用户已确认的职责调整；已完成的图表口径、输出口径、业务契约不为重构而重写。
- 报告及其附件最终存档在GitHub，方便直接查看；云端Runner只作为临时生成/执行环境，不得成为报告唯一存档。原始行情、数据集和其他运行数据的既有存储规则不因本决定改变。
- 用户同意MIME封装和SMTP传输从Reporting迁至Notifications。

### GitHub报告归档位置
- 已创建专用分支：`reports`（从main建立，不修改main）。
- 归档规范文件：`reports`分支的 `docs/REPORT_ARCHIVE.md`，提交 `dc6f21e63c699321e20c540b6fa5a6b5b8b3288c`。
- 目录按日报/竞价/研究/测试分类，并以交易日期、任务时点、experiment_id/run_id组织；每份报告包含manifest、主报告和对应CSV/JSON/PNG/HTML等附件。
- 报告只追加、不覆盖；归档manifest需记录代码SHA、输入数据/策略/参数版本、质量检查、文件SHA256、归档commit及路径。不得将密钥或SMTP凭据归档。
- 分支已创建、规范已提交；归档器、工作流接入及首份实际报告尚未完成。不得把分支创建误记为报告归档已完成。

### 本轮已实施的职责迁移
- 新增 `ashare/notifications/mime.py` 和 `ashare/notifications/smtp.py`。
- 14:40、15:30通知模块改为从Notifications导入MIME/SMTP能力；MIME结构、SMTP 465 SSL/其他端口STARTTLS、25秒超时及发送调用契约保持原样，不重新优化既有已验证逻辑。
- 固定样本MIME测试迁至 `tests/unit/test_notifications_mime.py`。
- 删除旧 `ashare/reporting/mime.py`、`ashare/reporting/smtp.py` 及旧路径测试，不保留跨层兼容入口。
- `.github/workflows/reporting-layer-tests.yml` 更新为 `repository_dispatch` 类型 `reporting-layer-tests`，遵守项目工作流暂停政策；本轮没有触发该工作流。
- 报告专项详细台账：`docs/REPORTING_LAYER_REFACTOR.md`；GitHub归档规则：`reports`分支 `docs/REPORT_ARCHIVE.md`。

### 当前验收状态
- 六模块业务边界：用户已确认。
- MIME/SMTP职责迁移：代码已迁移，尚未运行测试。
- GitHub reports分支与归档规范：已建立；实际归档能力未完成。
- 14:40/15:30邮件正文与HTML模板拆分：待完成；保留已有业务内容及口径，不做无必要重写。
- 质量检查、manifest、报告重生成：待按六模块归位实现。
- 生产任务、正式邮件、采集、回测、优化及任何暂停工作流：本轮均未触发。

### 跨对话恢复指引
新对话必须先读取：
1. 本文件第9.106–9.111节；
2. `docs/STRATEGY_LAYER_REFACTOR.md`（确认策略层已完成并冻结）；
3. `docs/REPORTING_LAYER_REFACTOR.md`；
4. `reports`分支的 `docs/REPORT_ARCHIVE.md`。

新对话先复述并确认上述方向，再继续报告层；不得重新优化已完成模块，不得修改采集层、分析层、策略层，不得把报告存回云端作为唯一归档，不得启用正式邮件或生产工作流。


## 9.112 研究层架构设计基准V1.0确认与跨对话恢复（2026-12-07，北京时间）

### 用户确认
- 用户明确认可研究层完整框架，要求先将架构设计完整记录台账，并确保新对话能够100%按同一方向继续研究层设计与重构。
- 研究层定位为“模型研发与验证中心”，不只是回测工具，也不是第二套生产策略系统。
- 研究层应覆盖数据集管理、研究数据质量诊断、事件研究、历史回放/回测、策略效果评价、评分体系研究、参数优化、新策略研发、市场环境/行业概念轮动研究、组合与风险研究、实验追踪、模型监控与变更治理，共12个业务模块。
- 12个模块是职责边界，不要求拆成12个独立工作流或过度细分文件；按稳定职责组织代码。

### 正式架构文档
- 新增：docs/RESEARCH_LAYER_ARCHITECTURE.md
- 文档版本：Research Layer Architecture Baseline V1.0
- 用户状态：USER-APPROVED（已认可架构框架、模块职责、目标目录、权限边界和六阶段实施路线）。
- 文档提交：c1002e30a92449d8bc3cadad88b3bc6116858ef0
- 查看链接：https://github.com/Mingo-000/ashare-market-scanner/blob/refactor/ashare-business-system/docs/RESEARCH_LAYER_ARCHITECTURE.md
- 本节提交后，主台账链接：https://github.com/Mingo-000/ashare-market-scanner/blob/refactor/ashare-business-system/docs/MASTER_LEDGER.md

### 研究层12个业务模块
1. datasets：研究数据集选择、版本冻结、历史股票池和时点正确性。
2. diagnostics：只读数据质量、完整性、异常和研究可用性诊断。
3. events：事件定义、样本生成及事件研究。
4. replay/backtest：正式策略历史回放、执行模拟、成交约束、费用、滑点、T+1和组合回测。
5. evaluation：收益、胜率、盈亏比、回撤、风险和分组评价。
6. scoring：单因子、多因子组合、评分校准、权重及动态评分研究。
7. optimization：参数空间、敏感性分析、搜索、动态参数及walk-forward研究。
8. strategy_lab：隔离的新策略原型研发和验证。
9. regime_studies：市场环境、行业概念轮动、相对强度研究。
10. portfolio：资金配置、仓位、集中度、策略冲突及组合风险研究。
11. experiments：实验ID、代码/数据/特征/策略/参数/评分/成交模型版本、样本区间、随机种子、运行时间和产物追踪。
12. monitoring/governance：实盘与回测偏差、模型漂移、变更建议及人工审批门禁。

### 目标目录与现有代码映射原则
- 目标目录完整列在docs/RESEARCH_LAYER_ARCHITECTURE.md第4节；它是目标结构，不代表文件已存在。
- 现有ashare/research/replay/daily_v2.py保留在replay。
- 现有ashare/research/backtest/daily_v3.py保留并逐步扩展；当前主要是未来收益标签/次日成交代理，不得误称为完整组合回测引擎。
- 现有ashare/research/optimization/daily_v3.py保留为当前优化入口，之后按职责拆分。
- 现有ashare/research/optimization/scoring.py需盘点后评估迁入research/scoring/，迁移时同步核对全部调用、测试和工作流。
- ashare/strategies/research_bridge.py继续留在策略层，作为显式调用桥梁；研究计算归研究层。
- 不得在未盘点真实目录、引用关系和工作流前批量创建空文件或盲目迁移。

### 跨层权限与必须二次确认的硬规则
- 研究层可以只读检查采集数据，并提出采集源、字段、频率、质量方面的优化建议；不得直接调用采集执行程序、修改采集代码/配置/工作流/数据结构或写入采集数据。任何采集层实际修改必须先提出文件范围、原因、影响、风险和替代方案，取得用户单独二次确认。
- 研究层消费分析层既有数据访问和特征接口，可以研究新特征/替代公式，但不得直接修改分析代码、特征公式、接口、路径或正式参数。任何分析层实际修改必须单独二次确认。
- 研究层回测应调用策略层真实执行接口，固定策略及参数版本，不得复制重写正式硬条件、筛选和评分逻辑。
- 研究层可以生成候选参数、评分模型和实验策略，但不得更新正式策略参数、启停正式策略、改变硬条件或发布新策略。任何策略层实际修改必须单独二次确认。
- 优化结果只形成研究候选版本，绝不自动覆盖正式配置；动态评分不得替代/放宽正式硬条件。
- 研究任务不得触发正式采集、生产扫描、实盘交易或生产邮件；研究产物写入既有research_root下独立、可追溯的实验目录，不覆盖原始数据和生产结果。
- 所有原始数据、历史数据和既有云端资产永久保留；任何清理、覆盖、迁移均不得擅自执行。

### 动态模型与验证要求
- 同时保留静态基准模型（当前正式策略、正式评分和固定参数）与动态候选模型（研究层产生的环境自适应参数/权重）。
- 每个动态规则必须记录输入字段、决策时点、数据可用时间、市场状态分类器版本、更新频率、参数范围、缺失数据回退行为、版本和哈希。
- 禁止未来函数；禁止用未来市场状态或未来收益选择历史参数。
- 优化前必须具备数据集版本冻结、时点正确性、成交模型、实验追踪和样本外验证。
- 必须考虑交易成本、滑点、T+1、涨跌停、停牌、流动性和实际可成交性；区分信号胜率、理论入选、实际模拟成交和组合收益。
- 结果应尽可能按四板、时间、市场环境、行业概念、流动性、评分区间拆分，并进行walk-forward、参数扰动和压力测试。
- 既有验证曾报告历史0926/1440/1530市场快照缺失。研究层须先做只读数据就绪检查，不得假定竞价/盘中历史上下文完整。

### 六阶段实施路线
1. 基础建设：当前代码树/依赖/调用/工作流盘点、迁移图、数据集manifest、可用性检查、实验身份和产物追踪。
2. 历史研究核心：回放、事件样本、未来收益标签、时点正确的回测引擎。
3. 证据与稳健性：评价指标、分组分析、风险、walk-forward和压力测试。
4. 模型研究：单因子/评分体系、参数空间、优化、动态profile对比。
5. 能力扩展：策略实验室、市场环境/行业概念轮动、相对强度、组合配置研究。
6. 运营与治理：模型监控、变更提案、审批门禁、可复现研究工作流和文档。

### 下一对话的唯一正确启动方式
新对话必须先读取以下内容，并核对重构分支最新HEAD和PR状态：
1. docs/MASTER_LEDGER.md 第9.106–9.112节及其后续新增章节。
2. docs/RESEARCH_LAYER_ARCHITECTURE.md 全文。
3. docs/STRATEGY_LAYER_REFACTOR.md 第8节，确认策略层已经完成并冻结。
4. docs/REPORTING_LAYER_REFACTOR.md 仅用于避免与当前报告层工作范围冲突。

然后先复述并确认研究层V1.0方向，**从六阶段第1阶段开始**：只读盘点实际ashare/research目录、所有import/callers、tests、workflows、storage paths和现有研究输出；形成逐文件迁移映射及依赖图。盘点完成前不修改业务代码、不批量创建空目录、不启动回测或参数优化。

### 当前状态
- 研究层架构设计：USER-APPROVED。
- 正式文档和台账记录：已提交。
- 研究层代码架构迁移/目录重构：NOT STARTED。
- 研究层与策略层真实联动实测：NOT STARTED。
- 历史回测、评分优化、动态参数有效性：NOT YET ESTABLISHED。
- 采集层、分析层、策略层任何修改：NOT AUTHORIZED，必须单独二次确认。
- 本次只新增研究层架构文档和主台账记录；没有修改任何业务代码、工作流、正式参数或数据资产，没有触发生产/研究任务。


## 9.113 研究层完整设计与第一阶段基础整改（2026-12-07，北京时间）

### 用户本轮授权
- 用户要求一次性完成研究层全部12模块的完整设计、优化和整改，完成后集中确认必须二次确认的修改点。
- 本轮允许实施研究层内部代码、测试和文档；采集层、分析层、策略层继续受保护，任何实际修改必须单独二次确认。报告层按并行开发边界处理。
- 不合并PR，不修改main，不触发生产采集、实盘策略、正式邮件、历史回测/优化工作流或云端清理。

### 最新版本与范围
- 本轮实际实施基准HEAD：`fc5f064366c61c9c74b5124d425db97b3b6e8bd9`。
- PR #18：Draft/Open，base=main，head=refactor/ashare-business-system，未合并。
- 本轮文件范围：仅ashare/research/**、研究层单元测试、研究层设计/实施文档和本台账。
- 未修改Collectors、Analysis、Strategies、Reporting、Notifications、orchestration、storage path policy、workflows、main或data资产。

### 设计与实施记录
- 新增docs/RESEARCH_LAYER_IMPLEMENTATION.md：记录12模块职责、依赖图、现有文件迁移映射、六阶段设计/验收标准、数据限制及R-01至R-07跨层阻塞/二次确认清单。
- 新增研究数据集manifest契约ashare/research/datasets/manifest.py，提供确定性SHA256，不复制或修改数据。
- 新增只读数据质量与就绪诊断ashare/research/diagnostics/data_quality.py、readiness.py；只报告，不修复、不丢弃、不改写输入。
- 新增实验注册和不可覆盖终态记录ashare/research/experiments/registry.py；每次生成唯一实验ID，记录北京时间、代码SHA及数据/策略/参数/执行模型元数据，experiment.json和completion.json独占写入。
- 新增产物SHA256清单ashare/research/experiments/artifacts.py；清单只写一次，拒绝路径逃逸和覆盖。
- 新增纯函数人工晋级门禁ashare/research/governance/promotion_gate.py；证据不足为BLOCKED，证据齐全也只到READY_FOR_HUMAN_REVIEW，不写生产参数。
- V2回放入口改为调用正式策略层execute_strategy("daily_replay", ..., allow_disabled=True)，并通过标准结果解包；筛选/评分仍由策略层执行。输出目录改为每次运行唯一命名，消除模块导入时固定目录创建及重复运行覆盖风险。
- 新增tests/unit/test_research_foundation.py，覆盖manifest哈希、只读质量诊断、实验终态不可覆盖、产物清单不可覆盖和人工晋级门禁。

### 明确未做/待二次确认事项
- V3优化器仍有研究侧selected_by_day筛选和评分逻辑，尚未证明与正式Strategy执行接口完全等价；不将其结果称为正式策略回测。需要建立Analysis特征到Strategy输入的精确适配和候选参数映射；如需修改Strategy API/参数契约，必须二次确认（R-03）。
- Analysis日线加载器先过滤无效行并去重，研究层无法仅凭其输出完整审计原始文件异常；新增只读原始审计接口/路径契约必须二次确认（R-04）。
- 历史行业概念成分与板块日线数据时点覆盖尚未证实；任何新增Analysis接口/数据路径或Collectors采集源/频率变更须分别二次确认（R-05/R-06）。
- Reporting当前承担研究Markdown渲染；进一步分离需要与并行报告层对齐，不修改Reporting代码（R-07）。
- 未执行研究回测、参数优化、生产任务或云端资产操作；基础单测尚未在目标环境执行，不能标记通过。

### 六阶段状态
1. 基础建设：设计及首批研究层基础契约已实施；尚需在隔离环境运行单测，并将现有V2/V3入口完整接入manifest/readiness/experiment registry。
2. 历史研究核心：设计完成；V2正式Strategy API调用已修正；完整执行模拟器和V3适配待后续实施。
3. 证据与稳健性：完整设计，代码尚未实施。
4. 模型研究：完整设计，代码尚未实施；禁止提前运行优化。
5. 能力扩展：完整设计，代码尚未实施；受历史行业概念时点数据覆盖约束。
6. 运营与治理：晋级门禁基础函数已实施；漂移监控、变更提案及审批记录待实施。

### 验收声明
- 本轮仅提交研究层内部基础代码、测试和设计文档；未改受保护层及报告层。
- 研究层基础单测尚未在目标Python/Runner环境执行；不得宣称测试通过。
- 历史数据、研究输出和云端资产均未删除、覆盖、迁移或清理。
- 跨对话恢复：先读9.112–9.113及docs/RESEARCH_LAYER_ARCHITECTURE.md、docs/RESEARCH_LAYER_IMPLEMENTATION.md；核对HEAD和PR，再按六阶段继续。


## 9.114 报告层一次性实现、质量溯源/重生成及归档工作流阻塞（2026-12-07，北京时间）

### 本轮授权与实施范围
用户要求一次性完成14:40/15:30邮件正文和模板职责拆分、结果读取及质量检查、报告版本溯源/manifest、历史报告重生成、GitHub报告归档器、离线测试和架构验收。代码问题直接修复；新旧代码/工作流冲突需明确报告，不擅自突破已确认的分支和工作流规则。

### 已完成代码
- 14:40邮件模板、正文、内嵌图表和CSV附件选择迁入Reporting；Notifications只负责SMTP凭据检查、MIME和发送。
- 15:30邮件模板、正文、图表和附件选择迁入Reporting；Notifications只负责交付。
- 两类邮件均保存HTML/纯文本正文快照，不保存凭据或收件人隐私配置。
- 09:26竞价分析结果已接入Reporting；报告产物放在独立auction-report目录，不覆盖auction-analysis原分析manifest。竞价规则未配置时仍只显示未配置，不推导买入建议。
- 新增 `ashare/reporting/lifecycle.py`：结果/附件质量检查、数量一致性、候选图表检查、manifest、SHA256和GitHub reports分支追加归档。
- manifest包含报告类型、交易日/研究窗口、北京时间、决策时点、run_id、运行代码SHA、输入版本、策略/参数版本字段、参数哈希、质量检查、产物SHA256、通知状态和归档状态。
- 新增 `ashare/reporting/rebuild.py`：从已保存结果重生成14:40、15:30、09:26、历史回放、参数优化报告；不重跑上游采集/分析/策略/研究计算，不覆盖原报告。
- GitHub归档器按报告类型/日期/run_id写入reports分支，拒绝覆盖已有路径；先提交产物，再追加manifest归档commit，manifest记录产物commit SHA。
- 归档无写token时明确标记 `BLOCKED_MISSING_WRITE_TOKEN`；质量未通过时标记 `BLOCKED_QUALITY_FAILED`；只有远端分支提交成功才标记ARCHIVED。
- 新增固定样本测试 `test_reporting_email_templates.py`、`test_reporting_lifecycle.py`、`test_reporting_rebuild.py`，保留原竞价和MIME测试。

### 最新代码/分支核对
- 本轮期间发现同一重构分支有并行研究层提交（包括研究层基础实现及V2回放输出目录隔离）；没有覆盖或回滚这些最新提交。
- 以研究层最新提交 `439185cd22` 为本轮报告层diff基线，核对至报告层最新实现HEAD时，修改文件只涉及Reporting、Notifications、orchestration、报告层测试工作流和报告层测试；Collectors、Analysis、Strategies、Research、Storage、data均无diff。
- 未修改main、reports分支现有报告数据、原始行情/板块/成分数据或云端资产；未触发生产/研究任务或正式邮件。

### 尚未完成的实际验收与工作流阻塞
1. 测试工作流 `.github/workflows/reporting-layer-tests.yml` 只在重构分支更新，默认分支同名文件路径返回404；当前不能通过既定repository_dispatch触发。没有改成push/workflow_dispatch，也没有声称测试通过。
2. main分支 `four-board-afternoon-scan.yml` 和 `four-board-daily-close-analysis.yml` 当前均为 `permissions: contents: read`，无法把报告推送到reports分支。
3. main分支15:30工作流未显式传入SMTP_HOST/SMTP_PORT/SMTP_USER/SMTP_PASSWORD/EMAIL_TO；除非Runner另有全局环境配置，否则当前通知会因缺少凭据失败。
4. 归档器代码已完成，但没有首份报告实际归档到reports分支。必须取得写权限，并完成远端commit/路径/manifest SHA验证后，才可验收归档成功。
5. 目标self-hosted Runner单测尚未执行。当前执行环境无法访问GitHub网络，也没有可用的repository_dispatch调用动作；不以本地猜测替代云端验收。

### 需要用户批准的最小工作流变更
若要完成真实测试和正式归档，需要用户批准：
- 将仅repository_dispatch触发的报告层测试工作流同步到main默认分支（保持无push/workflow_dispatch触发）。
- 将14:40、15:30工作流的GITHUB_TOKEN权限调整为contents:write，并在运行任务环境中提供该token给 `ASHARE_GITHUB_ARCHIVE_TOKEN`。
- 如需15:30正式邮件交付，在15:30工作流中显式注入现有SMTP secrets。
未获批准前不修改main工作流、不尝试其他token、不启动任务。

### 验收状态
- 报告层代码职责与实现：IMPLEMENTED。
- 质量检查、manifest和重生成：IMPLEMENTED，目标Runner测试PENDING。
- GitHub归档器：IMPLEMENTED，运行工作流写权限BLOCKED。
- reports分支实际归档：NOT VERIFIED。
- 报告层整体：IMPLEMENTED_PENDING_TEST_AND_WORKFLOW_PERMISSION_APPROVAL。
- 专项详情见 `docs/REPORTING_LAYER_REFACTOR.md`；归档规则及当前状态见reports分支 `docs/REPORT_ARCHIVE.md`。


## 9.115 报告层最终代码补强与验收边界更新（2026-12-07，北京时间）

- 09:26编排现已调用Reporting报告构建器；报告写入独立 `auction-report/<trade_date>/<run_id>/`，不覆盖原 `auction-analysis` 的分析manifest。
- 竞价报告接收市场环境状态、0926快照版本、输入完整性状态和缺失源；质量门禁要求输入完整且市场上下文可用，否则报告标记为非正式并禁止归档。
- 14:40/15:30在通知模拟模式下仍生成邮件正文快照，确保离线报告和历史重生成具备完整输入。
- 质量门禁已覆盖上游状态、市场环境状态、板块状态、全市场/候选/涨停池/竞价全池CSV数量及候选图表存在性。
- 回放报告重生成使用原始报告快照提取准确数据窗口和事件计数，再与结构化候选CSV复核；缺少快照或数量不匹配时拒绝猜测。
- 归档失败、质量失败、缺少写token分别记录到manifest；同一run_id路径不覆盖。
- 最新架构diff基线使用研究层最新提交 `439185cd22`；至报告层当前实现，Collectors、Analysis、Strategies、Research、Storage、data均无本轮diff。并行研究层提交保留，未回滚或覆盖。
- reports分支当前只更新归档规范文档，根目录尚无正式报告目录/首份报告；不得称为归档已验收。
- 当前阻塞保持：main缺少默认分支测试workflow文件；14:40/15:30主工作流仅contents:read；15:30主工作流未显式传SMTP secrets。需要用户批准最小workflow变更后，才能在目标Runner执行测试并完成远端归档验收。


## 9.116 THS历史板块数据一次性定点清理（2026-12-07，北京时间）

### 用户一次性授权
- 用户明确授权本次定位并删除THS历史数据；该授权仅适用于本次明确识别的THS历史数据，不扩展为其他数据资产或后续清理的长期授权。
- 本次仅处理GitHub `data` 分支中确认属于THS来源的历史板块日线和历史成分关系数据；不修改采集/分析业务代码、工作流或其他数据源。

### 定位与删除结果
- 原历史清单记录的旧分支 `test/ths-source-failover` 已不存在；重新在当前 `data` 分支HEAD `9d54f6b235643c0de608dbd4d8ac90e98f1e7216` 的Git tree中定位到实际THS资产。
- 删除路径：`data/market_context/ths_source_failover/akshare_ths/daily/` 下465份CSV（90行业、375概念；历史清单记录区间2026-06-01至2026-12-02、126个交易日、58,590条记录）。
- 删除路径：`data/market_context/ths_source_failover/zzshare/membership/` 下216份JSON（90行业、126概念；样本记录日期为2026-12-02）。
- 共删除681个THS历史数据文件。通过单次Git tree/commit更新data分支，提交SHA：`9883a69878e86b147f2bd0d8099e13407f3a201a`。
- 删除后重新读取data分支HEAD并核验：上述两个数据目录文件数均为0；THS旧采集诊断报告 `akshare_only_board_list.json`、`akshare_only_final_report.json` 保留；未修改data分支其他路径。

### 未执行与边界
- 当前连接能力不提供腾讯云Shell/SSH或云端文件系统浏览；因此本次只完成GitHub `data` 分支已定位数据的删除，**不能据此宣称腾讯云资产目录中的THS副本也已删除**。云端是否另有副本仍待具备云端只读目录清单能力后核实。
- 未删除任何四板块个股日线、Sina成员/行情数据、诊断报告、代码、工作流、Git历史或其他分支资产；未运行采集、资金流或成分股更新任务。


### 9.116补充：资金流与周度成分股任务边界（2026-12-07，北京时间）
- 用户进一步明确：资金流采集代码可以先开发或保留，但当前阶段不得执行真实资金流采集；本轮未触发资金流任务，也未修改资金流采集代码。
- 用户进一步明确：行业/概念成分股更新按每周一次安排在该周最后一个交易日；本轮不执行成分股更新。该时间要求不等于新浪源端周度增量接口已具备，当前原生增量能力仍需单独验证，不能以全量抓取+本地diff冒充源端增量。
- 本轮仅清理已授权的THS历史数据；未触发新浪历史行情、资金流或成分股采集任务。


## 9.117 新浪行业/概念板块历史日线采集器开发（2026-12-07，北京时间）

### 用户本轮明确授权
- 本轮仅执行“开发采集器的历史板块日线功能”。
- 仅使用新浪；不启动真实采集，不执行半年历史回补。
- 不更新成分股、不采集资金流；不修改分析层、策略层、报告层、四板块个股日线及现有实时快照工作流。
- 本轮不新增定时器或GitHub Actions工作流。

### 文件级变更
1. 新增 ashare/collectors/sina_sector_history.py：
   - 新增SinaSectorHistoryClient，使用新浪CN_MarketData.getKLineData，scale=240请求日线；板块代码原样作为symbol。
   - 新增normalize_sina_kline：日期、OHLCV解析，日期范围筛选，重复日期、缺失字段、异常OHLC和负成交量校验；amount仅在源端返回时保留。
   - 新增SinaSectorHistoryCollector.collect_range(start_date,end_date,sector_type=None)：只读现有Sina成员基准中的index_available=true板块主表；不触发成分股采集。
   - 输出按日期范围隔离到云端data/market_context/sina_sectors/history/daily/{start}_{end}/，每板块CSV及manifest/SHA256；不写GitHub data分支。
   - 任一板块失败、熔断或各板块交易日期集合不一致时拒绝发布部分数据；同一区间目录已存在时拒绝覆盖；失败原因写入诊断报告。
2. 新增 tests/unit/test_sina_sector_history.py：覆盖日期解析/筛选、重复日、异常OHLC、仅采集index_available板块、manifest、部分失败不发布、同区间不覆盖。
3. 新增 docs/SINA_SECTOR_HISTORY_COLLECTOR.md；更新 docs/market-context-data-design.md，记录职责、数据路径和验收边界。

### 重要技术限制与验收边界
- 新浪公开资料能确认CN_MarketData.getKLineData及index_zh_daily_sina用于指数历史日线，但未证明新浪虚拟行业/概念板块代码new_*/gn_*/chgn_*全部受该历史端点支持。代码目前按板块代码原样请求，属于待真实接口验证的协议实现，不代表端点已验证可用。
- 成交量/成交额单位尚未对板块历史接口完成验证，manifest标记SOURCE_NATIVE_UNVERIFIED；不进行手/股换算，也不把成交额字段缺失用估算值补齐。
- 离线Mock测试尚未在目标Runner执行；没有真实HTTP请求，没有半年历史回补，没有生产数据写入。不得宣称新浪历史板块日线已经采集成功或覆盖100%。
- 下一步真实接口验证应先抽取行业、概念各代表板块，确认HTTP状态、响应结构、字段、单位、历史起止日期；代表性样本通过后再做全板块覆盖率测试。若接口不支持板块虚拟代码，停止并报告，不得改用其他数据源或自动缩短日期区间。


## 9.118 研究层内部模块补齐与正式策略API接入（2026-12-07，北京时间）

### 用户本轮授权
- 用户要求先完成研究层内部剩余工作、通过全部测试，再提交详细文件级变更清单及理由。
- 本轮授权仅覆盖研究层代码、研究层测试和研究层文档；采集层、分析层、策略层、报告层、通知、编排、存储路径策略、工作流、main、data/reports资产继续按原边界保护。
- 不运行历史回放/参数优化，不触发生产采集、策略、正式邮件或云端清理；不合并PR。

### 当前基线
- 开始本轮实施时分支HEAD：1a156daa21bc8f5d96c14ed291727c57ff00e216。
- 实施期间并行提交新增Sina历史板块采集器，已保留该提交；本轮重新基于更新后的分支继续，未覆盖采集器及其文档/测试。
- PR #18：Draft/Open，base=main，未合并。
- 本节提交完成后须将最终commit SHA和对应验证Run补录；本轮测试通过前不得将研究层标记为全部验收。

### 研究层新增能力
- 数据集准备：将既有日线记录映射为确定性manifest、覆盖统计、只读质量诊断和就绪门禁；不复制/改写数据。
- 事件研究：为信号事件生成稳定身份，按信号日期形成cohort，并拒绝重复事件身份。
- 回放执行：增加研究用执行模型、T+1限制、涨跌停一字板不可成交、成交量参与率和共享费用/滑点计算；明确日线执行仍为代理假设。
- 证据评估：增加时间顺序walk-forward窗口、embargo、成本压力情景、因子分位统计。
- 模型与组合：增加研究候选参数走步评估、等权组合NAV/回撤账本。
- 策略实验室：新增与正式Strategy registry隔离的研究原型校验。
- Regime：新增有效日期驱动的point-in-time成分校验，缺少生效日期时阻断，不使用当前成分倒填历史。
- 运营治理：增加漂移比较、变更提案、人工晋级门禁；不写正式参数。
- V2/V3入口：加入dataset manifest、readiness、实验ID、completion和产物SHA256清单；V2/V3事件建立cohort。
- V3：候选硬参数映射至正式daily_replay参数键，并通过Strategy execute_strategy执行资格判断；研究层只保留市场/板块/收益/gap叠加过滤、研究评分和top-N选择。pattern=none不再进入候选空间。

### 文件级变更范围
- 新增：ashare/research/events/__init__.py、events/sampling.py。
- 新增：ashare/research/replay/execution.py、strategies/__init__.py、strategies/formal_adapter.py。
- 新增：ashare/research/evaluation/robustness.py、scoring/__init__.py、scoring/factors.py。
- 新增：ashare/research/optimization/walk_forward.py、strategy_lab/__init__.py、strategy_lab/prototypes.py。
- 新增：ashare/research/regime_studies/__init__.py、regime_studies/point_in_time.py、portfolio/__init__.py、portfolio/ledger.py。
- 新增：ashare/research/monitoring/__init__.py、monitoring/drift.py、research/runtime.py。
- 修改：ashare/research/replay/daily_v2.py、ashare/research/optimization/daily_v3.py、ashare/research/backtest/daily_v3.py。
- 修改：tests/unit/test_research_foundation.py、tests/unit/test_optimizer_ab_integration.py。
- 修改：docs/RESEARCH_LAYER_IMPLEMENTATION.md、本台账。
- 本轮研究层提交只包含上述研究层代码/测试/文档路径；并行Sina采集器及其文档/测试保留在同一分支，但不是本轮修改对象。

### 测试计划与验收
- 使用现有 .github/workflows/analysis-layer-tests.yml，不改workflow定义。
- test_research_foundation.py通过已被workflow执行的研究集成测试模块导入，确保现有unit-test命令覆盖新增基础测试。
- 需在最新commit上核验compileall和完整unit/regression命令成功；Run需为当前HEAD，不能用早期Run代替。
- 单元测试不等于真实历史回测验收；不运行长时回测/优化。
- 未完成当前HEAD的CI成功核验前，状态为 IMPLEMENTED_PENDING_TEST。

### 安全边界
- 未修改任何受保护层、workflow、main、data/reports资产及云端文件。
- 没有执行历史回放、参数优化、生产任务、邮件、数据迁移或清理。


## 9.119 研究层代码验证结果（2026-12-07，北京时间）

### 代码与PR
- 研究层实现代码验证SHA：af018a9c52082125403d4359f60279bcaa03e8fb。
- PR #18仍为Draft/Open，base=main，未合并。
- 代码提交后仅追加了本节和研究层实施文档的验收结果；未改变业务代码。

### 云端验证证据
- Run：47742876440 — Analysis Layer Unit Tests and Cloud Data Validation。
- Run链接：https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47742876440
- Runner：Tencent Cloud self-hosted。
- 结果：SUCCESS；Python compileall PASS；现有unit/regression命令共106项测试，结果OK。
- 本Run在准确的代码SHA af018a9c52082125403d4359f60279bcaa03e8fb上执行，包含经test_optimizer_ab_integration.py导入的ResearchFoundationTests和研究/策略集成测试。
- 同一Run的只读云端日线/股票池/板块快照验证为PASS_WITH_WARNINGS，critical_findings=0。警告仅为当前未找到持久化的09:26、14:40、15:30市场上下文快照；这不是研究单元测试失败，也未修改任何数据。
- 验证范围为现有analysis-layer-tests.yml所定义的编译、106项单元/回归测试和只读云端数据检查；不代表仓库所有测试文件、真实历史回放或参数优化均已执行。

### 早期失败与修复记录
- Run 47742335995首轮发现walk-forward测试样本日期使用d0/d10字符串，导致字典序比较测试误报；将fixture改为两位数字日期。
- Run 47742586292再次发现另一个walk-forward测试仍使用未补零日期；继续修复该fixture。
- 同时为walk_forward_windows增加日期必须严格递增且唯一的输入校验，并为prepare_dataset增加空板块范围/反向日期范围保护。
- 最终Run 47742876440在上述修复后通过，106项测试全部OK。此前失败Run保留作审计，不删除、不隐藏。

### 验收结论
- 研究层基础模块、V2/V3研究入口接入和正式Strategy API调用路径：IMPLEMENTED。
- 本轮现有云端编译/单元/回归测试：VERIFIED_EXECUTION。
- 只读云端数据检查：PASS_WITH_WARNINGS（缺少三个时点的板块快照，0 critical findings）。
- 未运行历史V2回放、V3参数优化、真实采集、正式邮件或任何生产任务。
- 跨层限制R-04/R-05/R-06/R-07仍有效；本轮未修改Analysis/Collectors/Reporting等受保护层。


## 9.120 新浪行业/概念板块半年历史日线手动工作流入口（2026-12-07，北京时间）

### 用户授权与配置
- 用户明确批准在main默认分支新增一个独立手动工作流，用于执行新浪行业/概念板块历史日线回补。
- 新增文件：`.github/workflows/sina-sector-history-backfill.yml`（仅main）。
- main提交：`466b2bb64fce1c9e999da043a5f5f777891dff70`。
- GitHub已识别该workflow，workflow ID：`443648225`，状态：`active`。
- 仅`workflow_dispatch`手动触发；无schedule、push或其他自动触发器。
- 运行位置：Tencent Cloud self-hosted Runner；先调用main上的`_cloud-code-bootstrap.yml`，业务代码固定从`refactor/ashare-business-system`获取，不执行main中的Python业务代码。
- 固定历史范围：2026-06-01至2026-12-04（北京时间交易日期）。
- 执行前运行采集器离线单元测试；这不是代表板块真实HTTP测试，也不改变用户跳过代表板块测试、直接全量采集的决定。

### 执行边界
- 只调用`SinaSectorHistoryCollector.collect_range()`，读取既有新浪成员基准中`index_available=true`的行业/概念板块。
- 不刷新/更新成分股，不采集资金流，不触发09:26/14:40/15:30实时快照，不触发四板个股日线、分析、策略、报告或邮件任务。
- 数据只写云端`data/market_context/sina_sectors/history/daily/2026-06-01_2026-12-04/`；诊断写云端diagnostics目录；不回传GitHub。
- 任何板块失败、熔断或日期集合不一致时，采集器拒绝发布部分数据并保存诊断；已有区间目录时拒绝覆盖。
- 成交量/成交额单位仍标记为未验证；不进行单位换算。
- workflow已创建但尚未触发；没有真实HTTP请求或云端数据写入。真实采集结果待用户在GitHub Actions页面手动启动后核验。


## 9.120 研究层模块能力补充（2026-12-07，北京时间）

- Factor研究新增tie-aware Spearman秩相关，配合分位数组分析因子单调性。
- Strategy Lab新增纯内存prototype执行入口，执行结果明确标记research_only，不注册生产Strategy、不持久化、不产生订单。
- Regime studies新增基于有效日期成分关系的板块均值/中位数收益和个股相对板块收益；缺少point-in-time成分日期仍会阻断。
- Portfolio新增板块/策略/个股敞口权重、单股最大集中度和跨策略个股重叠统计。
- 新增对应单元测试4项；与原有106项合计，后续当前HEAD验证目标为110项。
- 本补充只改Research模块、Research测试和研究文档；不涉及其他层和任何数据资产。


## 9.121 研究层扩展模块最终测试验收（2026-12-07，北京时间）

### 最新代码与PR
- 最新研究层代码SHA：0883a495e897c01b96ef085675dc495db094ed31。
- PR #18：Draft/Open，base=main，未合并。
- 本节仅记录验收证据；不改变已验证代码。

### 当前HEAD云端验收
- Run：47743561979 — Analysis Layer Unit Tests and Cloud Data Validation。
- 链接：https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47743561979
- Run状态：SUCCESS；执行SHA与研究层代码SHA一致。
- compileall：PASS。
- 单元/回归测试：110 tests，OK。
- 只读云端日线/股票池/市场上下文检查：PASS_WITH_WARNINGS，critical_findings=0。
- 警告：没有持久化的09:26、14:40、15:30市场上下文快照。该警告不影响110项代码测试通过，但说明当前云端快照数据不完整；本轮没有修改数据。

### 补充Strategy Layer验收
- Run：47742754444 — Strategy Layer Unit and Contract Tests。
- 链接：https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47742754444
- 状态：SUCCESS，63 tests，OK；验证SHA为3eea2dcf5abc779081f314e9525dc2580e80a461。
- 该Run早于最后4项研究工具补充；最终Research工具以当前HEAD Run 47743561979的110项测试为准。

### 最终范围与边界
- 本轮研究层新增事件cohort、执行/成本模型、走步与成本压力评估、因子秩相关、原型隔离执行、point-in-time板块相对强度、组合敞口/集中度/跨策略重叠、漂移与治理工具。
- V2/V3实验入口、数据集manifest/readiness和产物版本链路已接入；V3资格判断经正式Strategy API。
- 本轮未执行真实历史回放/参数优化，不触发采集、生产扫描、邮件、云端清理或数据迁移。
- 研究层代码与当前定义的测试套件已通过；仓库中未被现有工作流调用的其他测试文件、真实历史结果质量和真实成交可执行性不在本次测试结论内。
- R-04原始文件审计、R-05历史行业/概念point-in-time数据、R-06采集源/字段/频率扩展、R-07报告结构化输出边界仍需另行确认；未修改这些受保护层。


## 9.116 主分支统一与报告层归档接入（2026-12-07，北京时间）

状态：`IMPLEMENTED`（代码与工作流已提交；离线测试及归档实测待验收）。

- 用户已明确确认：最终仅 `main` 承担正式代码和业务工作流；`reports` 仅承担报告及附件归档。其他分支不再保留GitHub Actions工作流；分支本身及其历史资产不因此删除。
- `main` 已合入重构分支最新业务实现。合并提交保留 `main` 与 `refactor/ashare-business-system` 的双亲历史；最新研究层的后续5个提交也已同步。当前业务代码固定以 `main` 为唯一来源。
- 迁移保留了原 `main` 独有工作流及配置；未把历史 `output/` 产物复制到正式代码分支，未删除/改写原始数据、`data` 分支或任何历史输出。重构分支中的旧输出资产仍保留在原分支。
- `.github/workflows/_cloud-code-bootstrap.yml` 已固定从 `main` 解析并下载代码SHA。为避免旧工作流参数造成中断，bootstrap暂时接受旧 `code_ref` 输入但忽略它；实际下载源始终是 `main`。当前main工作流中非迁移类调用方的 `code_ref` 已统一改为 `main`。
- 14:40与15:30报告工作流均设置 `permissions: contents: write`，并将 `github.token` 注入 `ASHARE_GITHUB_ARCHIVE_TOKEN`；15:30工作流显式注入已有SMTP Secrets。14:40原有SMTP注入保留。
- 报告层测试工作流已进入默认分支 `main`，仍仅由 `repository_dispatch: reporting-layer-tests` 触发；没有增加push或workflow_dispatch触发。
- `ashare/reporting/lifecycle.py` 的manifest日期校验缺陷已修复：正确从交易日期/研究窗口末日取得日期，并修正日期正则转义。
- 本轮尚未执行报告层测试、真实报告归档或生产任务。正式采集、扫描、竞价通知、邮件发送、回测和优化均未触发。测试触发和实际归档需分别以Run与reports分支产物验收，不得仅凭代码提交标记完成。
- 当前剩余事项：完成其他分支workflow文件清理；触发并验收离线报告层测试；更新reports归档规范；必要时修复测试暴露的问题；最后仅允许归档TEST样本，不发送正式邮件、不运行生产业务任务。


## 9.117 非主分支工作流清理及核验（2026-12-07，北京时间）

状态：`IMPLEMENTED`（已逐分支提交并复核）。

- 仓库当前共28个分支：`main` 为唯一正式代码/业务工作流分支；`reports` 为报告归档专用分支。
- 其余26个分支均已核对：其中22个分支原有443个 `.yml/.yaml` workflow文件，已逐分支删除；另外4个分支原本没有workflow文件。
- 清理仅删除非main分支的GitHub Actions workflow文件，不删除分支、不重置提交历史、不删除任何代码、数据、历史输出、报告或其他资产。非workflow辅助文件（例如workflow目录中的.txt）不属于本次删除范围。
- 清理后已逐分支复核：所有非main分支的 `.github/workflows/*.yml/.yaml` 数量均为0；main保留14个workflow文件；reports分支无workflow文件。
- 报告层测试workflow已在main，触发器保持repository_dispatch only；本轮没有创建测试Run，因此测试状态仍为待执行。未触发任何生产工作流。
- 首份报告尚未归档至reports；不能将归档器配置或分支文档更新等同于实际归档成功。


## 9.118 reports归档分支workflow清理补充（2026-12-07，北京时间）

- 复核发现：`reports`分支最初从main创建时继承了12个业务workflow文件。此前主分支清理统计未包含该归档分支；本轮已按“reports仅用于报告存档”原则，将这12个继承workflow全部删除。
- 清理后复核：`reports`分支workflow数量为0，仅保留归档规范及报告归档内容；不会在reports分支执行采集、分析、扫描、邮件或研究任务。
- 最终状态：main保留14个workflow；reports保留0个workflow；其余26个分支均保留0个workflow。分支、提交历史及数据/报告资产均保留。


## 9.119 reports分支内容收敛（2026-12-07，北京时间）

- reports分支创建时还包含从main复制的通用README、配置、依赖文件及项目文档。本轮按“reports仅负责报告存档”进一步收敛：移除27个与报告归档无关的重复文件，仅保留 `docs/REPORT_ARCHIVE.md` 作为归档规范。
- reports分支当前不含业务代码、配置、依赖、业务workflow；后续只追加 `reports/{daily,auction,research,test}/...` 报告目录和必要归档规范。
- 这27个文件在main分支仍保留原件；本次没有删除main中的任何文件或数据资产。

## 9.122 main唯一业务源与旧分支隔离（2026-12-07，北京时间）

- 用户最新明确确认：main是唯一正式业务代码与业务工作流分支。此前“main只负责调度、业务代码从refactor分支获取”的规则已被本次决定覆盖，不再作为现行执行规则。
- 已核验报告图表底层绘制、14:40/15:30图表生成和邮件模板在main与refactor/ashare-business-system中的blob SHA一致，代码已经在main，无需重复搬运。
- 已修改 .github/workflows/_cloud-code-bootstrap.yml：只接受 code_ref=main 或空值；传入任何其他分支（包括旧refactor）立即失败；实际下载始终固定main。提交：bfa170c5330b4be69ee44a483ad6f50b53b2733b。
- 当前已知main正式workflow调用方均传入 code_ref: main；仍需对全部workflow做完整静态引用复核和离线集成测试。
- 28个分支中，data和reports必须保留其既定职责；其他开发/测试分支已完成workflow YAML清理，但多条分支仍包含main没有的历史数据、输出、报告或迁移清单。分支删除会破坏这些资产的可追溯入口；在完成逐分支资产复制、SHA校验和台账登记前不得删除。
- GitHub连接器当前未提供分支删除/保护规则写入或workflow dispatch操作；因此本轮不能声称已删除/锁定旧分支，也不能声称已触发完整测试。当前能确认的是旧分支workflow入口已清理、bootstrap不再接受旧代码源。
- 全量main测试仍待执行：先运行编译、所有离线单元/契约/回归测试及报告归档模拟；不触发生产采集、扫描、竞价、正式邮件、历史回测或优化。


## 9.123 云端存储生命周期、Runner审计与迁移预留（2026-12-07，北京时间）

- 用户要求暂不增加独立云硬盘，实施资产管理程序整改、Runner优化、长期存储管理，并为未来云硬盘挂载或COS迁移预留接口。
- 本轮不购买/挂载云硬盘，不配置COS桶，不迁移数据；不删除/覆盖/移动正式资产、历史数据、报告、研究结果、代码快照、压缩包或Runner目录；不卸载、注销、重启Runner服务。
- main为唯一正式代码/工作流分支；reports仅报告归档；其他分支不保留Actions工作流；GitHub原始数据永久保留。
- `ashare/storage/paths.py`已增加`ASHARE_CLOUD_ASSET_ROOT`统一资产根路径配置，默认仍为`/var/lib/ashare-cloud-assets`；可选挂载检查会在挂载缺失时失败关闭。提交：`ee374d88740b953b3eb9a28183906b8ffb7a0093`。
- 本节新增`ashare/storage/lifecycle.py`资产分类、`ashare/storage/runner_audit.py`只读审计、对应单元测试和`docs/CLOUD_STORAGE_AND_RUNNER_POLICY.md`。
- COS当前仅作为未实现后端占位；设置cos时明确停止，不会回退写本地磁盘。
- 主业务工作流后续统一改为Repository Variables根路径；默认路径不变。Runner工作流设置`PYTHONDONTWRITEBYTECODE=1`和`PIP_NO_CACHE_DIR=1`，减少新增pyc和pip缓存；未清理旧缓存。
- 新增存储测试工作流，只执行存储单测和Runner只读审计，不运行采集、策略、研究回测、报告或邮件。
- 真实Runner服务停用/缓存清理仍需基于云端审计结果另行决定；本轮不做服务级变更。云硬盘/COS迁移未启动，需未来单独授权。

## 9.124 main全量离线测试入口与旧PR隔离（2026-12-07，北京时间）

- 新增main手动测试工作流：.github/workflows/main-offline-full-validation.yml；唯一触发器为workflow_dispatch，不含schedule、push或repository_dispatch。工作流使用腾讯云self-hosted Runner，代码由main bootstrap提供。
- 测试范围：安装项目依赖和matplotlib；compileall覆盖ashare与tests；运行tests/下完整unittest discover；检查main工作流中不允许出现旧业务分支引用。
- 隔离措施：数据、结果、研究、诊断和缓存均写入本次Run的runner.temp临时目录；SMTP与GitHub报告归档token显式置空；不调用生产采集、扫描、竞价、正式邮件、回测或优化。
- 为避免将测试工作流自身的审计字符串误判为旧分支引用，静态检查已排除main-offline-full-validation.yml自身；workflow触发键使用引号，保持仅手动触发。最新workflow提交：51ffaa72d43297680d930ce2e1243535b399b72b。
- 当前尚未取得有效测试Run。可查询到的相关Run（47751529790、47751587628、47752000213）均为failure，且GitHub连接器未返回任何job记录或测试日志；无法据此判断失败原因，也不能视为测试执行或通过。当前workflow文件已核验为仅workflow_dispatch；仍需通过Actions页面手动触发，并以实际job日志和测试数验收。
- PR #17（task/auction-pool-limit-price-rounding）已关闭但未合并；分支保留。其独有变更涉及09:26竞价、市场环境采集/分析和策略接口，约241 commits/73 files，未迁入main。因涉及受保护层，任何迁移前必须向用户逐项说明并取得二次确认。
- PR #18（refactor/ashare-business-system）已合并并关闭；旧refactor分支仍保留历史引用。其当前相对main仅有workflow清理差异，且代码主体已在main。旧分支不再是运行时来源。
- 旧开发/测试分支的workflow YAML已清理，bootstrap拒绝非main代码源；但分支删除及分支保护规则修改当前连接器不支持。并且多条旧分支含有main没有的原始数据、历史输出、图表、报告或迁移manifest，必须保留资产可追溯性，不可批量删除。
- 当前结论：main-only代码源和自动工作流隔离已实施；全量离线测试待手动运行；旧分支物理删除/只读锁定未完成；PR #17独有功能迁移待用户二次确认。


## 9.124 存储整改第一轮验收与云端Runner实测（2026-12-07，北京时间）

### 已提交的实现
- 资产根目录配置：`ashare/storage/paths.py`；默认根路径保持`/var/lib/ashare-cloud-assets`。
- 生命周期分类：`ashare/storage/lifecycle.py`；只分类、不删除；正式资产与未知资产默认保护。
- Runner审计：`ashare/storage/runner_audit.py`；只读读取服务、进程、安装目录、工具缓存和代码快照，不修改服务或文件。
- 云端存储规范：`docs/CLOUD_STORAGE_AND_RUNNER_POLICY.md`；架构总览同步更新`docs/ARCHITECTURE_TARGET.md`。
- 主业务工作流的存储根路径已改为Repository Variables配置，默认值不变：`auction-analysis.yml`、`four-board-1440-collection.yml`、`four-board-afternoon-scan.yml`、`four-board-daily-close-analysis.yml`、`four-board-daily-close.yml`、`market-constituents-sina-baseline.yml`、`market-constituents-sina-weekly.yml`、`market-indices-sina.yml`、`sina-sector-history-backfill.yml`、`universe-initialize-cloud.yml`及`_cloud-code-bootstrap.yml`。
- 上述主业务工作流设置`PYTHONDONTWRITEBYTECODE=1`与`PIP_NO_CACHE_DIR=1`，防止新增pyc和pip下载缓存持续堆积。
- bootstrap增加后端与挂载点前置检查：当前只允许filesystem；未来启用挂载检查时，未挂载会在创建结果目录前停止。
- `ashare/diagnostics/market_source_comparison.py`改为通过统一`diagnostics_root()`输出，避免硬编码系统盘路径。
- `auction-analysis.yml`移除本轮环境变量合并产生的重复`PYTHONDONTWRITEBYTECODE`键。

### 自动化测试
- 存储测试工作流：`Storage Layer Tests and Read-Only Runner Audit`。
- Run `47751837558`：18项存储路径、生命周期和审计单元测试全部通过；Runner只读审计成功。
- Run `47752158855`：18项测试全部通过；详细Runner审计成功。
- Run `47752512639`：18项测试全部通过；详细Runner审计成功。
- Run `47753211373`：增加Git快照HEAD/工作区只读核验后的审计，状态PENDING，待结果；未因此暂停或修改任何业务任务。

### 云端只读审计结果（Run 47752773220）
- 系统盘：总容量约42.16GB，已用约25.04GB，可用约15.27GB，使用率59.40%；当前资产根目录仍在系统盘挂载体系内（`is_mount=false`）。
- 正式资产：`current`约3.59GB；`runtime/results`约50MB；`runtime/simulations`约472MB；`runtime/research`当前为空。
- 运行资产：`runtime/code`约8.59GB；`runtime/diagnostics`约689MB。
- 代码快照：84个目录，其中77个含Git元数据、78个pack文件，pack总量约2.24GB；另有7个已采用`.source_sha`标记的轻量快照。旧快照存在明显的Git元数据堆积可能，但在逐目录验证HEAD、工作区状态和引用关系前，不得清理。
- Runner服务：`tencent-cloud-runner`与`tencent-cloud-runner-2`两个systemd服务均显示active/running，两个Listener进程均存在；本次工作进程在不同Run中分别被两套Runner接收，不能把其中一套简单视为闲置。
- Runner安装目录：`/opt/actions-runner`约2.07GB，其中`_work/_tool`约736MB、`externals`约599MB、`bin`约85MB；`/opt/actions-runner-2`约1.65GB，其中`_work/_tool`约565MB、`externals`约599MB、`bin`约85MB。
- 迁移压缩包`ashare-cloud-assets-47330405782.tar.gz`仍约1.44GB；未读取内容、未删除、未移动。
- 所有审计均为只读，`deletions_performed=0`，`services_changed=0`。

### 当前结论与未完成事项
- 第二步的路径统一、生命周期规则、未来挂载配置、缓存增长抑制已实施；旧代码快照和其他缓存尚未清理。
- 第四步已完成Runner实测和不增加新缓存的代码侧优化；由于两套Runner均在运行且均被工作流使用，停用任何一套会影响并发/排队能力，暂不擅自停用。
- 代码快照旧Git元数据核验仍待Run `47753211373`；即使核验通过，也只形成可清理候选清单，仍需用户单独授权才可删除Git元数据。
- 第五步已完成云硬盘挂载路径预留和COS未实现后端保护；当前没有新增云硬盘、没有配置COS、没有切换Repository Variables、没有迁移任何资产。
- 任何后续清理、Runner停用、正式存储根切换、云硬盘/COS迁移，均须另行明确授权。


## 9.125 挂载失败关闭补强与旧代码快照Git元数据核验（2026-12-07，北京时间）

- 补强`ashare/storage/paths.py`：云端调用`data_root()`、`results_root()`、`research_root()`、`diagnostics_root()`时，即使显式设置了各自的路径覆盖变量，也必须先通过统一资产根目录的backend与mount检查，避免绕过挂载保护。
- 新增两项单测：显式`ASHARE_DATA_ROOT`不能绕过挂载要求；显式`ASHARE_RESULTS_ROOT`不能在未挂载的系统目录中创建结果目录。最终存储测试Run `47753797614`待完成，完成前不标记这两项测试已验证。
- Run `47753211373`完成只读Git快照逐目录核验：84个快照目录，77个含Git元数据，78个pack文件约2.24GB；其中58个根级代码快照的HEAD与目录SHA一致、跟踪文件工作区干净且含`ashare/orchestration/runner.py`，其根级Git元数据合计约1.66GB。
- 这58个目录只是**潜在可压缩候选**，不是已授权删除项。后续如用户授权，可先为每个快照写入并验证`.source_sha`标记，再仅移除这些已验证快照的根级`.git`元数据；不得碰未验证目录、嵌套`repo/.git`、工作树文件、其他正式数据或迁移压缩包。
- 两套Runner仍均为active，且不同审计Run分别由两套Runner执行；未停用任何服务。服务级优化仍待用户另行确认。
- 最新Runner审计脚本已不再输出Runner配置中的服务URL字段；此前审计报告保留在diagnostics中，不做覆盖或删除。


## 9.126 代码快照元数据容量口径说明（2026-12-07，北京时间）

- Run `47753211373`报告的58个候选根级`.git`目录合计约1.66GB，是按目录内文件路径大小累加的元数据体量，不等同于已确认可释放的物理磁盘空间。
- Git pack/对象文件可能存在跨快照硬链接；删除一个路径不一定释放对应物理空间。任何清理前必须追加检查`st_dev/st_ino/st_nlink`，计算唯一inode和候选目录之外的链接，并以`du`/文件系统实际占用交叉验证。
- 只有在硬链接核验、活动Runner工作目录/活动工作流引用检查、`.source_sha`标记写入与回读验证全部通过后，才可形成精确删除清单；当前仍未授权删除任何`.git`目录。


## 9.127 最终存储层回归验证通过（2026-12-07，北京时间）

- 最终存储测试Run：`47753797614`，结论SUCCESS。
- 20项测试全部通过（存储路径、显式路径覆盖下的挂载失败关闭、资产生命周期分类、Runner审计目录统计）。
- Runner只读审计步骤成功；新版本审计输出不再包含Runner配置中的服务URL。
- 本Run没有执行数据清理、迁移、Runner服务停用或正式业务任务；`deletions_performed=0`、`services_changed=0`。
- 至此，本轮代码级存储整改、路径配置预留、生命周期策略、Runner只读审计及文档台账均已完成并通过存储层测试。旧Git元数据候选和Runner服务级调整仍等待进一步核验/授权。


## 9.128 策略表现监测、历史回溯与反馈子系统设计基线（2026-12-07，北京时间）

### 用户确认的方向
- 用户认可本轮讨论形成的整体方案，要求将完整方向记录为长期设计基线，后续子系统开发必须持续遵循同一框架。
- 正式名称：Strategy Performance & Feedback（策略表现监测、历史回溯与反馈子系统）。
- 这是研究层长期子系统，不是单一周期回测脚本，也不是自动修改正式策略参数的系统。
- 当前记录的是设计批准，不代表该子系统的推荐快照、每日跟踪、周期评估、影子策略或自动工作流已经实现。

### 唯一详细设计文档与关联位置
- 详细规范：`docs/STRATEGY_PERFORMANCE_FEEDBACK.md`（V1.0）。
- 研究层实施映射与进度：`docs/RESEARCH_LAYER_IMPLEMENTATION.md` 第12节。
- 研究层总架构：`docs/RESEARCH_LAYER_ARCHITECTURE.md`。
- 本节为主台账唯一索引；后续任何对该子系统的修改、扩展、验收或跨对话恢复，均须先读取上述文档和本节最新后续更新。
- 本次文档提交：详细设计 `132327b7abb5c1e5708d975b03a195d883d62230`；实施文档映射 `542f5be6d2fcc860feff479b08c2e73bdd337fe1`。

### 运行周期与观察窗口（初始建议基线）
- 每次正式推荐后冻结推荐事件快照。
- 每个交易日更新推荐结果跟踪。
- 每周进行短期表现监控和异常预警；预警只触发调查，不触发正式策略修改。
- 每月进行完整效果评价、归因和候选研究。
- 每季度进行长期有效性和市场环境覆盖审查。
- 初始观察窗口：20、60、120个交易日，并保留更长历史和跨市场环境验证。
- 候选/影子策略初始观察门槛：至少20个交易日、目标至少100个有效推荐事件；这只是待校准的流程门槛，不是统计可靠性保证。须同时评估事件相关性、有效样本量、置信区间和市场环境覆盖。
- 正式策略通常每月最多一次版本晋级。不得为了按期产出而强制修改参数。

### 策略版本和治理
- 并行保留Formal/Baseline正式基准、Candidate研究候选、Shadow影子策略三条轨道。
- 新旧策略必须在相同时间、股票池、输入可用性、执行模型和成本假设下比较。
- 研究预警可随时触发；策略变更不能随预警自动触发。
- 研究结论允许为保持不变、继续收集证据、缩小适用范围、拒绝候选、继续影子观察或建议人工审查。
- 研究层不得自动覆盖正式参数、评分权重、硬条件、启停状态或生产配置；正式策略层实际修改仍须单独明确授权。评分不得放宽或替代正式硬条件。

### 推荐快照、样本成熟和重复信号
- 每次推荐必须冻结事件ID、股票/板块、决策时点、参考价格定义、推荐类型、策略/参数/评分版本及哈希、触发条件、排名、当时市场/行业概念上下文、数据版本和就绪状态。
- 历史评价必须使用当时真实存在的策略版本和时点数据；缺少历史快照时只能标记为重建/代理研究，不得冒充真实正式推荐历史。
- 样本区分已成熟、观察中、数据阻塞及停牌/退市等特殊情况；未成熟样本不得算失败或静默剔除。
- 同时维护信号事件统计（每次推荐都计）和独立交易机会统计（按明确规则合并同股重复信号），两者不可混成一个胜率。

### 四种表现评价口径
1. 信号潜力：MFE、MAE、最大有利/不利波动、达到收益阈值所需时间；不等于可实现收益。
2. 固定持有期：次日、3、5、10个交易日等成熟窗口；明确买入参考价、复权和样本口径。
3. 退出规则模拟：止盈、止损、移动止盈、MA5退出、时间退出等逐规则独立评价。
4. 可成交与组合模拟：T+1、涨跌停、停牌、排队/流动性、仓位、手续费、税费、滑点和资金约束。
- 日线OHLC不能确定同一交易日最高/最低价先后顺序；止盈止损同日触发时必须使用更细粒度证据或明确保守规则，不能默认有利成交。日线执行结果必须标记为代理，不得称为真实成交验证。

### 评价、归因和对照
- 胜率不得单独作为优化目标。同步评价均值/中位数/复合及成本后收益、期望收益、盈亏比/Profit Factor、最大回撤、尾部风险、波动、连续亏损、持有时间、资金利用率、成交率和统计不确定性。
- 按市场环境、四板、行业概念（时点正确）、流动性、信号类型、推荐类型、评分区间、持有期等拆分。
- 分析失败原因，包括市场/板块走弱、入场过晚、过度偏离、异常成交量、高位加速、流动性、涨跌停不可成交、时点问题及数据缺陷；原因必须由证据验证。
- 设置正式策略/候选策略同期对照、宽基市场参照及可用的行业/概念对照；不能把市场普涨误认为策略自身优势。
- 额外评价同股重复推荐、并发信号、资金竞争、板块/个股集中度、跨策略重叠和组合资金曲线。

### 研究层到策略层的反馈契约
- 研究层输出结构化、带版本的变更提案，必须包含问题、证据窗口、数据/代码/特征/策略/参数/评分/成交模型版本、基准和候选差异、样本成熟度与有效样本量、市场环境覆盖、成本与可成交假设、走步/样本外/压力测试、数据限制、风险及建议状态。
- 反馈状态可为不调整、补充证据、拒绝、继续影子验证或READY_FOR_HUMAN_REVIEW。
- 研究晋级门禁最多进入人工审查；不直接部署，不写正式生产配置。

### 实施顺序（必须按阶段推进）
1. 推荐事件契约：盘点真实正式推荐输出及调用方，定义不可变快照、身份、价格/时间语义、版本链和重复信号分组。
2. 结果跟踪与成熟度：建立每日只读跟踪，处理复权、停牌、退市、缺失数据、成熟度及覆盖率。
3. 成交与退出模型：定义买入/卖出时点、T+1、涨跌停、成交/排队、日线歧义、成本、滑点、流动性和组合约束。
4. 评价与归因：指标、事件/机会/组合三类口径、环境分组、失败分析、对照组和统计不确定性。
5. 漂移、候选和影子对照：周度预警、月度评价、候选优化、走步、压力测试和同期影子比较。
6. 反馈治理与定时：结构化提案、人工审批和审计链路完成后，才讨论周期工作流及其隔离配置。
- 不得跳过前置数据契约直接创建定时工作流，不得因设计获批就启动长历史回补、全量回测/优化或生产任务。

### 权限和资产边界
- 本子系统遵循研究层既有跨层权限：对采集、分析、正式策略、报告、通知、编排、存储策略及生产数据只读；跨层实际修改必须就具体文件/接口/影响另行取得用户二次确认。
- 研究任务不得触发生产扫描、实盘订单、正式策略激活或正式邮件。
- 研究数据与产物写入既有云端research_root的独立、唯一、可追溯目录；GitHub保留代码和必要版本化文档，不常规回传运行数据。
- 不删除、覆盖、迁移任何既有原始数据、历史推荐快照或研究产物。

### 当前状态
- 设计方向：USER-APPROVED。
- 详细设计文档：RECORDED。
- 研究层实施文档映射：RECORDED。
- 推荐事件快照/历史结果跟踪/周期评价/影子策略/反馈工作流：NOT YET IMPLEMENTED（须逐阶段验收）。
- 本次仅新增/更新研究文档和主台账；没有修改业务代码、策略参数、工作流、数据或云端资产，没有触发研究回测、优化或生产任务。

## 9.126 研究层main基础验收与修复记录（2026-12-07，北京时间）

### 当前代码源与模块清单
- 当前唯一正式代码源为 `main`。main研究层目录 `ashare/research/` 共38个Python文件、53个树节点（含目录和文件），覆盖已批准的12类研究职责模块。
- 当前main研究层代码已与PR #18合并后的主线同步；不从旧refactor分支检出或执行代码。最新本轮main HEAD：`3093d882b23665f01bc08b0eed5133228b341f5d`。
- Research → Analysis：复用现有日线只读数据访问、日线特征及数据契约；Research → Strategies：V2/V3通过正式Strategy执行API和参数/注册接口；Research → Reporting：仍调用现有Markdown/文件渲染接口，R-07按用户决定暂缓，不修改Reporting。
- `ashare/strategies/research_bridge.py`是反向委托Research的遗留适配器；当前main代码搜索未发现活跃调用方，故不是V2/V3执行链的一部分。本轮未修改Strategy层。
- 当前无独立V2/V3研究执行workflow；不得把旧hybrid工作流名当作main现行入口。

### 本轮研究代码修复
- `ashare/research/runtime.py`新增只读源文件指纹：对实际读取的四板块日线CSV按板块/日期/文件大小/文件SHA256生成板块及全局指纹，写入Dataset Manifest；V2/V3不再使用`analysis_daily_loader=current`作为数据版本。
- `ashare/research/experiments/registry.py`新增异常终态记录；V2/V3在实验建立后遇到Python异常写入FAILED，遇到KeyboardInterrupt/SystemExit写入CANCELLED，已有completion记录不覆盖。
- 实验代码版本优先记录`ASHARE_CODE_SHA`，其次读取Bootstrap精确下载目录的`.source_sha`，最后才回退`GITHUB_SHA`，避免把触发workflow时的SHA误作实际执行代码SHA。
- V2入口已增加异常生命周期保护，并在数据Readiness阻断时留下BLOCKED终态。
- V3入口补齐原先缺失的`prepare_dataset`、实验生命周期和Strategy registry导入；增加单测覆盖V3入口依赖，防止只import模块、不执行main而漏掉NameError。
- 新增测试覆盖数据文件内容变化会改变指纹、异常/取消终态不可覆盖、Bootstrap代码SHA优先级和V3入口依赖。
- 研究结果仍写入独立`research_root()/experiment_id`目录；输入CSV只读；不写入data、生产结果或正式策略参数。硬终止/Runner强制杀进程仍可能留下RUNNING记录，该状态必须按未完成处理，不得视为成功。

### 工作流与失败Run
- main当前有16个workflow YAML：1个可复用bootstrap、15个可调用workflow。Workflow API核验均为active（enabled）；这不代表正在运行。本轮未修改或启停任何workflow。
- 现有生产workflow共享bootstrap的调用方均固定`code_ref: main`。main无V2/V3独立研究执行workflow。
- main全量离线验证workflow保持仅workflow_dispatch，不增加push/schedule。原失败Run `47751835969`无Job记录；其workflow job级env误用`runner.temp`上下文，已改为`github.workspace`下Run独立临时目录。修复后workflow成功创建validate job，证明原失败点已排除。
- 新的手动验证Run `47755290182`已启动，bootstrap成功，validate正在编译；该Run使用SHA `1615b8830b0d6f4a57f80676834838a3d3b4e1f6`，早于最后的测试语法修正提交`3093d882b23665f01bc08b0eed5133228b341f5d`。因此它不能作为最新HEAD的最终测试证据，必须再对最新HEAD取得有效验证Run。
- 当前连接器未提供workflow_dispatch写操作；本轮未假称由助手触发该Run。Run链接：https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47755290182

### 用户确认的跨层决定（覆盖此前待确认状态）
- R-04：不新增原始行情审计接口；使用现有Analysis标准化输出，只有具体问题阻断任务时再回溯。
- R-05：暂不修改现有时点设计；具体任务遇到阻断问题时再回溯。
- R-06：暂不修改采集层；下游如需新增字段/数据源/采集频率，先提交具体需求并另行确认。
- R-07：暂不修改Reporting及跨层交接接口；保持现有渲染器依赖，具体集成问题出现时再提出方案。

### 文档同步
- 更新`docs/RESEARCH_LAYER_ARCHITECTURE.md`、`docs/RESEARCH_LAYER_IMPLEMENTATION.md`、`docs/WORKFLOW_INVENTORY.md`、`PROJECT_STATUS.md`：明确main唯一代码源、当前workflow数量/触发器、研究层当前没有独立执行workflow、R-04至R-07最新决定及验证状态。
- MASTER_LEDGER前文旧分支/旧workflow条目是不可删除的历史审计记录；本节及其后续更新覆盖旧条目的现行执行含义。不得把历史workflow恢复为当前入口。

### 未执行事项与验收状态
- 未触发V2历史回放、V3参数优化、生产采集/扫描/竞价/邮件；未修改Collector、Analysis、Strategy或Reporting接口；未修改正式策略参数；未迁移/清理云端或GitHub数据资产。
- 本阶段静态代码、调用边界、工作流触发器、数据版本和实验异常机制已完成检查及对应修复；完整离线测试尚待最新HEAD的有效Run通过后才能最终关闭。

## 9.127 main全量离线验证Run定位与Reporting阻断（2026-12-07，北京时间）

- 手动验证Run `47755290182` 已结束，结论FAILURE；bootstrap job SUCCESS，validate job在compileall步骤失败，unittest步骤SKIPPED。
- Run日志确认main-only workflow静态分支引用审计步骤SUCCESS，且job级临时路径使用`github.workspace`后，workflow可正常创建Job并进入执行。因此此前Run `47751835969` 无Job记录的问题已通过修正排除。
- 本次失败的精确位置为`ashare/reporting/auction.py:99`：`f"local-{trade_date}-{datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%H%M%S")}"`导致Python 3.11语法错误`SyntaxError: f-string: unmatched '('`。这是Reporting层既有代码问题，不是Research模块编译错误。
- R-07已由用户明确决定暂不修改Reporting代码/接口，因此本轮不修复该文件，不通过排除该文件或缩小全量编译范围来伪造全仓库通过。
- Run `47755290182` 使用代码SHA `1615b8830b0d6f4a57f80676834838a3d3b4e1f6`，早于最后的测试文件语法清理提交`3093d882b23665f01bc08b0eed5133228b341f5d`；该Run不是最新main的最终测试证据。
- 当前阶段静态核查、Research代码修复、数据/实验追溯增强、文档同步及workflow触发器核对已完成；全仓库离线测试尚未通过，Research新增单测也因compileall提前失败而未执行。
- 若要继续取得可执行验收证据，需用户在以下边界中明确选择：授权修复Reporting这一行语法错误（将越过R-07当前暂缓边界）；或批准新增独立、手动触发、只编译Research及其直接依赖并运行Research测试的workflow。未获确认前不触碰Reporting，也不新增workflow。
- 本轮没有触发V2/V3真实研究、生产采集/扫描/竞价/邮件、数据迁移或资产清理。

## 9.128 Reporting语法错误来源追溯（2026-12-07，北京时间）

- 通过GitHub文件历史确认，`ashare/reporting/auction.py:99`的错误由提交`18eb84ad3a9670e1b94e9acceeabf6de564a866d`引入，提交信息为“Record archive failures without masking completed report output”（2026-12-07 11:02:34，北京时间）。
- 该提交在f-string内部嵌入`datetime.now(ZoneInfo("Asia/Shanghai"))`和`strftime("%H%M%S")`，外层f-string同样使用双引号，导致Python 3.11无法解析。
- 此问题发生在Reporting层，不属于本轮Research代码变更。按R-07用户决定，未修改该文件；修复需要单独授权，或通过独立Research测试workflow绕过对整个Reporting目录的全量编译依赖，但不得缩小现有全系统验证范围并声称全仓库通过。



## 9.129 Strategy Performance & Feedback代码框架搭建记录（2026-12-07，北京时间）

状态：**\`IMPLEMENTED_NOT_TESTED\`**。本节记录本轮代码框架，不能解释为已接入生产推荐流、已完成历史回溯或已验证策略有效性。

### 本轮代码落点（main）

- \`ashare/research/events/recommendations.py\`：不可变推荐事件快照、确定性事件ID/哈希、\`strategy_result_v1\`适配、按事件ID独立文件独占创建，防止覆盖。
- \`ashare/research/events/outcomes.py\`：只读日线结果跟踪；按交易日历精确对齐1/3/5/10日结果；MFE/MAE；成熟/观察中/数据阻塞分类；不跳过缺失日线。
- \`ashare/research/replay/execution.py\`：复用既有日线成交代理、T+1、涨跌停一字板、参与率和费用模型。
- \`ashare/research/replay/exit_policies.py\`：版本化止盈、止损、移动止盈、MA和时间退出；同日止盈止损同时触发时保守止损优先或标记歧义。
- \`ashare/research/evaluation/performance.py\`：信号事件/独立机会分开统计；胜率、均值/中位数、盈亏、Profit Factor、期望收益、波动、回撤、尾部分位数、连赢连亏、成交和持有期摘要。
- \`ashare/research/evaluation/attribution.py\`：市场环境/板块/行业概念/流动性/信号等描述性归因；匹配日期的市场及行业相对收益比较。
- \`ashare/research/experiments/tracks.py\`：Formal/Candidate/Shadow版本描述、哈希和同键配对比较。
- \`ashare/research/monitoring/cadence.py\`：北京时间周期到期判断及候选观察流程门槛；纯函数，不创建或启动任务。
- \`ashare/research/monitoring/feedback_cycle.py\`：汇总表现、归因、漂移和结构化反馈提案；仅能到人工审查门禁。
- 复用现有\`datasets\`、\`diagnostics\`、\`formal_adapter\`、\`walk_forward\`、\`regime_studies\`、\`portfolio\`、\`experiments/registry\`、\`experiments/artifacts\`、\`governance/promotion_gate\`等，不复制正式策略规则。

### 实际生产接口核对与未接入事项

- 正式策略标准输出为\`strategy_result_v1\`，由\`ashare/strategies/outputs.py\`定义。
- 已定位调用方：\`ashare/orchestration/daily_close_task.py\`、\`ashare/orchestration/afternoon_1440_task.py\`、\`ashare/orchestration/auction_analysis_task.py\`。
- Research侧适配器已完成，但**尚未把自动快照捕获接入以上生产编排调用方**。该接入会修改编排/生产调用路径，超出Research只读边界，须另行明确授权具体文件和行为后再做。
- 历史推荐快照是否存在、是否完整尚未核实；旧候选报告不得直接冒充真实历史推荐，必须标注重建/代理。
- 尚未启动影子策略；尚未创建定时/手动研究workflow；未启动历史回补、全量回测、优化、生产扫描或邮件。

### 文档和测试清单

- 详细设计更新：\`docs/STRATEGY_PERFORMANCE_FEEDBACK.md\`第16节。
- 实施进度更新：\`docs/RESEARCH_LAYER_IMPLEMENTATION.md\`第13节。
- 具体测试矩阵：\`docs/STRATEGY_PERFORMANCE_FEEDBACK_TEST_PLAN.md\`，覆盖事件契约、成熟度/MFE/MAE、执行/退出、指标分母、归因/基准、候选影子配对、漂移/周期/治理、隔离和现有Research回归。
- 本轮按用户要求**没有运行任何测试**；未创建或触发GitHub Actions Run；未访问/修改云端数据和研究资产。
- 当前代码仅标记\`IMPLEMENTED_NOT_TESTED\`。完整离线验证还受既有Reporting语法错误阻断；本轮未越过R-07边界修改Reporting，也未通过缩小全仓库验证范围伪称全量通过。

### 后续必须按序处理

1. 用户另行授权生产编排快照捕获接入（如需自动记录每次正式推荐）；否则仅支持研究侧手动/离线输入。
2. 先执行测试计划中的静态编译、合成单测和Research回归；不得触发长回放或生产任务。
3. 核验真实推荐快照、复权/停牌/退市及点时板块数据契约。
4. 通过小样本只读跟踪验收后，才讨论历史回补、影子运行和周期工作流；每项按既有授权规则执行。
