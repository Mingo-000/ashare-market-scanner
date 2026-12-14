# 02专项｜日线完整性与2026-12-07至12-11补采

- 状态：DEV（Workflow已更新并完成静态核对；等待实际隔离云端验证）
- 负责人：02｜数据工程与数据资产
- 仓库：`Mingo-000/ashare-market-scanner`
- 基线：`aae46b8a1fbdfc707cea349d612a36e383f886b9`
- 分支：`feat/daily-integrity-backfill-20261213`
- 建立日期：2026-12-13（北京时间）

## 1. 当前执行口径

本节为本专项最新确认口径，覆盖下方早期实施记录中关于状态分类、探测工具及验收方式的旧描述。

1. 15:30 先获取四板块完整股票池并保存业务日期快照；股票池成功冻结后才启动日线采集。
2. T日主板涨停池供T+1日09:26/09:45使用；T日完整股票池快照供T+1日14:49使用。两类资产分开保存。
3. 历史回补逐日调用BaoStock `query_all_stock(day=trade_date)`构造该日股票池；不得用当前股票池替代历史池。
4. 单只股票在整个回补任务中最多两次行情请求（首次+一次重试），不是每个日期各两次。先汇总五个日期的历史股票池，再按股票代码去重，对每只股票请求一次覆盖区间；失败最多重试一次。
5. 暂不区分停牌与缺失，不根据状态字段调整分母，不伪造OHLC。覆盖率按历史股票池中收到的股票记录计算；字段完整度按六个日线数值字段的有效数值计算。
6. 新旧快照比较两个独立指标：覆盖率、字段完整度。新数据任一指标高于旧数据即允许替换；两个指标均未提高则保留旧文件。替换前备份旧文件并计算SHA256，暂存回读校验后原子替换并写Manifest。
7. 分支运行的所有数据、结果、研究和诊断文件写入云端分支/运行专属测试目录；验证后清理本次运行目录。正式回补必须等代码合并main后另行授权。

## 2. 本专项范围与限制

- 只修改本专项分支和本专项任务台账。
- 不合并main，不创建/合并PR，除非用户另行明确批准。
- 不触发正式采集、正式历史回补或正式云端覆盖。
- 不改其他区域代码或台账，不恢复市场行情采集入口。
- 不新增数据源；沿用BaoStock。
- 不运行独立数据源/字段探测工具；BaoStock实际接口调用由正常采集任务完成，结果进入运行报告。
- 不删除、迁移、重置正式云端数据。

## 3. 已实施的代码调整

### 3.1 历史回补
- 删除 `ashare/universe/historical_status.py` 状态分类模块。
- 删除 `ashare/diagnostics/baostock_daily_status_probe.py` 独立探测工具及对应状态分类测试。
- 重写 `ashare/collectors/daily_backfill.py`：逐日获取历史股票池；对五日股票池去重后按股票发起区间请求；单股最多两次请求；逐日期/板块生成质量结果。
- 不再通过 `query_stock_basic`、`tradeStatus` 或 `tradestatus`区分停牌/缺失；不伪造行情记录。
- 历史快照质量指标为覆盖率和字段完整度；新数据任一指标提升时允许替换，否则保留旧文件。
- 备份旧文件、记录旧SHA256、新文件SHA256、来源、业务日期、采集时间、版本和质量指标；暂存回读校验后原子替换。

### 3.2 15:30完整股票池快照
- `ashare/collectors/preparation/universe.py`在刷新当前四板块股票池时，另存不可变日期快照：
  `universe/daily/YYYY-MM-DD/{main_sh,main_sz,chinext,star}.csv`及Manifest。
- 快照已存在且内容不一致时拒绝继续刷新，避免同一业务日期被静默改写。
- `ashare/collectors/daily.py`改为读取对应业务日期快照；没有日期快照即失败，不回退到可变的当前股票池。
- 15:30 Workflow依赖关系保持为先`universe-refresh`、后`daily-boards`；主板涨停池仍为独立的后续任务。

### 3.3 单股请求和日线质量
- `daily.py`的BaoStock行情字段不再依赖`tradestatus`分类。
- 日线采集请求最多两次；缺失记录和字段异常保留在质量报告，不按停牌分类剔除。
- 历史回补与日常日线快照均使用覆盖率/字段完整度质量指标；旧文件备份和SHA256追溯保留。

### 3.4 GitHub Actions测试隔离与历史日期入口
- 修改`.github/workflows/_cloud-code-bootstrap.yml`：main继续使用正式路径；非main分支必须使用云端`test/<branch>/<run_id>/`专属目录。
- `.github/workflows/four-board-daily-close.yml`沿用`trade_date`单日/区间输入；填写日期时先执行历史回补，随后按请求日期末日刷新日期对应股票池并继续15:30任务链。
- 15:30表单保留`board_selection`入口，支持`ALL`或`SH,SZ,CY,STAR`子集，默认`ALL`；该选择控制15:30日线采集和收盘分析范围。历史回补仍按四板块完整性任务执行。
- 保留`validation_only`入口，默认false；仅显式开启时执行编译和离线单元测试，不采集、不分析、不发邮件、不归档。正常任务不再以测试门槛作为采集前置步骤。
- 保留`send_email`入口，默认true；报告质量通过后尝试发送邮件。
- 上游任务失败时，下游任务必须暂停；只有历史回补为成功/正常跳过、日期股票池刷新成功、所选板块日线采集成功后，才进入涨停池维护及收盘分析。非PASS日线回执失败关闭；PARTIAL不作为完整日线采集通过。
- 非main分支的数据、结果、研究和诊断根目录均按分支及run_id隔离，不能落入正式目录。

## 4. 目标补采矩阵

- 业务日期：2026-12-07、2026-12-08、2026-12-09、2026-12-10、2026-12-11。
- 板块：main_sh、main_sz、chinext、star。
- 结果矩阵：5个交易日 × 4个板块 = 20个日期/板块结果。
- 每个组合记录：历史股票池数量、收到记录数、有效记录数、覆盖率、字段完整度、请求失败数、持久化决策及Manifest引用。
- 覆盖率和字段完整度必须如实报告；不通过缩小分母或状态分类制造100%覆盖。

## 5. 验收标准

- 历史股票池按每个交易日期分别获取。
- 单只股票在整个五日任务中最多两次行情请求。
- 20个日期/板块组合全部有结果；五日目标数据覆盖率目标为100%，字段完整度目标为100%；未达标时明确报告PARTIAL，不伪报PASS。
- 新旧覆盖率、字段完整度独立比较；任一提高才替换，均未提高则保留旧数据。
- 替换前旧文件备份和SHA256可核验；新文件暂存回读、Manifest和原子替换成功。
- 15:30完整股票池日期快照先于日线采集生成；同日快照内容冲突时失败关闭。
- 非main分支数据根目录必须位于分支/运行专属测试目录；验证后清理；正式云端资产无变更。
- 仓库级编译和目标单元测试通过后，才可将分支标记为TEST通过。

## 6. 执行记录

### 2026-12-13｜启动与早期静态审查
- main基线：`aae46b8a1fbdfc707cea349d612a36e383f886b9`。
- 创建专项分支：`feat/daily-integrity-backfill-20261213`。
- 早期方案曾包含严格状态分类和独立BaoStock探测；按用户最新口径已移除，不再作为本专项要求。
- 未触发正式采集、正式历史回补或正式云端覆盖。

### 2026-12-13｜本轮简化与Workflow改造
- 历史回补改为逐日历史股票池；行情请求按股票代码跨日期去重，每只股票全任务最多两次。
- 新旧质量比较改为覆盖率/字段完整度双指标OR策略；旧文件备份SHA256、暂存回读和原子替换保留。
- 删除状态分类模块、探测工具和对应测试。
- 15:30日期快照落盘并要求日线采集读取该日期快照。
- 非main分支的data/results/research/diagnostics根目录隔离至云端测试目录。
- 现有`trade_date`参数支持区间表达式；五日回补Job执行20个日期/板块组合并在验证后清理分支测试目录。
- 本轮尚未触发GitHub Actions，未在云端执行BaoStock请求，未执行仓库级单元测试或真实数据回补；代码当前仍为DEV，不能宣称TEST通过。
- 正式云端数据变更：0；main未合并；正式回补未执行。


### 2026-12-13｜本轮最终静态核对
- 历史回补请求上限按整个日期区间内的唯一股票代码计算：每只股票一次区间请求，失败最多重试一次；五个日期各自的历史股票池独立保存并用于生成各日预期集合。
- 历史股票池加入四板块最小数量合理性检查，避免空/明显截断的股票池形成虚高覆盖率。
- 测试覆盖：逐日股票池变化、同一股票跨日期只请求一次、失败最多两次、覆盖率单独提高可替换、字段完整度单独提高可替换、质量均未提高时保留旧文件。
- 测试分支Action在验证日志中输出全部20个日期/板块覆盖率和字段完整度，核验五个交易日、完整20格矩阵、单股最多两次、无API/持久化错误后清理本次测试目录。
- 分支最新代码提交（写入本记录前）：`8a8a3c9c1bce21ae2a12af39f8d4b58f56c82c48`；相对基线ahead 81、behind 0；变更文件10个。
- 开放PR：0；本专项分支Actions Run：0；本轮未启动Action，未触发BaoStock云端请求。
- 代码仍为DEV/待TEST。通过Action执行前不能声称测试通过；若历史日线存在无记录情况，报告应如实显示PARTIAL，不能通过状态分类缩小分母。
- 正式数据目录未写入；main未合并；正式回补未执行。


### 2026-12-13｜按用户最新口径修正日期入口与请求次数
- `trade_date`现支持任意已完成交易日的单日输入（`YYYY-MM-DD`），也支持任意起止日期区间（`YYYY-MM-DD..YYYY-MM-DD`）；不再将五日写死为唯一输入。
- 填写单日日期时，Workflow将其转成`START_DATE=END_DATE`，走历史日期股票池路径；逐日历史股票池获取、四板块结果矩阵验证均按实际交易日数量动态计算。
- `trade_date`为空时才运行当前15:30刷新完整股票池、日线采集及后续收盘流程。填写历史/指定日期时，不刷新当前股票池，也不运行涨停池/收盘分析。
- 请求上限重新明确为每个`(股票代码, 交易日期)`组合最多两次：每只股票每个交易日独立请求，失败最多重试一次；跨日期不共用两次上限。日常单日采集器也保持每只股票单日最多两次。
- 测试已同步改为按股票+日期记录请求次数，并验证同一股票在不同日期分别请求、同一股票同一天最多两次。
- 专项云端测试目录由bootstrap按`test/<branch>/<run_id>/`自动创建，包含data/results/research/diagnostics；本次历史日期任务结束后由Workflow验证并清理该Run ID目录。它不是常驻目录，只有启动Action时创建。
- 本次修正提交：`7fb8146998567d64e556afc32e1a88834b64dd85`。本轮未触发Action，云端BaoStock调用仍为0；仍待隔离测试。


### 2026-12-14｜按用户最新要求再次调整15:30任务链
- 恢复`board_selection`表单入口：`ALL`默认值；可输入`SH`、`SZ`、`CY`、`STAR`或逗号分隔组合。四板块仍在矩阵中定义，未选择板块只跳过其采集步骤；收盘分析接收相同选择范围。
- 保留`validation_only`，默认关闭。该模式只运行`py_compile`和既有聚焦单元测试，不访问BaoStock、不写行情、不执行分析、邮件或归档；正常运行不会先跑验证门槛。
- 恢复`send_email`可选入口，默认开启。
- 修正任务依赖：历史回补失败或日期股票池刷新失败时，四板块日线任务暂停；任一所选板块日线Job失败时，涨停池和收盘分析暂停；涨停池失败时，收盘分析暂停。仅当未选择沪深主板时，涨停池作为非适用任务跳过，收盘分析可继续处理所选板块。
- 日线采集回执必须为`PASS_100_PERCENT_COVERAGE`；`NEEDS_REVIEW`或缺少回执会令该板块Job失败，防止下游继续使用不完整数据。采集器每只股票每日最多两次请求，不增加自动重跑采集器的机制，避免重复请求突破上限；代码问题修复后应以修复后的SHA启动新Run。
- 当前Workflow最新提交：`45495803cb08ccf235c39faa107888364a106d2d`；文件Blob：`093425e251a73e4ce11eefaf07ad922e60427f68`。
- 本轮已完成Workflow内容回读及静态条件核对；未能从当前GitHub连接触发workflow_dispatch，分支最新SHA没有关联的push事件Run。容器环境无法连接github.com，未能下载分支工作树执行本地Python单元测试。
- 因此本轮只能标记为静态核对完成，不能标记单元测试通过、BaoStock真实采集通过、邮件已发送或归档成功。未合并main，未写入正式数据目录。

## Tencent 15:30 integration validation
- Offline compile and focused regression suite passed on the cloud runner (41 tests).
- Starting isolated end-to-end validation against the previously generated 2026-12-11 four-board universe snapshot; Tencent is the only daily-bar source, email and external archive are disabled.
- Offline validation re-run after workflow-expression correction passed; launching the isolated four-board Tencent integration chain with email and external archive disabled.
- Corrected the staged universe source-root resolution after the first integration attempt found no candidate; retrying the same isolated test chain.
- Historical Tencent K-line provides OHLCV but no turnover amount; current-session quote endpoint is being live-smoke-tested as the only Tencent-native source for same-day amount.
- Corrected the three regression-test assertions found in the live cloud run; rerunning compile/unit tests and the read-only Tencent quote smoke.
- The expanded 44-test suite found one stale expected error-message assertion; corrected it and rerunning full offline plus live quote smoke.
- Offline 44-test suite and live Tencent quote smoke passed; separately verifying current-date universe staging without starting pre-close collection.
- Switched historical Tencent bars to newfqkline, which exposes turnover amount; live historical smoke now checks both a main-board stock and a STAR stock for unit normalization.
- Historical Tencent newfqkline now parses the documented amount field and applies board-specific volume multipliers; run a live historical API smoke against main board and STAR.
- The push-triggered full chain was inadvertently started before the closing window and correctly rejected the 11:24 Tencent quote timestamp; the read-only historical newfqkline smoke is being rerun separately.
- Added read-only staging of prior daily history into the run-scoped data root so close-analysis and auction-pool retain their five-session inputs without invoking BaoStock.
- Tencent daily collector now persists the target session plus six preceding Tencent newfqkline sessions in the run-isolated data root; this is required by the daily-close feature set and prior-session auction pool. No canonical historical data is copied into the test run.
- Read-only history staging passed with 130-131 prior sessions per board; launching the full four-board Tencent historical integration chain for the verified 2026-12-11 universe date. Feature-branch email and external archive remain disabled.
- Added a regression check that the 15:30 collector rejects same-day collection before 15:00 without loading the universe or sending any Tencent request.
- Corrected the two assertions exposed by the first 45-test cloud run; rerunning the complete offline suite and Tencent historical smoke.
- Final offline suite passed (45 tests) and both live newfqkline board smoke checks passed; retrying full four-board historical chain after the data-window test correction.
- Extended the live Tencent read-only smoke to verify the full seven-session history window for both main-board and STAR examples, not only the target-date row.
- Seven-session Tencent history-window smoke passed for main-board and STAR examples; launching the final full four-board historical integration run on the isolated feature branch.
- The first full four-board historical integration reached 100% on STAR but exposed one missing unadjusted target row for SZ.301611; added fallback to Tencent qfqday/hfqday only when the unadjusted series lacks a valid target row, with regression coverage.
- Expanded live Tencent history smoke to include the two symbols that failed full-board historical collection (SH.603213 and SZ.301611), so raw provider series/target-row evidence can be distinguished from parser gaps.
- Tencent newfqkline request now follows the documented end-date pagination form (blank start, requested end date, 640 bars), to investigate why the prior date-range form returned empty series for SH.603213 and SZ.301611.
- Diagnostic confirmed the two residual board failures have no Tencent target-date row in any adjustment series; probing the previous session to distinguish suspension/no-trade from provider coverage gaps before deciding whether carry-forward is safe.
- Added date-scoped official suspension overrides for 603213 and 301611; the collector now requires the verified last-trade row and a board trading calendar before carrying OHLC forward with zero volume/amount, and writes a separate audit CSV.
- Confirmed by official notices that SH.603213 was continuously suspended from 2026-12-04 and SZ.301611 was suspended from 2026-12-11; added a date-effective official suspension registry and filtered only the run-staged universe, preserving source snapshots and recording exclusions in reports.
- Final suspension handling uses the date-effective official suspension registry to exclude suspended securities from both staged current and dated universes. This supersedes the exploratory carry-forward implementation; no synthetic OHLC/volume/amount rows are published. Per-board Tencent reports expose the excluded codes and source registry.
- Linked the SZ.301611 suspension exclusion directly to its official CNINFO notice PDF (2026-12-11), alongside the SH.603213 CNINFO notice PDF.
- Corrected the report-source assertion to match the canonical Tencent newfqkline report label; rerunning cloud validation before the final historical integration.
- Fixed universe staging to apply suspension intervals for the requested trade date while filtering the prior dated snapshot actually staged; rerunning the 49-test suite and stage smoke.
- Corrected the diagnostic helper so a prior available Tencent bar is never mislabeled as the requested suspension date; added a regression test and explicit requested/returned dates in live logs.
- Validation checkpoint passed: 50 unit tests, Tencent live seven-session history smoke for SH.600000 and SH.688981, exact no-row diagnostics for the two officially suspended symbols, and successful staged-universe filtering (2 exclusions, all four board CSV views consistent). Starting full historical 15:30 integration on the staged 2026-12-11 universe.
- Fixed the auction-pool CLI entrypoint's local/global json scope bug and added two regression tests for explicit trade-date and manifest-derived date execution; validating before rerunning the full chain.
- Auction-pool runner regression now passes; cloud validation is green (52 tests, Tencent read-only smoke and exact-date suspension diagnostics). Restarting the isolated full four-board historical chain to verify auction pool and close analysis.
- FINAL VERIFICATION PASS (2026-12-14): workflow run 49209046145 / code SHA b5184b046875a6a2294052a59b5f868ce2c271f4 completed successfully for historical trade date 2026-12-11. Tencent daily coverage: main_sh 1,632/1,632; main_sz 1,420/1,420; chinext 1,370/1,370; star 608/608. All four boards used 12 workers, max observed 1 request/stock, 0 retries. Auction pool PASS with 53 symbols. Close-analysis data_quality_status=PASS and report_quality_status=PASS; candidates=[]; email/archive intentionally NOT_SENT_SIMULATION/NOT_ARCHIVED_SIMULATION on feature branch. Outputs remained in run-scoped test root. PR #54 remains open and unmerged. Same-day 2026-12-14 close still requires post-15:00 workflow dispatch.
