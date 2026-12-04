# 主台账（唯一执行入口）

最后更新：2026-12-04（北京时间）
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

## 6. 当前工作状态（2026-12-04，北京时间）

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
