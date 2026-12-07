# Research Layer Implementation & Remediation Plan

- Baseline: Research Layer Architecture Baseline V1.0 (USER-APPROVED)
- Branch: `main` (sole authoritative business-code and workflow source)
- Scope: Research-owned code, research tests and research documentation only
- Protected: Collectors, Analysis, Strategies; Reporting remains independently owned

> **Current execution rule (2026-12-07, Beijing time):** `main` is the sole authoritative source for business code, tests, active documentation and workflows. Research code and tests are maintained on `main`. Historical branch names below are retained only where needed to explain past implementation decisions; they are never runtime sources. This document does not authorize production replay or optimization.

## 1. System architecture

Production remains Collectors -> Analysis -> Strategies -> Reporting. Research is a controlled, read-only consumer of persisted data and versioned Analysis outputs, with explicit calls to the formal Strategy execution interface. Research owns event sampling, execution simulation, evaluation, scoring research, optimization, isolated prototypes, regime/sector studies, portfolio studies, experiment lineage and governance evidence. Research outputs are candidate evidence, never production configuration.

## 2. Twelve business modules and boundaries

| Module | Owns | Does not own |
|---|---|---|
| datasets | dataset selection, immutable manifests, historical universe and point-in-time policy | collection, copying or mutation of source data |
| diagnostics | read-only completeness, duplicates, anomalies, readiness | repair, dropping or rewriting source rows |
| events | event definitions, signal-time samples, forward event cohorts | production strategy filters or forward-return calculation duplicated elsewhere |
| replay/backtest | formal Strategy API replay, fill simulation, costs, T+1, liquidity and portfolio ledger | copied production filters/scoring |
| evaluation | event/trade/portfolio metrics, risk and breakdowns | selection or parameter activation |
| scoring | factor studies, weight calibration and candidate score profiles | weakening formal hard filters |
| optimization | parameter spaces, sensitivity, search and walk-forward | writing active production parameters |
| strategy_lab | isolated research prototypes | production strategy registration/execution |
| regime_studies | market regimes, sector/concept rotation and relative strength | fabricating historical membership/features |
| portfolio | allocation, exposure, overlap, concentration and portfolio risk | production positions/orders |
| experiments | unique identity, versions, seeds, windows, metrics and artifact lineage | reusing or overwriting run IDs |
| monitoring/governance | drift evidence, change proposals and human approval gate | automatic promotion or production writes |

## 3. Dependency graph

```text
persisted data -> datasets -> diagnostics/readiness -> experiments/context
                                      |                    |
                                      v                    v
                              events/samples       pinned versions
                                      \                    /
                                       -> replay/backtest <- Analysis features
                                                  |
                                     Strategies.execute_strategy()
                                                  |
                                     execution/fill/portfolio ledger
                                                  |
                                     evaluation/risk/robustness
                                                  |
                         scoring / optimization / strategy_lab
                                                  |
                           regime_studies / portfolio research
                                                  |
                                  monitoring / governance
                                                  |
                              immutable structured artifacts
                                                  |
                                     Reporting renders only
```

Foundations precede execution; execution precedes evidence; evidence and OOS validation precede optimization and promotion. Sector/concept studies are blocked unless point-in-time membership and date-valid bars are available. Reporting renders structured outputs and does not recompute research results.

## 4. Current-to-target file migration map (baseline HEAD 5ae4fc5)

| Existing path | Target | Action |
|---|---|---|
| `research/__init__.py` | Research root | retain |
| `research/replay/daily_v2.py` | replay | retain; formal strategy execution API is the only rule execution route |
| `research/backtest/daily_v3.py` | backtest | retain forward-label proxy; extend only after execution contract tests |
| `research/evaluation/daily_v3.py` | evaluation | retain descriptive event metrics; do not call event sequence compound return portfolio NAV |
| `research/optimization/daily_v3.py` | optimization | retain legacy entry; formal-strategy validity blocked until its research selector is replaced by Strategy API adapter |
| `research/optimization/scoring.py` | scoring | move only with atomic import/test migration |
| `strategies/research_bridge.py` | Strategy bridge | retain; lazy delegation only, no research math |
| `analysis/data_access/daily_bars.py` | protected Analysis | read-only caller; path/normalization ownership remains Analysis |
| `storage/paths.py` | shared storage | reuse current research_root; no path-policy edits |
| `reporting/{files,replay,optimizer}.py` | parallel Reporting | leave rendering/serialization ownership there |
| existing replay/optimizer tests | tests | retain and extend |
| V2/V3 research execution workflow | no dedicated V2/V3 workflow exists on current `main` | do not reuse old hybrid workflows or production schedules; a separate research-only manual workflow belongs to the next business-preparation phase |

No raw data, historical output, cloud asset, data branch or report archive is moved, deleted, cleaned or overwritten.

## 5. Six phases and acceptance gates

### Phase 1 — Foundation
Inventory actual tree/callers/tests/workflows/paths/assets; freeze dataset manifests; run read-only diagnostics; establish unique experiment IDs and immutable artifact lineage. Acceptance: deterministic dataset hashes, completeness/duplicate/anomaly checks, unique run identity, write-once metadata/completion/artifact manifests, no source mutation.

### Phase 2 — Historical research core
Replay formal strategies through `ashare.strategies.engine.execute_strategy` with pinned strategy/parameter versions; keep signal-time facts separate from future labels; implement execution ledger for order timing, limits, suspensions, T+1, fees, slippage, liquidity/participation and fills. Daily open/close assumptions remain explicitly labelled proxies until intraday evidence exists. Acceptance: no direct Strategy evaluator bypass; no look-ahead; separate signal, eligible order, fill and P&L states.

### Phase 3 — Evidence and robustness
Implement event/trade/portfolio metrics, board/time/regime/sector/liquidity/score breakdowns, rolling walk-forward, untouched OOS, parameter perturbation and cost/fill stress. Keep event statistics separate from portfolio NAV. Acceptance: metric denominator/NA rules, OOS never used for selection, versioned stress assumptions.

### Phase 4 — Model research
Factor monotonicity/quantile/interaction/redundancy studies; parameter-space constraints, grid/random search, sensitivity, objectives and dynamic profiles. Every dynamic rule records point-in-time inputs, decision time, cadence, fallback, bounds, version and hash. Acceptance: compare candidates against static baseline, no future regime leakage, no formal parameter write.

### Phase 5 — Expansion
Isolated Strategy Lab prototypes; point-in-time regime/sector/concept rotation and relative strength; portfolio allocation/exposure/concentration/conflict research. Missing historical membership blocks studies rather than substituting current membership. Acceptance: prototypes remain research-only; data coverage explicit; portfolio ledger reconciles.

### Phase 6 — Operations/governance
Drift monitoring only where comparable production outcomes exist; evidence-backed change proposals; approval gate requires dataset/code/strategy/parameter/execution versions, OOS, walk-forward, stress evidence and explicit human approval. Acceptance: no production write path; at most READY_FOR_HUMAN_REVIEW.

## 6. Cross-layer blockers and second-confirmation register

| ID | Layer | Finding | Required action / confirmation |
|---|---|---|---|
| R-01 | Strategies | V2 previously called `evaluate_daily_replay` directly although formal `execute_strategy` exists | fixed in this remediation from Research caller only; no Strategy file changed |
| R-02 | Analysis | V2 uses existing `analyze_daily_replay` and daily-bar access contract | retain read-only; no Analysis change proposed |
| R-03 | Strategies | V3 previously used a research-side selector | RESOLVED at the Research caller: candidate hard parameters now map to the formal daily_replay parameter contract and qualification calls execute_strategy; remaining market/board/gap overlays and score ranking are research-owned by design. No Strategy file changed |
| R-04 | Analysis | normalized daily loader filters invalid rows/deduplicates before Research sees them | NOT PLANNED now. Use the existing normalized Analysis output; revisit only if a concrete research task exposes a blocking data-quality issue. No new Analysis audit interface is authorized. |
| R-05 | Analysis | historical point-in-time sector/concept membership and bars are not proven in the current research dataset | DEFERRED. Make no current changes to the existing time-point design. Revisit only if a concrete downstream task encounters a blocking issue; no current-membership backfill. |
| R-06 | Collectors | a downstream research task may need additional source fields or snapshots | DEFERRED. No collector changes now. A concrete downstream requirement must specify fields, source, date coverage and cadence, then receive separate user confirmation. |
| R-07 | Reporting | research scripts currently call existing Reporting Markdown renderers | DEFERRED. No Reporting code or cross-layer interface changes now. Keep current behavior; revisit only when a concrete task encounters an integration blocker. |

## 7. Known limitations

- V2 is daily-bar replay and uses execution proxies; it does not prove intraday fills.
- V3 candidate qualification now uses the formal Strategy API. Research market/board/gap overlays and profile ranking remain research-only; daily-bar execution and forward fills are still proxies, so results are not proof of executable production fills.
- Four-board market breadth/median return/turnover are cross-sectional proxies, not official index or net fund-flow data.
- Historical sector/concept membership and daily bars are not proven available point-in-time.
- 09:26/14:40/15:30 snapshots were previously reported missing; readiness must verify requested data families.
- Analysis normalized loader filters/deduplicates; its output alone cannot audit every raw source anomaly.

## 8. Safety

This remediation does not trigger collectors, production scans, formal email, long-running replay/optimization or cloud cleanup. The current main tree has no dedicated V2/V3 research execution workflow; the main offline validation workflow is a manual-only test entry, not a research runner. Research writes only under the existing research root in unique experiment directories. Protected Collector/Analysis/Strategy/Reporting interfaces and storage path policy are not changed except for Research-owned callers/utilities described in the current audit.

## 9. Status

- V1.0 and all 12 modules: USER-APPROVED.
- Baseline file/dependency inventory and migration map: COMPLETE.
- Phase 1 foundation contracts added: dataset manifest, read-only diagnostics/readiness, write-once experiment metadata/completion, artifact SHA256 manifest and pure human promotion gate.
- V2 formal Strategy API call path: corrected in Research caller and covered by the cloud test suite (see Section 11).
- V3 formal Strategy adapter: implemented in Research with point-in-time Analysis feature construction and candidate parameter mapping; covered by the cloud test suite (see Section 11). No Strategy file changed.
- The statements in this Section 9 reflect the earlier foundation-only checkpoint and are superseded by Sections 10–11 for current implementation and verification status.


## 10. Research-layer internal completion pass (2026-12-07)

### 10.1 Implemented module map

| Module | Research-owned implementation | Entry-point integration / acceptance boundary |
|---|---|---|
| datasets | datasets/manifest.py, runtime.py | V2/V3 create deterministic dataset manifests and record date/board coverage; source data is not copied or changed |
| diagnostics | diagnostics/data_quality.py, diagnostics/readiness.py | V2/V3 run read-only checks on rows returned by Analysis; BLOCKED stops the experiment |
| events | events/sampling.py | V2/V3 create deterministic event IDs and cohort counts by signal date |
| replay/backtest | replay/execution.py, strategies/formal_adapter.py, backtest/daily_v3.py | V2 and V3 use the formal execute_strategy("daily_replay", ...) API; shared cost calculation is used by both replay paths; daily fills remain explicitly labelled proxies |
| evaluation | evaluation/daily_v3.py, evaluation/robustness.py | descriptive event metrics, chronological walk-forward windows, embargo and cost-stress scenarios; event sequence metrics are not represented as portfolio NAV |
| scoring | optimization/scoring.py, scoring/factors.py | research-only factor quantiles and candidate score profiles; scores cannot replace Strategy hard filters |
| optimization | optimization/daily_v3.py, optimization/walk_forward.py | V3 candidate hard parameters are mapped to the formal daily_replay parameter keys and evaluated through the Strategy API; market/board overlays, profile scoring and top-N selection remain research-owned |
| strategy_lab | strategy_lab/prototypes.py | validates isolated research prototypes; does not register with the production Strategy registry |
| regime_studies | regime_studies/point_in_time.py | sector/concept membership requires effective dates; missing point-in-time dates fail closed |
| portfolio | portfolio/ledger.py | deterministic equal-weight research ledger with NAV and drawdown; no positions/orders |
| experiments | experiments/registry.py, experiments/artifacts.py | V2/V3 create unique experiment records, completion records and SHA256 artifact manifests; records are write-once |
| monitoring/governance | monitoring/drift.py, governance/promotion_gate.py | drift evidence and pending change proposals only; promotion gate never activates parameters |

### 10.2 Entry-point data and experiment lifecycle

- V2 (ashare/research/replay/daily_v2.py) reads persisted four-board daily bars through the existing Analysis data-access layer, runs prepare_dataset, checks readiness, pins daily_replay strategy/parameter metadata, creates a unique experiment directory, writes a dataset manifest, event cohort summary, output artifacts and SHA256 manifest, then writes a terminal completion record.
- V3 (ashare/research/optimization/daily_v3.py) performs the same dataset/readiness/experiment/artifact lifecycle. It records the candidate-space hash, random seed and chronological train/OOS windows.
- V3 builds a HistoricalReplayInput for each signal event from only the five prior daily bars and the signal-day bar. Candidate parameter values are mapped to the formal daily_replay parameter names and passed through execute_strategy; the research optimizer no longer owns a second implementation of those production hard filters.
- The optimizer's extra market/board/return/gap filters and research scoring profiles are explicitly research overlays, not Strategy rules. The unsupported pattern=none candidate was removed because it contradicts the formal A/B strategy qualification.
- Private adapter feature payloads are excluded from CSV output; the public research event schema remains clean.
- Replay cost calculations now share replay/execution.py. The daily open/close execution model remains a proxy and is not proof of intraday fillability.

### 10.3 Test coverage and workflow execution

- tests/unit/test_research_foundation.py now covers deterministic manifests, read-only diagnostics, readiness blocking, write-once experiment and artifact records, promotion gating, event identity, T+1 and limit-lock fill restrictions, walk-forward chronology, factor quantiles, Strategy API candidate-parameter mapping and execution, point-in-time membership fail-closed behavior, portfolio accounting, drift evidence and research dataset preparation.
- The foundation test class is imported by `tests/unit/test_optimizer_ab_integration.py`; the canonical main-only test entry is `.github/workflows/main-offline-full-validation.yml`, which runs `compileall` and the complete `unittest discover` suite on a Tencent Cloud self-hosted Runner.
- The canonical validation workflow is manual-only (`workflow_dispatch`). It is not a replay/optimization workflow and must not trigger production data collection, scans, reports or email. The prior `analysis-layer-tests.yml` and refactor-branch trigger instructions are historical and are not current workflow entry points.
- The previously observed main Run `47751835969` had no job records. Inspection found `runner.temp` expressions in job-level `env`, where that context is unavailable; the workflow now uses `github.workspace` for its isolated temporary paths. A fresh valid Run is still required to prove the corrected workflow executes.

### 10.4 Remaining hard boundaries

1. Analysis' normalized daily loader can filter/deduplicate source rows before Research receives them. The new diagnostic is complete only for the normalized rows it receives; raw-source auditing still needs a separately approved Analysis read-only contract.
2. Historical sector/concept point-in-time membership and date-valid board bars are not yet established. The new Research gate rejects missing effective dates; it does not invent membership history.
3. Collector source, field or schedule changes remain outside this pass and require separate confirmation.
4. Reporting still owns Markdown rendering. Research produces structured manifests/metrics and continues to call existing renderers; no Reporting file was changed.
5. Daily bars cannot verify actual opening auction fills, intraday liquidity, suspension/resumption timing or executable limit-price queue position. Execution outputs must retain proxy labels.
6. Research tests can be green while live historical data readiness remains blocked. No historical replay/optimization run is part of unit-test acceptance.

### 10.5 Non-effects

No Collectors, Analysis, Strategies, Reporting, Notifications, orchestration, storage path policy, workflow, main, data branch, reports branch, cloud asset or historical output was modified by this Research pass. No production workflow, collector, optimizer, email or cloud cleanup was triggered.


## 11. Verification result (2026-12-07)

- Verified code SHA: af018a9c52082125403d4359f60279bcaa03e8fb.
- Cloud validation Run: 47742876440 (Analysis Layer Unit Tests and Cloud Data Validation), conclusion SUCCESS.
- Python compileall: PASS.
- Existing analysis/strategy unit and regression command: 106 tests, OK.
- Read-only cloud daily-bar/universe/market-context validation: PASS_WITH_WARNINGS, critical_findings=0. Warnings are limited to no persisted 09:26, 14:40 and 15:30 market-context snapshots being available to that validation. This is not a research unit-test failure and no data was changed.
- The Run used the Tencent Cloud self-hosted Runner and validated the exact code SHA above. The test output included the imported ResearchFoundationTests suite and the research/strategy integration tests.
- This verifies the existing workflow's defined test suite; it is not a claim that every test file in the repository or every live historical replay/optimization scenario was executed.


### 10.6 Additional research utilities

- Factor diagnostics now include tie-aware Spearman rank correlation as well as quantile buckets.
- Strategy Lab can execute a supplied in-memory prototype over research rows and returns results explicitly marked research-only; it has no production registration, persistence or order path.
- Regime studies can compute sector-level mean/median return and constituent relative strength only after point-in-time membership validation succeeds.
- Portfolio research includes equal-weight NAV/drawdown plus board/strategy/stock exposure weights, maximum single-stock concentration and cross-strategy stock overlap.
- These are deterministic research utilities, not live trading or production monitoring services. Their results require suitable point-in-time input data and must retain the documented data/execution caveats.


### 10.7 Final expanded verification

- Latest research code SHA: 0883a495e897c01b96ef085675dc495db094ed31.
- Current-head cloud Run 47743561979 completed SUCCESS: compileall PASS; 110 unit/regression tests OK; read-only cloud validation PASS_WITH_WARNINGS with zero critical findings.
- Additional Strategy Layer workflow Run 47742754444 completed SUCCESS with 63 tests OK on SHA 3eea2dcf5abc779081f314e9525dc2580e80a461. The current-head Analysis workflow above is the acceptance evidence for the expanded Research utilities.
- Cloud validation warnings remain limited to missing persisted 09:26, 14:40 and 15:30 market-context snapshots. No data was modified.

## 12. Main-branch foundation audit and remediation (2026-12-07)

### 12.1 Current code and dependency findings
- The current main tree contains 53 entries under `ashare/research/`, covering all twelve approved responsibility modules. The research implementation is synchronized to main; the old refactor branch is not a runtime source.
- V2 reads persisted daily bars through the existing Analysis data-access layer and calls the formal Strategy execution API. V3 builds signal-time Analysis features, maps candidate hard parameters to the formal Strategy parameter contract and calls the formal Strategy API.
- Research-to-Analysis and Research-to-Strategy calls are intentional. Research still imports existing Reporting renderers (R-07 deferred by user). `ashare/strategies/research_bridge.py` is a legacy reverse-direction adapter; repository search found no current caller, so it is not part of the active V2/V3 execution path and was not changed because Strategy-layer changes are outside this authorization.
- V3's main entrypoint was missing module-level imports for dataset preparation, experiment lifecycle and Strategy registry functions. These imports are now explicit; a foundation test asserts their availability.

### 12.2 Dataset lineage and experiment lifecycle fixes
- V2/V3 now hash the exact daily CSV input files, including board, session filename, byte length and each file's SHA256. The aggregate and per-board fingerprints are recorded in the dataset manifest; mutable labels such as `current` are no longer used as the daily-data version.
- V2/V3 now write terminal `FAILED` or `CANCELLED` completion records for Python exceptions and interrupts after an experiment has been created. Existing terminal records remain write-once and are not overwritten. A hard process kill can still leave a `RUNNING` record; such a record must be treated as incomplete, never as success.
- Research outputs continue to use the isolated `research_root()` experiment directory. Input files are opened read-only; no source data, data branch, production results or formal strategy parameters are written by these changes.

### 12.3 Current workflow state
- The main tree contains 16 workflow YAML files: one reusable bootstrap and 15 callable workflows. GitHub reports all 16 as `active` (enabled); this is not evidence that they are currently running.
- All active business workflows that use the shared bootstrap specify `code_ref: main`. The current workflow inventory and trigger schedule are recorded in `docs/WORKFLOW_INVENTORY.md` Section 8.
- No dedicated V2/V3 research execution workflow exists on main. The manual-only `main-offline-full-validation.yml` is the canonical full test entry and does not run research jobs.
- The previous main full-validation Run `47751835969` failed before producing any job records. Its job-level `runner.temp` expressions were replaced with `github.workspace` paths. A new valid run is still required; do not claim the corrected workflow passed until its jobs and test logs are available.

### 12.4 Cross-layer decisions confirmed by the user
- R-04: no raw-source audit interface now; revisit only if a concrete issue blocks research.
- R-05: no time-point design changes now; revisit only when a concrete task encounters a blocker.
- R-06: no Collector changes now; additional collection requires a concrete field/source/cadence request and separate approval.
- R-07: no Reporting changes now; retain the current renderer calls and revisit only if a concrete integration blocker appears.

### 12.5 Validation still outstanding
- The code and tests have been committed to main. Run `47755290182` proves the corrected workflow can bootstrap and start validation, but the full offline suite remains blocked by the unrelated Reporting syntax error before unittest starts. The run used older SHA `1615b8830b0d6f4a57f80676834838a3d3b4e1f6`, before the last test-file syntax cleanup; it is not final evidence for latest main.
- No real V2 replay, V3 optimization, production scan, collector, email, data migration or cloud cleanup was triggered. The full-system validation blocker requires either separate approval for the one-line Reporting syntax correction or a user-approved isolated Research-only validation workflow; neither change is made under the current R-07 boundary.



## 12. Strategy Performance & Feedback subsystem design baseline (2026-12-07)

- The user approved the overall design direction for a Research-owned long-running subsystem that records formal recommendation snapshots, tracks post-recommendation outcomes, evaluates signal potential/fixed-horizon returns/exit simulations/executable portfolio results separately, diagnoses performance by regime and other dimensions, and returns structured evidence-backed proposals to Strategies.
- Canonical detailed design: `docs/STRATEGY_PERFORMANCE_FEEDBACK.md`. This document is the detailed specification; the present implementation document tracks its mapping to Research modules and implementation progress.
- Initial cadence: snapshot every recommendation; outcome tracking each trading day; weekly monitoring/alerts; monthly formal evaluation; quarterly strategic review.
- Initial observation windows: 20/60/120 trading days plus longer cross-regime evidence. Candidate/shadow observation starts at 20 trading days and 100 valid recommendation events as a provisional process gate, not a statistical guarantee. Formal promotion normally no more than once per month.
- Maintain Formal/Baseline, Candidate and Shadow tracks. Alerts may trigger diagnosis at any time but cannot mutate production parameters. No automatic promotion or formal strategy change.
- Every recommendation requires an immutable point-in-time snapshot of event identity, decision timestamp/price semantics, strategy/parameter/score versions and hashes, triggered conditions, point-in-time context, dataset/feature versions and readiness status. Historical results must use the original decision-time version; reconstructed history must be explicitly labelled.
- Separate matured, in-progress and blocked observations; maintain both signal-event statistics and grouped independent-opportunity/trade statistics.
- Separate four performance lenses: signal potential (MFE/MAE), fixed 1/3/5/10-day horizons, versioned exit-rule simulation, and executable-fill/portfolio simulation. Daily OHLC ambiguity must use finer data or a conservative documented rule; never assume the favorable intraday sequence.
- Evaluate win rate alongside mean/median/compound and after-cost returns, expected value, profit factor/payoff, drawdown/tail risk, volatility, consecutive losses, holding time, capital utilization, fillability and uncertainty. Do not optimize win rate alone.
- Attribute results by market regime, four boards, point-in-time industry/concept, liquidity, signal family, recommendation type, score band and horizon; investigate failure causes and compare baseline/candidate on identical samples and suitable market/sector controls.
- Structured proposals must include evidence lineage, sample maturity/size, baseline/candidate deltas, execution/cost assumptions, walk-forward/OOS and stress results, limitations and an explicit recommendation state. The Research promotion gate ends at human review; Strategy changes require separate authorization.
- Implementation sequence: (1) recommendation event contract; (2) outcome tracking/maturity; (3) execution/exit model; (4) evaluation/attribution; (5) drift, candidate and shadow comparison; (6) feedback governance and scheduling. Do not create a scheduled workflow before the data/event contract and earlier phases are accepted.
- This is an approved design direction, not a claim that recommendation snapshots, historical outcome tracking, live drift monitoring, shadow execution or scheduled feedback jobs are implemented. No new workflow, backfill, replay, optimization or production task was triggered by recording this design.


## 13. Strategy Performance & Feedback code framework (2026-12-07)

### 13.1 Implemented Research-owned code contracts — NOT TESTED

| Responsibility | Code | Current framework capability |
|---|---|---|
| Recommendation event contract | \`events/recommendations.py\` | Deterministic event identity; immutable snapshot payload; strategy/parameter/score hashes; adapter for current \`strategy_result_v1\`; exclusive write-once event files under \`research_root/recommendation_events/events\` |
| Event cohorts | \`events/sampling.py\` | Existing deterministic event IDs and signal-date cohorts retained |
| Outcome tracking | \`events/outcomes.py\` | Read-only exact-calendar 1/3/5/10-session returns; frozen decision-price reference when present, labelled close fallback, MFE/MAE, maturity and missing-bar blocking |
| Execution model | \`replay/execution.py\` | Daily fill proxy, T+1, one-price limit-lock, participation cap and costs; suspended/delisted/corporate-action bars blocked |
| Exit policies | \`replay/exit_policies.py\` | Versioned stop/target/trailing/MA/time exits; incomplete-horizon protection and suspended/delisted/corporate-action blocking; conservative same-bar handling |
| Performance evaluation | \`evaluation/performance.py\` | Separate signal-event and independent-opportunity summaries; win/loss, mean/median, payoff, profit factor, expected return, volatility, drawdown, tail quantiles, streaks, fill and holding-period summaries |
| Attribution/benchmarks | \`evaluation/attribution.py\` | Descriptive grouping and matched-date market/sector relative-return comparison; no causal failure labels |
| Formal/Candidate/Shadow | \`experiments/tracks.py\` | Track descriptors with hashes and paired same-key Formal/Candidate comparison |
| Drift and proposals | \`monitoring/drift.py\`, \`monitoring/feedback_cycle.py\` | Evidence-only drift comparison, structured feedback proposal with write-once persistence and review gate; no production mutation |
| Cadence and observation gate | \`monitoring/cadence.py\` | Pure due planner driven by explicit exchange-calendar week/month/quarter-end flags; provisional 20-day/100-event process gate; does not schedule or launch work |
| Governance | \`governance/promotion_gate.py\` | Existing gate remains capped at BLOCKED / READY_FOR_HUMAN_REVIEW; no activation |

Existing datasets, diagnostics, formal Strategy adapter, walk-forward optimizer, point-in-time regime studies, factor scoring, portfolio ledger, experiment registry and artifact hashing remain the shared foundation. No parallel Research system was created.

### 13.2 Actual Strategy output and integration boundary

- Current Strategy output envelope is \`strategy_result_v1\`, defined by \`ashare/strategies/outputs.py\`. The Research adapter validates that envelope and accepts only \`passed=true\` and \`candidate=true\`.
- Current orchestration callers were located: \`ashare/orchestration/daily_close_task.py\`, \`ashare/orchestration/afternoon_1440_task.py\`, and \`ashare/orchestration/auction_analysis_task.py\`. They call the Strategy engine and unwrap results for existing report builders.
- The snapshot adapter is implemented, but **automatic capture is NOT WIRED** into those callers. Doing so changes the orchestration/production call path and is outside the Research-only permission boundary. It requires separate explicit authorization identifying the exact caller files and whether capture may persist a copy into the Research root.
- No historical recommendation archive has been verified as complete. Existing historical candidate reports, if later used, must be marked reconstructed/proxy unless the original decision-time strategy, parameters, rank, timestamp and context can be proven.
- R-07 remains unchanged: no Reporting modification. No Collector, Analysis, Strategy, orchestration, notification, workflow, storage-policy or production-data code was modified.

### 13.3 Current limitations and deliberately deferred wiring

- Daily-bar MFE/MAE and exit fills are price-path/proxy evidence, not intraday executable fills. Corporate actions, suspension/delisting and price-adjustment semantics still require validation against actual data contracts.
- Point-in-time industry/concept membership and market/sector benchmark availability remain prerequisites for valid historical attribution.
- Formal/Candidate/Shadow descriptors and paired comparison utilities are implemented; no shadow strategy has been activated or run.
- Cadence is a pure planner only. No scheduled/manual workflow, backfill, long replay, optimizer run, notification or production task was created or triggered.
- The framework does not yet write to or consume a live production event stream. The future caller integration must preserve the exact Strategy result, effective parameters, rank, decision timestamp/price and point-in-time context.

### 13.4 Verification status

- Code framework: \`IMPLEMENTED_NOT_TESTED_ON_CURRENT_HEAD\`.
- Test plan: \`docs/STRATEGY_PERFORMANCE_FEEDBACK_TEST_PLAN.md\`.
- Runner Run #44 (\`47760688278\`) tested SHA \`ada93eb4dd3a26bc2b7934ada7033418ce60f927\`: bootstrap, dependency installation, legacy-branch audit and full \`compileall\` passed; 282 tests ran with 2 failures and 15 errors.
- All 12 feedback-specific tests and the existing Research foundation tests passed on Run #44. The full-suite failures/errors were in pre-existing Collector, Reporting, Auction-pool/notification and test-import areas; full repository regression is therefore not green.
- Important correctness fixes (snapshot hash validation, decision-price reference, calendar validation, exit maturity/special-bar handling, cadence period-end flags and paired-track maturity checks) were committed after Run #44. They have not yet been tested on current HEAD.
- Current retest target is the latest main commit after those fixes; see the test plan Section 10. The manual-only validation workflow must be triggered again.
- No historical backfill, full replay, optimization, Shadow run, production scan, formal email or scheduled research job has been started.


### 13.5 Repository-wide regression follow-up (2026-12-07)

- Main Offline Full-System Validation Run #45 ([47762525221](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47762525221)) executed on main SHA `494129394fefc2d25639e174ac5ef1307df8f4f6`: 288 tests, 287 passed, one error. The 12 Strategy Performance & Feedback tests passed.
- The only remaining error was an outdated test invocation in `tests/unit/test_afternoon_1440_reporting.py`; the test passed a report, CSV paths and output directory directly to Notifications instead of constructing a Reporting email draft.
- Corrected the test to use `build_email_draft(report, paths, self.out)` followed by `send_email(draft)`, preserving the missing-secrets/no-SMTP assertion.
- Fix is committed on main as `47d6e0eba148200fcc61a0ca9283b12f9e6bd7f8`. This is a test-only correction; no production notification, orchestration, Strategy or Research runtime behavior was changed.
- The fix has not yet been executed by the Runner. Repository-wide verification remains pending until a new Main Offline Full-System Validation run passes on a commit containing this fix.


### 13.6 Run #46 regression and Reporting correction (2026-12-07)

- Main Offline Full-System Validation Run #46 ([47763288891](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47763288891)), SHA `96401e9085d3075d2fc9b30f6c377f419fe4498b`: 289 tests, 288 passed, one error. Strategy Performance & Feedback tests passed.
- The remaining error was a genuine Reporting defect: `save_candidate_chart` attempted to read stock code/name from the recommendation record rather than the stock identity object.
- Fixed the chart title to use `stock["code"]` and `stock["name"]`; no Strategy, Research, orchestration or notification behavior changed.
- Fix commit: `1050441ce6edfd9cf4cde1410ff410f8e80873f2` on main. Full-suite Runner verification on a commit containing this fix is still pending.

## 14. Strategy Performance & Feedback — Phase 1 event-contract audit (2026-12-08)

### 14.1 Current-main inspection baseline

- Initial inspection HEAD: `02ae77d7f1f232c0ff10e93671fcc3fb450e34b1` (main, 2026-12-08 Beijing time).
- The requested `docs/MASTER_LEDGER.md` subsection `9.128` does not exist in the current main file. The active Strategy Performance & Feedback baseline is recorded in Master Ledger Sections 12–13, with subsequent project updates through Section 15. This pass used the current main content rather than assuming the missing subsection.
- Re-read the full approved design `docs/STRATEGY_PERFORMANCE_FEEDBACK.md`, Research architecture, implementation plan and test matrix before changes.
- Inspected the live Strategy contract and registry: `ashare/strategies/outputs.py`, `engine.py`, `parameters.py`, `registry.py`, and `scoring.py`. The envelope is `strategy_result_v1`; strategy ID/version, parameter version/hash, trade date, stock code, pass/candidate state and score fields are present. Rank and buy condition are currently emitted as null by the envelope builder.
- Inspected all three actual orchestration callers. `daily_close_task.py` calls `execute_strategy("daily_close", ...)` and selects A/B candidates; `afternoon_1440_task.py` calls `execute_strategy("intraday_1440", ...)`, applies the existing qualification and score fields, then sorts candidates; `auction_analysis_task.py` calls `execute_strategy("auction_next_day", ...)` and merges strategy rows with auction analysis by board/code.
- The auction path has two distinct dates: the source signal can belong to the previous session while the recommendation decision belongs to the current auction session. The adapter previously collapsed these into `result.trade_date`; it now preserves a payload `signal_date` as the source signal date and records `decision_date` separately.
- The three production callers do not currently persist Research recommendation snapshots. No historical snapshot archive has been proven complete. No dedicated Strategy Performance research workflow exists in the current main workflow tree.

### 14.2 Research-owned contract changes on main

- `ashare/research/events/recommendations.py` now records separate `signal_date` and `decision_date`, optional `decision_timestamp`, and an explicit occurrence identity.
- Event identity quality is explicit: `EXACT_SIGNAL_TIMESTAMP`, `EXPLICIT_OCCURRENCE_ID`, or `DATE_LEVEL_ONLY`. Date-only identity is a disclosed fallback, not falsely represented as an exact intraday event.
- A stable `opportunity_series_id` groups the same stock/board/strategy/track series without pretending that a series is already an independent trade episode. Episode grouping remains a later, versioned policy.
- Missing decision price, point-in-time context, score profile and lineage fields are explicitly surfaced. The snapshot does not invent price, timestamp, market regime, sector membership, dataset manifest or code SHA.
- The strategy-result adapter preserves an original payload `signal_date` where supplied and records the Strategy `trade_date` as `decision_date`. Optional decision timestamp and occurrence ID must be supplied by a future authorized caller.
- Existing integrity verification remains compatible with pre-extension snapshot identity fields; new snapshots hash the added identity fields and full snapshot content.
- Added tests for date/decision semantics, occurrence identity separation, opportunity-series identity, missing-context/lineage disclosure, non-positive price rejection and legacy snapshot integrity compatibility.

### 14.3 File-level changes

| File | Change |
|---|---|
| `ashare/research/events/recommendations.py` | Enriched Research-only immutable event identity, source/decision date separation, opportunity series key and explicit completeness metadata |
| `tests/unit/test_strategy_performance_feedback.py` | Added three event-contract regression tests |
| `docs/RESEARCH_LAYER_IMPLEMENTATION.md` | This phase audit and status |
| `docs/STRATEGY_PERFORMANCE_FEEDBACK.md` | Phase 1 contract decisions and limitations |
| `docs/STRATEGY_PERFORMANCE_FEEDBACK_TEST_PLAN.md` | Added event identity and date-semantics test cases |
| `docs/MASTER_LEDGER.md` | Added current Phase 1 status and next gate |

### 14.4 Phase 1 status and blockers

- Research-owned event contract: `IMPLEMENTED_PENDING_RUNNER_TEST`.
- Caller/data inventory: `READ_ONLY_INSPECTED`.
- Production snapshot capture: `NOT_WIRED`. Connecting `daily_close_task.py`, `afternoon_1440_task.py` or `auction_analysis_task.py` changes production orchestration and requires a separate, explicit second confirmation. No such files were modified.
- Actual recommendation snapshot coverage, historical point-in-time industry/concept coverage and cloud runtime data readiness were not audited in this pass. Existing documented warnings about absent persisted 09:26/14:40/15:30 market-context snapshots remain applicable until a new read-only data audit proves otherwise.
- No research workflow, schedule, backfill, historical replay, shadow run, optimization, production scan, collector, email or archive action was triggered.
- **Phase 1 is not yet accepted as complete.** The Research-side contract has been strengthened, but current-main Runner tests and the separately authorized production capture decision remain open.

### 14.5 Next phase-1 entry

1. Run the Research-specific tests and current-main offline regression on the exact latest SHA; retain Run ID and logs.
2. Present a separate caller-integration proposal with exact post-qualification capture points, effective parameter source, decision-time/price semantics, ranking availability, context/manifest fields, Research-root write behavior and failure isolation. Do not implement until explicitly approved.
3. Perform a read-only audit of existing historical recommendation artifacts and point-in-time data coverage only after the relevant cloud data scope is approved.
4. Do not enter Phase 2 outcome tracking until Phase 1 acceptance and input readiness are established.
