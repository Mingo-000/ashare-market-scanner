# Research Layer Implementation & Remediation Plan

- Baseline: Research Layer Architecture Baseline V1.0 (USER-APPROVED)
- Branch: `refactor/ashare-business-system`
- Scope: Research-owned code, research tests and research documentation only
- Protected: Collectors, Analysis, Strategies; Reporting remains independently owned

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
| `hybrid-daily-v2-replay.yml` | existing manual workflow | leave unchanged and do not trigger |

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
| R-03 | Strategies | V3 `selected_by_day` still has research-side hard filters/ranking, not proven equivalent to formal Strategy API | exact feature adapter and candidate parameter mapping required; any Strategy API/parameter contract change requires separate confirmation; formal V3 strategy claims blocked meanwhile |
| R-04 | Analysis | normalized daily loader filters invalid rows/deduplicates before Research sees them | raw-file audit requires a supported read-only Analysis audit contract; any new Analysis interface/path requires second confirmation |
| R-05 | Analysis | historical point-in-time sector/concept membership and bars not proven in current research dataset | new Analysis feature/path/schema requires second confirmation; no current-membership backfill |
| R-06 | Collectors | missing snapshots/fields may imply source/cadence changes | collector code/config/source/schedule changes require separate second confirmation |
| R-07 | Reporting | research scripts import Reporting Markdown renderers | coordinate structured-output/report-render boundary with parallel Reporting work; no Reporting code changed |

## 7. Known limitations

- V2 is daily-bar replay and uses execution proxies; it does not prove intraday fills.
- V3 optimizer's research-side selector is not yet a formal Strategy replay; its results must not be described as validated production-strategy performance.
- Four-board market breadth/median return/turnover are cross-sectional proxies, not official index or net fund-flow data.
- Historical sector/concept membership and daily bars are not proven available point-in-time.
- 09:26/14:40/15:30 snapshots were previously reported missing; readiness must verify requested data families.
- Analysis normalized loader filters/deduplicates; its output alone cannot audit every raw source anomaly.

## 8. Safety

This remediation does not trigger collectors, production scans, formal email, long-running replay/optimization or cloud cleanup. Existing manual workflows remain unchanged. Research writes only under the existing research root in unique experiment directories. Protected layers, Reporting, orchestration, storage path policy, main and data assets are untouched.

## 9. Status

- V1.0 and all 12 modules: USER-APPROVED.
- Baseline file/dependency inventory and migration map: COMPLETE.
- Phase 1 foundation contracts added: dataset manifest, read-only diagnostics/readiness, write-once experiment metadata/completion, artifact SHA256 manifest and pure human promotion gate.
- V2 formal Strategy API call path: corrected in Research caller; requires isolated unit test execution.
- V3 formal Strategy adapter: BLOCKED pending exact feature/parameter mapping; no Strategy change made.
- No long-running research jobs executed; code tests not yet run in the target Runner environment.
