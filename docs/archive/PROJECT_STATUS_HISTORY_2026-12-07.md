> **ARCHIVED / 历史归档：** 本文件仅用于追溯旧记录。所有现行规则、状态和操作指令均以 `docs/MASTER_LEDGER.md` 及其索引的当前专项文档为准。不得将本文件中的旧分支、旧workflow、旧触发器或旧执行步骤当作当前指令。

> **总入口：先读 [主台账](docs/MASTER_LEDGER.md)。** 本文件是项目详细状态看板；主台账规定不可违反的长期规则、操作纪律和文档阅读顺序。每次开始任务前必须先核对主台账，再查阅本文件及对应专项台账。若文档冲突，暂停操作并按用户最新明确确认的约定核对，不得自行选择。

> **Current-state override (2026-12-07, Beijing time):** This file contains historical project snapshots and old workflow/branch references. Current business code and active workflows are sourced only from `main`; old refactor/test branch instructions and legacy hybrid workflow names are not current execution guidance. For current workflow triggers see `docs/WORKFLOW_INVENTORY.md` Section 8; for research implementation and acceptance see `docs/RESEARCH_LAYER_IMPLEMENTATION.md` Section 12. Historical data and output assets remain preserved.


# 操作通知约定（2026-12-04）

- **CONFIRMED_REQUIREMENT:** 每次启动任何项目任务（包括 GitHub Actions 工作流、数据采集、回测、策略优化、独立测试等），启动后立即向用户发送对应的可点击链接。
- GitHub Actions 任务优先发送本次具体 Run 页面链接；若尚未生成 Run ID，则先发送对应 Workflow 页面链接，Run 创建后补发具体 Run 链接。
- 需要区分“代码/工作流已创建”“任务已触发”“任务正在运行”“任务已完成”，不得把提交代码或创建工作流描述成任务已启动。
- 每次任务结束或失败，更新台账中的状态、Run 链接、结果和下一步；失败时说明已知原因，未知则明确标记待排查。
- 本约定适用于后续所有项目任务，不限于本次板块映射任务。

## 当前任务：2026-12-02 股票—板块/概念映射

- **CONFIRMED_REQUIREMENT:** 只按 2026-12-02 的行业板块及概念成分股名单建立静态映射；不按日期查询，不生成历史成员变动表。
- **IMPLEMENTED:** 独立分支 `task/board-membership-20261202`；脚本 `build_stock_board_mapping.py`；工作流 `.github/workflows/stock-board-mapping-20261202.yml`。
- **VERIFIED_EXECUTION:** Run [47152074738](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47152074738) 已触发，但启动后失败；当前未生成映射结果。Job 日志接口未能返回可用日志，失败原因待排查。
- **TODO_OR_BLOCKED:** 修复工作流启动失败；采集缺失的 2026-12-02 板块成分名单；生成每只股票对应的行业和概念映射表；统计映射覆盖率和未匹配股票。
- **保护要求:** 不修改已验证的四板块半年日线数据，不触碰既有日更工作流；复用有效成分文件，避免无必要覆盖。

---

# Latest status — 2026-12-03 Beijing time

## Daily auction collection — current active task

- **CONFIRMED_REQUIREMENT:** historical auction backfill is paused; do not continue historical auction API probing unless requested again.
- **CONFIRMED_REQUIREMENT:** collect current-day 09:15–09:25 auction snapshots each trading day for Shanghai/Shenzhen main-board stocks that closed limit-up on the previous trading session; exclude ST/delisting names.
- **Implementation:** `collect_daily_auction.py`; workflow `.github/workflows/daily-main-board-auction.yml`, scheduled for 09:27 Beijing time (01:27 UTC), weekdays, with manual dispatch and an isolated push-triggered validation.
- **Storage target:** authoritative `data` branch, independent folder `data/auction_daily/`; per trade date, preserve raw minute snapshots (`YYYY-MM-DD.csv`), previous-session candidate pool (`YYYY-MM-DD_pool.csv`), and per-stock collection report (`YYYY-MM-DD_report.json`).
- **Data meaning:** AKShare `stock_zh_a_hist_pre_min_em` current-day feed; retain source fields and timestamps, including 09:25 opening match snapshot. This is not historical order-book reconstruction.
- **Data quality:** 11 expected minute timestamps per stock (09:15–09:25). Partial/missing records are retained and explicitly audited; do not silently claim full coverage.
- **Protection:** existing half-year daily datasets and four-board daily workflows are not modified by this collection.
- **VERIFIED_EXECUTION (partial):** 2026-12-03 run 47117951054 derived 73 prior-day main-board limit-up stocks (37 SH + 36 SZ). Only 600130 returned all 11 required snapshots; 72 requests failed with JSONDecodeError/empty response. Partial CSV, pool, and report were committed to data branch under `data/auction_daily/`; after the 09:26 supplemental row was added, duplicate retry rows were removed. Final CSV contains 12 rows for the one successfully captured stock; data commits `17afe7c` and `740bc29`.
- **VERIFIED_EXECUTION (rate-limit probe):** four parallel runner shards each retrieved the first symbol but the second symbol in each shard failed with the same JSONDecodeError. Parallelizing a small batch did not resolve the source limitation.
- **Collector safeguards:** now stops further requests after the first suspected source-limit response instead of spending 15+ minutes retrying every remaining symbol; partial data is persisted and the workflow is marked failed, not counted as a complete day.
- **Additional source row:** keep 09:15–09:25 as the required 11-minute window and retain 09:26 as a supplemental row because it may carry the final 09:25 match fields; this does not change the 11-row completeness threshold.
- **Current state:** daily schedule is configured for 09:27 Beijing time and the temporary push trigger has been removed; full-pool capture is not yet verified. Collector code includes deduplication on same-day reruns, stops after the first suspected source-limit response, and stops the batch if the endpoint returns no current-day auction rows (e.g. holiday/no update). Latest collector commit: `92c4134`. AKShare's current Eastmoney Push2 pre-market endpoint is not reliable for a 73-stock batch from the GitHub runner. Do not claim full coverage; next decision is a suitable higher-capacity source or a user-authorized provider/API.

> The earlier “project-wide pause and restructuring” section below is a historical snapshot and is superseded for this newly authorized daily auction workflow. Other workflows remain governed by their existing schedules/configuration; this task does not bulk-enable or rewrite them.

---

# Current state — 2026-12-03 Beijing time

## Project-wide pause and restructuring

- **User-confirmed objective:** pause all automation and reorganize the existing data, branches, scripts, and workflows before any further collection or strategy execution.
- **Workflow pause:** all 154 workflow YAML files across the 9 code/test branches have had their triggers parked on `repository_dispatch` only. Schedule, push, manual `workflow_dispatch`, and `workflow_run` chaining are no longer configured. The `data` branch contains no workflow directory.
- **Actions state checked after the pause:** in-progress runs = 0; queued runs = 0.
- This is a trigger-level pause, not deletion of workflows or Actions history. A deliberate `repository_dispatch` event could still start a workflow; none will be sent during restructuring.
- **Data protection:** the `data` branch HEAD remains `ee3c2996a92e05941d923d076a19d4f63d903c6c`; no data file was moved, overwritten, deleted, or recollected.
- **Code branch heads immediately after parking trigger changes (before subsequent documentation-only commits):**
  - `main` at pause snapshot: `e22ac3369c9d8960b8e235e66fc1edaf9a6bb459`; documentation-only audit commits have since advanced main to `2ab8648eefb4ba47a940cc99d8b226b7ac798560`
  - `dev/phase-gated-afternoon-1440`: `49fe14e17c66004f403175b4dc2e5c56c634e865`
  - `test/afternoon-1440-independent`: `9e79a15214b9e87e59b37213b18bc454da59a398`
  - `test/star-60session-100pct`: `c58a8d31665d0e13465242cdf260aaee56c3dfe8`
  - `test/ths-source-failover`: `7083dc9faf710401191424b368a3741db0b8aa6c`
  - Three `fix/*` branches and the `run/2026-12-02-four-board-1445` branch are also parked; see GitHub branch heads.
- Current architecture inventory and target plan: [docs/PROJECT_RESTRUCTURE_PLAN.md](docs/PROJECT_RESTRUCTURE_PLAN.md).
- First-pass script inventory: [docs/SCRIPT_INVENTORY.md](docs/SCRIPT_INVENTORY.md).
- **Second-pass static audit complete:** main's 19 workflows, 32 Python scripts, major branch code differences, and actual daily/THS CSV schemas have been reviewed. See [workflow inventory](docs/WORKFLOW_INVENTORY.md), [data schema audit](docs/DATA_SCHEMA_AUDIT.md), [script inventory](docs/SCRIPT_INVENTORY.md), and [restructure plan](docs/PROJECT_RESTRUCTURE_PLAN.md). **Next:** finish cross-branch/document/command reference verification and produce the final migration/deletion map. No workflows or business tasks may resume during this stage.

---

# Historical execution snapshot — pre-project-pause (2026-12-03)\n\nThe following execution dashboard records the state before the user requested the project-wide pause. It is retained as historical evidence and must not be interpreted as current instructions to run collection or scanning. The current state is the project-wide pause and restructuring section above.\n\n# Project Status — A-share Daily Scanner and Replay

Last updated: 2026-12-03 (Beijing time)

> Detailed cross-chat decision history: [docs/PROJECT_HISTORY.md](docs/PROJECT_HISTORY.md). This file is the short live dashboard; update it after every meaningful operation. Read both files when continuing in a new chat.

## Live execution dashboard — 2026-12-03 (Beijing time)

- Current repository: Mingo-000/ashare-market-scanner.
- Default branch: main. Historical collection jobs checkout and write to `test/star-60session-100pct`. Always inspect both branches explicitly.
- Main branch trigger/config commit for this chain: `de808f75d62d8926e6df5e194825a0d6e26e6fd7`.
- Latest collection branch HEAD after the 3/4 and 4/4 commits: `61db0326cd0d1e1a60bdfa4153c2e6fd25554d35`.
- **Four-board half-year collection is now verified complete on `test/star-60session-100pct`** for 2026-06-01 through 2026-12-02. Each board has 126 daily CSV files plus `universe.csv`; each board report says `PASS_100_PERCENT_COVERAGE`.
- STAR: 608 stocks × 126 sessions = 76,608 expected records; 75,914 actual quote rows + 694 pre-IPO placeholders; 0 missing, duplicate, invalid, or API errors; 76,608 persisted.
- Shanghai Main: 1,634 × 126 = 205,884 expected; 205,626 actual quote rows + 258 pre-IPO placeholders; 0 missing, duplicate, invalid, or API errors; 205,884 persisted.
- Shenzhen Main: Run 47006629129 attempt 2, job 143930313611, completed/success. 1,420 × 126 = 178,920 expected; 178,646 actual quote rows + 274 pre-IPO placeholders; 0 missing, duplicate, invalid, or API errors; 178,920 persisted. The prior failed `sz.000856` 冀东装备 was recovered and its rows were verified in both 2026-06-01 and 2026-12-02 CSVs.
- ChiNext: Run 47015745035 attempt 1, completed/success after the Shenzhen pass. 1,370 × 126 = 172,620 expected; 171,675 actual quote rows + 945 pre-IPO placeholders; 0 missing, duplicate, invalid, or API errors; 172,620 persisted.
- Shenzhen data commit: `a4448af2949b17c5dd3995a9d3706135101c15f4`. ChiNext data commit / current collection branch HEAD: `61db0326cd0d1e1a60bdfa4153c2e6fd25554d35`.
- Shenzhen report contains one metric inconsistency requiring code/report cleanup: `valid_rows=0` while `actual_valid_rows=178646`, `valid_expected_stock_session_records=178920`, `stock_session_coverage=1.0`, and `persisted_valid_rows=178920`. The 100% gate passed and the committed CSVs exist; treat `actual_valid_rows` and the complete-grid/persistence fields as the report's meaningful counters, and fix the stale `valid_rows` counter before future runs.
- The earlier failed Shenzhen attempt 1 is superseded by attempt 2; its 99.9296% result must not be used as the final board status.
- One-off 5-minute timing test completed: Run 47020077188, 2026-12-03 10:20–10:25 Tencent native 5m bar, all 4 boards. Workflow success and SMTP accepted email with 2 inline daily charts; artifact 15678494004. Data quality was PARTIAL_OR_FAILED: 5,029/5,032 target bars (99.9404%); missing 603030 全筑股份, 000877 天山股份, 688059 华锐精密; zero request errors and zero timestamp parse errors. Only ChiNext met 100% and yielded 2 email candidates. End-to-end workflow start to SMTP acceptance about 4m54s. Existing daily datasets were not modified.
- Temporary test workflow was deleted after completion; test-branch scan script restored to original blob SHA b73d5fc782647a1a228e32a86acee178546f590c. Test code commit 4ba6f0fac11b3699ed44a8ddedf91fa566d1bbcc; temporary workflow removal commit ce0fa90792e86d2b7f5b341a83b5a0dcefbd2b37.
- Next: preserve the verified half-year daily dataset; first analyze the three missing 10:25 bars and whether the timing test should retry/mark suspensions; then proceed to the user's second task only after they specify/confirm it. Do not overwrite daily datasets.

## Evidence and status labels

Use these labels in every update:
- CONFIRMED_REQUIREMENT — explicitly requested/confirmed by user.
- VERIFIED_EXECUTION — backed by current GitHub run/log/report/file/commit evidence.
- REPORTED_NOT_REVERIFIED — previously stated in chat but not yet independently checked.
- DISCUSSED_NOT_DECIDED — discussed but not approved for implementation.
- TODO_OR_BLOCKED — incomplete or waiting for prerequisite.

Important: GitHub branches are independent snapshots. A cleanup or data result on test/star-60session-100pct does not imply main was changed, and vice versa.

---


## Current workstream

The active task is to establish a clean, point-in-time 60-session daily dataset for the four boards, refresh the latest completed session, and only then run the second-round daily replay.

## Data collection changes

- `fetch_board_history.py` now builds a date-specific historical universe using BaoStock `query_all_stock(day=...)` for each of the requested trading dates.
- Expected coverage is measured against historical stock-session membership, rather than multiplying the latest active universe by 60. This avoids treating pre-listing sessions as missing.
- ST records are retained in the base data with the `isST` field; strategy exclusions are applied point-in-time in replay.
- A missing latest-day stock list may fall back to the immediately preceding trading day's universe and is recorded as a warning. A suspiciously small historical universe, missing historical universe date, API errors, duplicate rows, or coverage below 99.5% fails the quality gate.
- Data and the quality report are persisted even if the quality gate fails, so failed runs remain diagnosable.
- The 60-session workflow now runs all four boards sequentially on a push to its own workflow/script paths. Manual dispatch can still select one board.

## Second-round replay

- New script: `replay_daily_v2.py`
- New workflow: `.github/workflows/hybrid-daily-v2-replay.yml`
- The replay starts automatically only after the four-board 60-session workflow completes successfully.
- Uses the last 60 common daily-file dates, five warm-up sessions, and up to 55 signal dates. Incomplete forward returns at the end of the window remain null rather than being fabricated.
- Two paths are kept separate:
  1. Non-limit-up candidates: signal-day close reference entry.
  2. Limit-up close candidates: observation-only on signal day; next-day open entry only when the next day gaps up and is not a one-price limit-up.
- A/B are overlapping tags, not mutually exclusive models.
- Reports include candidate details, daily counts, next-day gap bins (0–2%, 2–4%, 4–6%, 6%+), Top 3/5/10 one-session close-entry portfolio NAV/drawdown, and cost/slippage sensitivity (0/5/10/20 bps each side).
- The 2026-11-26 Tuowei Information example is written to a dedicated case CSV.

## Execution assumptions and limitations

- Daily bars are used as a proxy for end-of-day confirmation and close reference entry. This does not prove an actual closing-auction fill.
- For next-day entries, daily OHLC cannot prove open-auction fill, intraday acceptance, or later support. A one-price upper-limit bar is conservatively marked unfillable.
- T+1 is applied: close-entry positions exit no earlier than the next session close; next-day-open entries exit no earlier than the following session close.
- Default fees: 0.03% commission each side, 0.05% sell stamp duty, 0.001% transfer fee each side. Minimum commission, board-lot sizing, market impact, and account-size constraints are not modeled.
- Full-session volume ratio is a daily proxy and is not numerically equivalent to the original 14:45 cumulative-volume ratio.
- Historical delisted securities are only included where BaoStock returns them in date-specific historical universes; residual survivorship bias must be disclosed.
- Sector/concept historical constituents and stage labels are not yet included in this v2 baseline.

## Latest known execution state at time of update

- Earlier 60-session backfill and individual daily jobs existed, but previous daily quality reports were overwritten by a later consolidated run; those results are not sufficient as the final gate.
- A new 60-session point-in-time validation workflow was committed and automatically queued. A first matrix run and a follow-up run after a quality-gate adjustment are present in GitHub Actions. Check the latest Actions runs and per-board reports before claiming completion.
- The v2 workflow is configured to run after, and only after, the four-board 60-session workflow succeeds.


## Daily automation ledger

- Detailed three-task implementation checklist: [docs/DAILY_AUTOMATION_LEDGER.md](docs/DAILY_AUTOMATION_LEDGER.md).
- Current state (2026-12-03 Beijing): 09:25 live auction workflow/analysis/email is not yet deployed; 14:40 is IN_PROGRESS. Its main workflow explicitly checks out `test/star-60session-100pct`; the 14:40 script now has provisional 100-point scoring, scored email body, and full-universe CSV diagnostics (script commit `f49d33fa`). Unit tests were added and wired before the scan step, but no Actions run has executed them yet; do not treat this as validated. A/B strategy equivalence and end-to-end email remain open. 15:30 remains TODO_OR_BLOCKED. Track each item by AUC/PM/CL IDs in the ledger.
- Email rule: only strategy-passing recommendations in the body; all screened stocks, including failures, remain in CSV attachments with score, component scores, pass/fail state, and failure reasons.
- Initial tail-end score weights: A/B pattern 30, volume structure 25, MA5 position 20, candle quality 15, price position/trend 10. These are provisional ranking weights, not probabilities; tune after backtesting. Auction scoring is separate; >3% auction gain is the initial hard skip threshold pending historical optimization.


## 2026-12-03 重构方向确认（最新）
用户已确认按 `docs/PROJECT_RESTRUCTURE_PLAN.md` 第9节执行模块化重构，并同意经依赖审计确认后移除不再需要的脚本。新增硬性要求：
- 采集、校验、特征、策略分析评分、回测、动态模型优化、报告分别独立；采集程序不得夹带选股/打分/邮件。
- 动态模型优化单独运行，输出版本化候选参数；候选参数必须交由独立策略回测验证，不能直接改正式参数。
- 测试、研究、优化产生的CSV/图表/报告/参数全部与正式数据和报告隔离。
- 新功能/新策略走独立开发与测试工作流；测试和回归通过、发布门禁批准后才允许进入main正式工作分支。
- 当前仍保持全部工作流暂停。继续只读依赖和数据契约审计；未获进一步指示前不运行采集、回测、选股、优化或邮件，不删除数据或历史分支。


## 2026-12-03 第二轮重构审计进展
已完成main当前19个workflow的静态读写/checkout/脚本/SMTP/artifact审计、32个main Python脚本的入口/import/IO初查、主要分支Python文件差异盘点，以及data分支日线/THS样本schema检查。新增：
- [docs/WORKFLOW_INVENTORY.md](docs/WORKFLOW_INVENTORY.md)
- [docs/DATA_SCHEMA_AUDIT.md](docs/DATA_SCHEMA_AUDIT.md)
- 更新[docs/SCRIPT_INVENTORY.md](docs/SCRIPT_INVENTORY.md)
- 更新[docs/PROJECT_RESTRUCTURE_PLAN.md](docs/PROJECT_RESTRUCTURE_PLAN.md)

重要结论：
- 14:40五阶段代码只在dev分支，生产workflow实际checkout test/star；测试产物尚未实现run_id完全隔离。
- 当前data分支没有5分钟或竞价历史；THS成分关系只有46.45%且非逐日点时快照。
- main的v2/v3研究、THS回补、创业板修复等workflow写入main/test代码分支，需改为研究隔离或data审批写入。
- 根目录存在一批无workflow直接调用的旧scanner/供应商探测脚本，已列入退役候选；未删除任何脚本。

本轮仍为只读审计和文档整理：没有触发workflow，没有采集/选股/回测/优化/邮件，没有改动data分支。当前下一步是补全文档/跨分支引用审计并形成最终迁移与删除清单；在清单审阅前不进行大规模代码移动、删文件或创建新分支。


## 2026-12-03 迁移地图已形成
已新增[docs/REFACTOR_MIGRATION_MAP.md](docs/REFACTOR_MIGRATION_MAP.md)，覆盖旧脚本到新模块、旧workflow到新workflow、分支职责、动态优化→独立回测→release、测试产物隔离和九阶段验收流程。当前等待按该地图实施；未创建分支、未删除文件、未移动代码、未修改data、未恢复工作流。


## 2026-12-04 映射任务排障更新

- **RUN_47152074738:** 失败；job 未分配 Runner（runner_id=0），steps 为空，无可下载日志。
- **FIX_COMMIT:** `b4b57bbac03c0b3d46603adca27f33d5c0cc0390`，修正 artifact 名称中的 GitHub expression 转义。
- **RUN_47152656648:** 再次失败；仍为 runner_id=0、steps 为空，无日志。
- **FIX_COMMIT:** `28413fdb6c164a6de44201094693c86381986b2b`，改用 ubuntu-22.04 并移除 concurrency group。
- **RUN_47152887607:** 第三次运行失败；仍未分配 Runner（runner_id=0），没有执行任何 step。运行链接：https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47152887607
- **当前结论:** 已排除脚本执行阶段错误；三次均在 Runner 分配前终止，且日志服务无日志可取。当前阻塞点是 GitHub Actions job/runner 启动层，尚无证据指向 ZZShare 或映射代码。未生成映射 CSV/JSON，不得视为成功。
- **下一步:** 先恢复该仓库此分支工作流的 Runner 分配能力；恢复后继续执行同一映射脚本，不改动四板块半年日线数据及日更工作流。


## 当前重构状态更新（2026-12-05，北京时间）

以 docs/MASTER_LEDGER.md 为唯一规则入口。此前本文件中“当前任务”“Live execution dashboard”等较早执行快照均为历史记录，不可据此启动任务；其状态须按主台账和对应专项台账复核。

### 当前已确认任务边界
- 日常主任务为定时任务1/2/3；任务3统一负责四板块日常日线采集。
- 四板块历史日线回补仅在用户主动触发时运行。
- 10:00股票池刷新为支持性维护，不是第四项策略任务。
- 科创板全日5分钟采集及Tencent时间戳对照已弃用；不影响14:40正式任务的14:35—14:40目标bar需求。
- 不改变任务时间、参数、触发器、暂停/运行状态。

### 分析模块状态
- ashare/features/、ashare/strategies/尚未建立。
- 已完成旧扫描/回测/优化脚本第一轮静态职责映射，详见 docs/ANALYSIS_MODULE_AUDIT.md。
- 下一步先登记公式与固定样本，再迁移纯特征函数；后迁移策略判断；最后拆报告/图表/邮件。
- 不运行真实采集、扫描、回测、优化或正式邮件；不改data分支及云端正式数据。


## 分析模块实现进度（2026-12-05，北京时间）

- 公式登记：docs/FEATURE_FORMULA_REGISTRY.md 已新增。
- 第一批features代码：ashare/features/daily_price.py、ashare/features/volume.py。
- 固定样本测试：tests/unit/test_daily_features.py 已新增。
- 当前为“已写入、待隔离执行验证”状态；不能标记为测试通过。
- 新模块尚未接入任何正式扫描、回测、优化或定时任务；生产旧入口保持不变。

## 2026-12-05 市场特征迁移补充

- 新增 ashare/features/market_breadth.py：上涨广度、收益上中位数/均值、板块量比均值、legacy成交额变化、五日趋势、市场收益汇总。
- 新增 tests/unit/test_market_breadth_features.py 固定样本测试。
- 公式细节见 docs/FEATURE_FORMULA_REGISTRY.md 第8节。
- 测试尚未执行；不标记通过。未接入扫描/回测/优化或定时任务；未运行真实行情任务；未修改main、data分支或云端数据。


## 2026-12-05 分析特征隔离验证进度（后续状态，以主台账8.20为准）

- PR验证Run 47468687873在CPython 3.11.18完成compileall；66项单测65通过、1失败。
- 唯一失败是市场上涨广度测试样本的预期值错误：[-1,0,2,4]中严格正收益占比为50%，原测试写成25%。
- 已修正测试断言，提交93b593699c0a5fb88dd29856dac528a82edb257c；等待新一轮PR验证。
- 当前不宣称特征测试全部通过；未运行任何真实行情或策略任务，未改动正式数据、工作流和main。


## 2026-12-05 分析特征隔离验证复验（以主台账8.21为准）

- VERIFIED_EXECUTION：PR验证Run 47469002037成功，CPython 3.11.18，compileall通过，66项单元测试全部通过。
- 唯一修正是市场上涨广度样本的测试预期由25%改为50%；特征公式未改变。
- 日线价格、成交量、市场横截面纯features通过离线单测，但尚未接入业务入口；策略级新旧等价尚未验证。
- 未运行真实行情、扫描、回测、优化或生产邮件；未修改main、data分支、云端数据或生产工作流。


## 2026-12-05 A/B形态策略迁移（待验证）

- 新增 ashare/strategies/patterns.py，迁移五日A/B原始形态纯函数；新增 tests/unit/test_ab_patterns.py。
- A/B窗口、比较逻辑与阈值语义按现有14:40、15:30、replay及optimizer实现登记；基础过滤和评分不并入共享函数。
- 新函数尚未接入旧程序；测试等待隔离PR验证，不能标记通过。
- 未改任何策略参数、生产入口、任务时间、工作流或正式数据。


## 2026-12-05 A/B形态函数验证（以主台账8.23为准）

- VERIFIED_EXECUTION：PR验证Run 47469447747成功，CPython 3.11.18，compileall通过，74项单元测试全部通过。
- 新增的A/B五日纯策略函数及8项合成样本测试通过；尚未进行多路径旧新等价回归，未切换旧程序入口。
- 业务任务的base filters、涨停、评分、市场过滤和报告逻辑仍留在原脚本。


## 2026-12-05 A/B公式新旧对照复验（以主台账8.24为准）

- VERIFIED_EXECUTION：PR验证Run 47469587000成功，compileall通过，78项单元测试全部通过。
- 新A/B纯函数与旧公式参考实现通过多组固定样本逐项对照；未切换任何旧入口。
- 后续先迁移14:40专属评分纯函数；其他评分公式不合并。


## 2026-12-05 14:40评分模块迁移（待验证）

- 新增 ashare/strategies/scoring.py::score_afternoon_1440，保留14:40旧版100分评分计算细节。
- 新增 tests/unit/test_afternoon_scoring.py；测试等待隔离PR验证。
- 不将该评分用于15:30、历史回放或参数优化；不接入旧扫描器，不改候选资格。
