# Strategy Performance & Feedback
## 策略表现监测、历史回溯与反馈子系统设计基线 V1.0

- Status: USER-APPROVED DESIGN DIRECTION; implementation scope and each cross-layer change remain subject to the permissions in the master ledger.
- Repository: Mingo-000/ashare-market-scanner
- Canonical branch: main (PR #18 has been merged; the former refactor branch is no longer the runtime source).
- Date: 2026-12-07 (Beijing time)
- Parent architecture: docs/RESEARCH_LAYER_ARCHITECTURE.md
- Implementation tracking: docs/RESEARCH_LAYER_IMPLEMENTATION.md
- Master index: docs/MASTER_LEDGER.md, Section 9.128

## 1. Purpose and positioning

Build a long-running Research-owned subsystem that records formal strategy recommendations, follows their subsequent outcomes, evaluates performance under consistent and realistic assumptions, diagnoses strengths and failures, studies candidate improvements, and returns evidence-backed change proposals to the Strategy layer.

This is not a standalone periodic backtest script and not an automatic strategy-parameter updater. It is a governed feedback loop:

Strategy recommendation -> immutable recommendation snapshot -> outcome tracking -> evaluation and attribution -> robust candidate research -> structured change proposal -> human review -> separately authorized Strategy-layer implementation.

Research owns measurement, experiments, and proposals. Strategy owns formal production rules, parameters, and activation. No research result silently changes production behavior.

## 2. Operating cadence and observation windows

### 2.1 Proposed initial cadence

| Activity | Initial cadence | Purpose | Permission |
|---|---|---|---|
| Recommendation snapshot | Every recommendation event | Preserve the exact decision context | Record only; no strategy mutation |
| Outcome tracking | Every trading day, after required market data is available | Update each open observation cohort and maturity state | Research-only |
| Short-term monitoring | Weekly | Detect unusual deterioration or emerging failure patterns | Alert/investigate only |
| Formal performance evaluation | Monthly | Full metrics, attribution, robustness and candidate assessment | May create research proposals |
| Strategic review | Quarterly | Assess long-run stability and regime coverage | Review and research only |

A monitoring alert may be raised at any time. An alert is not authorization to alter formal strategy rules or parameters.

### 2.2 Initial rolling observation windows

- 20 trading days: short-term behavior and early deterioration signal.
- 60 trading days: recent performance assessment.
- 120 trading days: medium-term stability assessment.
- Longer history and regime-specific cohorts: cross-regime robustness.

These are overlapping observation windows, not separate optimization schedules. A window is evaluated only with samples that have fully matured for the metric/horizon in question. A 120-day window does not by itself prove cross-regime robustness; actual regime coverage and effective independent sample size must be reported.

### 2.3 Candidate observation and promotion thresholds

Initial governance starting points, to be calibrated from actual event frequency and dependence:
- Candidate/Shadow strategy should be observed for at least 20 trading days.
- Aim for at least 100 valid recommendation events before considering promotion evidence.
- Formal promotion should normally occur no more than once per calendar month.
- These are minimum process gates, not statistical guarantees. Correlated events from the same stock, sector, or market episode reduce effective sample size. Confidence intervals, dependence, regime coverage and out-of-sample evidence can require substantially more data.
- A candidate that does not meet evidence requirements remains research-only; do not lower the gate merely to force a decision.

## 3. Strategy version tracks and change control

Maintain three separately identified tracks:

1. **Formal/Baseline strategy** — the exact currently approved production strategy, hard filters, score profile and parameter snapshot. It remains the production reference and must be reproducible historically.
2. **Candidate strategy** — a research-generated parameter, scoring, regime-profile or rule hypothesis. It is isolated and cannot participate in production recommendation.
3. **Shadow strategy** — a candidate executed in parallel on the same decision timestamps and eligible universe, recording hypothetical recommendations and outcomes without affecting production.

Compare baseline and candidate on the same dates, stock universe, input availability, execution model, cost assumptions and portfolio constraints. Preserve immutable version IDs and hashes.

Controls:
- No automatic update of formal parameters, hard conditions, strategy enablement, scoring weights or production configuration.
- Research alerts may be frequent; formal changes must not chase weekly noise.
- Monthly is the normal formal review cadence; a formal release should not exceed one version promotion per month without a separately documented exceptional review and explicit user approval.
- A poor short-term result triggers diagnosis, not an automatic parameter change.
- A conclusion may be “no change”, “collect more evidence”, “narrow applicability”, “add a regime-specific candidate”, “change exit research”, or “develop a new prototype”. Optimization must not be forced to produce a parameter change.
- Any change to Strategy code, formal parameter contracts, hard filters, scoring or activation requires a separate explicit user authorization and the established cross-layer review.
- Formal hard filters cannot be weakened or bypassed by research scores.

## 4. Immutable recommendation event and point-in-time snapshot

Every formal recommendation must have a stable event identity and immutable snapshot sufficient to reconstruct why it was selected. At minimum record:

- Event ID, stock identifier, board, recommendation date, signal timestamp and recommendation type (e.g. intraday/close candidate, next-day candidate).
- Decision price and its exact definition/source/time; distinguish signal reference price, assumed entry price and actual fill price.
- Strategy identifier/version, formal parameter snapshot and hash, hard-filter result, score model/profile version and weight hash.
- Triggered conditions, rejected/accepted conditions, score components and rank/top-N context where available.
- Point-in-time market regime, industry/concept classification and membership version, relevant board/market context, and source/data availability timestamps.
- Dataset, feature, analysis-contract, and code versions/SHA where available.
- Data quality/readiness status and missing-context warnings.
- Any later correction must be an append-only correction/superseding record with provenance; never rewrite the original decision snapshot.

Historical outcomes must be evaluated against the strategy version and information actually available at the original signal time. Do not rerun old recommendations through current parameters and claim that as historical production performance. Do not use future prices, future regime labels, future constituent membership or revised data unavailable at decision time.

If historical recommendation snapshots do not exist or are incomplete, label the affected period as reconstructed/proxy research. Do not represent reconstructed candidate lists as actual formal recommendations.

## 5. Outcome maturity and cohort accounting

Track each recommendation independently through its required observation horizons. Distinguish:
- Matured observations: the full required horizon has elapsed and required data is available.
- In-progress observations: the horizon has not elapsed.
- Blocked/unavailable observations: missing or invalid data prevents evaluation.
- Special outcomes: suspension, delisting, listing-age constraints, corporate actions, limit-lock conditions and other non-standard cases.

Never classify an immature event as a loss or silently remove it from the denominator. Report sample counts and reasons for excluded/blocked observations alongside every metric. Apply point-in-time universe membership and survivorship-bias controls; delisted or otherwise unavailable names must not disappear from historical universes merely because they are inconvenient.

Maintain two complementary counting views:
- **Signal-event view:** every valid recommendation event is counted, including repeated recommendations; measures signal discovery and event-level behavior.
- **Independent opportunity/trade view:** repeated signals in the same stock are grouped under a documented episode/position rule; measures actionable opportunity and avoids overstating results from repeated correlated recommendations.

Do not merge these two views into one headline statistic.

## 6. Four complementary performance lenses

Do not compress all results into one return number. Report at least these distinct lenses:

### 6.1 Signal potential
Measures the post-signal price path without claiming an executable trade:
- Maximum favorable excursion (MFE).
- Maximum adverse excursion (MAE).
- Maximum/minimum post-signal return over defined horizons.
- Time to reach specified return thresholds.
- Frequency and duration of favorable/unfavorable moves.

Label these as price-path or signal-potential statistics, not realized trading profit.

### 6.2 Fixed-horizon returns
For matured cohorts, calculate next trading day, 3-, 5- and 10-trading-day outcomes (and other approved horizons where justified). Specify exact entry reference, corporate-action adjustment, close/open convention, and denominator. Report arithmetic mean, median, distribution/quantiles and sample size. Fixed-horizon return is not equivalent to a portfolio strategy return.

### 6.3 Exit-rule simulations
Evaluate separately versioned exit policies, such as fixed profit target, fixed stop, trailing stop, MA5-based exit, or time-based exit. Each exit policy must specify:
- Entry eligibility and entry timing.
- Earliest legal exit under T+1.
- Order timing and price convention.
- Stop/target priority and ambiguity handling.
- Gap-through behavior, limit-up/down and suspension handling.
- Fees, taxes, slippage and liquidity assumptions.

Do not combine outcomes from different exit rules into one metric.

### 6.4 Executable-fill and portfolio simulation
Where data supports it, model actual constraints: T+1, limit-up/down queue/fillability, suspension, liquidity/participation, price limits, order timing, fees, taxes, slippage, position sizing, simultaneous candidates, capital limits and portfolio exposure. Distinguish signal qualification, theoretical eligibility, simulated order, simulated fill and portfolio P&L.

Daily OHLC bars cannot reveal the intraday sequence of high and low. If both stop and target are touched on the same daily bar, do not assume the favorable event happened first. Use higher-frequency evidence where available or a conservative, explicitly documented ambiguity rule. Daily-bar fills remain proxies and must never be described as verified live fills.

## 7. Core metrics

At minimum evaluate:
- Win rate, with the win definition and denominator explicitly stated.
- Mean, median, compounded and distributional return as appropriate to the evaluation lens.
- Profit factor, payoff ratio, expected value per event/trade.
- Maximum drawdown, downside/tail loss, volatility and recovery time.
- Consecutive wins/losses and loss clustering.
- Holding period, turnover, capital utilization and exposure.
- MFE/MAE and conversion of favorable excursion into realized simulated return.
- Fill rate, unfilled rate, partial-fill rate and reasons, where execution data permits.
- After-cost return and sensitivity to fees/slippage.
- Sample size, effective sample size where estimable, uncertainty/confidence intervals and maturity coverage.

Do not optimize win rate in isolation. The system objective is durable after-cost expected return under acceptable drawdown/tail risk and realistic fillability, with stable behavior across market environments. A high win rate can be undesirable if it is achieved by truncating winners or accepting rare large losses.

## 8. Attribution, failure diagnosis and comparison groups

Break down results where data is valid by:
- Market regime and breadth/market state.
- Four boards: Shanghai Main, Shenzhen Main, ChiNext and STAR.
- Industry and concept, with point-in-time membership.
- Liquidity/volume/turnover bands.
- Signal/pattern family and recommendation type.
- Score band/rank and individual score components.
- Time period and holding horizon.
- Entry/exit rule and execution constraint.

Investigate loss/failure attribution, including market weakness, sector weakness, late/extended entry, abnormal volume, high-level acceleration, poor liquidity, limit-lock/unfillable orders, timing mismatch, stop/target ambiguity and data defects. These are hypotheses to test, not labels to assign without evidence.

Use suitable comparison groups:
- Formal baseline versus candidate/shadow on identical timestamps and universe.
- Broad-market reference for market contribution.
- Same-sector/concept or matched-universe reference where reliable.
- Other appropriate controls, without substituting benchmark performance for strategy performance.

A positive absolute return does not establish strategy edge if the comparable market/universe performed better. Conversely, relative underperformance in a rising market should be interpreted with risk and exposure, not one metric alone.

## 9. Overlap, repeated signals and portfolio effects

In addition to event-level statistics, evaluate:
- Repeated signals in the same stock and the grouping rule for independent opportunities.
- Concurrent recommendations and capital competition.
- Sector/concept concentration, single-stock concentration and correlated exposures.
- Cross-strategy overlap, conflicts and duplicate exposure.
- Position sizing, cash usage, turnover and portfolio drawdown.

A large number of correlated recommendations must not be treated as the same number of independent observations. Portfolio-level compounded results must remain distinct from descriptive event returns.

## 10. Drift monitoring and alert policy

Daily tracking supports weekly monitoring and monthly evaluation. Alerts may be raised for:
- Recent return or win-rate deterioration relative to a suitable historical baseline.
- Abnormal drawdown, tail loss or consecutive-loss behavior.
- Deterioration concentrated in a regime, board, sector or signal family.
- Changes in score/factor distribution or recommendation mix.
- Lower fillability or higher unfilled rate.
- Material divergence between simulated and observed execution, when actual fills are available.

Alerts initiate diagnosis and evidence collection. They do not change formal strategy parameters. Use minimum sample and maturity requirements, persistence checks and uncertainty estimates to reduce false alarms. Avoid repeated testing of many subgroups without accounting for multiple comparisons.

## 11. Research-to-Strategy feedback contract

Research must deliver a structured, versioned change proposal rather than raw metrics or a direct parameter write. Each proposal should include:
- Proposal ID, status, owner module and affected strategy/version.
- Problem statement and evidence window.
- Dataset/manifest, code SHA, feature, strategy, parameter, scoring and execution-model versions.
- Baseline and candidate definitions, exact parameter deltas and allowed ranges.
- Sample counts, maturity, confidence/uncertainty and regime coverage.
- Event, opportunity and portfolio-level results kept distinct.
- Costs, fillability, T+1, limit and liquidity assumptions.
- Walk-forward/out-of-sample, perturbation, stress and baseline-comparison results.
- Known data limitations, alternative explanations and unresolved risks.
- Recommendation: no change / collect more evidence / reject / continue shadow / ready for human review.
- Required approval and implementation scope.

The Strategy layer may consume approved research proposals through an explicit bridge, but formal production changes remain a separately authorized Strategy-layer task. The Research promotion gate can report BLOCKED or READY_FOR_HUMAN_REVIEW; it must never deploy or overwrite production configuration.

## 12. Data, execution and statistical integrity

- Freeze dataset manifests and all relevant code/model versions per experiment.
- Use point-in-time features, universe membership, sector/concept constituents and market context.
- Enforce chronological train/validation/out-of-sample partitions, rolling walk-forward and appropriate embargo.
- Avoid look-ahead, survivorship, selection, repeated-testing and data-leakage bias.
- Compare candidates on identical samples and execution assumptions.
- Use parameter perturbation and cost/liquidity stress tests; avoid selecting a fragile single optimum.
- Report missing historical snapshots and unavailable source fields. Existing readiness warnings about missing 09:26/14:40/15:30 snapshots must be respected; do not infer intraday context that was not persisted.
- If historical recommendation snapshots, point-in-time constituents or intraday data are absent, narrow the claim and mark the result as proxy/reconstructed. Do not fabricate or silently backfill missing history.

## 13. Research module ownership

Use the existing Research architecture rather than creating a second system:
- datasets / diagnostics: frozen inputs, point-in-time readiness and data-quality gates.
- events: recommendation/event identity, cohorts and maturity.
- replay / backtest: formal Strategy API replay and versioned execution/exit/portfolio simulation.
- evaluation: metrics, maturity accounting, breakdowns, risk and attribution.
- scoring / optimization: factor, score and parameter candidates.
- regime_studies: market and sector/concept conditional performance with point-in-time data.
- portfolio: overlap, exposure, capital and portfolio-level effects.
- experiments: immutable experiment/proposal lineage and artifact hashes.
- monitoring / governance: drift alerts, structured change proposals and human promotion gate.
- strategy_lab: isolated new strategy prototypes.

No unnecessary micro-modules or independent workflows should be created before actual callers, data contracts and responsibilities are established. Research must continue to reuse the formal Strategy execution API rather than copy production selection logic.

## 14. Implementation phases and acceptance gates

1. **Recommendation event contract:** inspect real formal recommendation outputs and callers; define immutable event snapshot, identity, price/timestamp semantics, version lineage, repeated-event grouping and missing-history status.
2. **Outcome tracking and maturity:** build read-only daily tracking for each cohort and horizon; validate corporate actions, suspensions, delisting, incomplete bars, maturity and coverage.
3. **Execution and exit model:** specify entry/exit policies, T+1, price limits, order/fill assumptions, intraday ambiguity, costs, slippage, liquidity and portfolio constraints; label daily proxies.
4. **Evaluation and attribution:** implement metrics, event/opportunity/portfolio views, market/board/sector/signal breakdowns, failure analysis, benchmarks and uncertainty.
5. **Drift, candidates and shadow comparison:** weekly alerts, monthly formal assessment, candidate optimization, walk-forward, stress tests and same-time shadow comparison.
6. **Feedback governance and scheduling:** structured proposals, human approval, audit trail and only then periodic workflow scheduling with production isolation.

Each phase requires file-level scope, tests and documented acceptance. A green unit-test suite does not establish strategy profitability or live fillability. Do not launch long historical backfills, full replay/optimization, production workflows, or cross-layer changes merely because the design document exists; obtain the relevant authorization and verify data readiness first.

## 15. Non-negotiable boundaries

- Research is read-only toward Collectors, Analysis, formal Strategies, Reporting, Notifications, orchestration, storage policy and production data unless the user separately authorizes a concrete cross-layer change.
- No research workflow may trigger production scans, live orders, formal strategy activation or production email.
- No automatic parameter/hard-filter/score change.
- No overwrite or deletion of historical recommendation snapshots, source data or experiment artifacts.
- Research output remains in the established research root, in unique, traceable experiment/proposal paths.
- Preserve the user's established cloud-first asset policy: runtime datasets and results remain in the cloud asset store; GitHub holds code and necessary versioned documentation, not routine runtime result dumps.
- Any change to collection source/frequency/fields, Analysis feature contracts, Strategy API or production parameters requires the corresponding separate explicit user approval.


## 16. Code framework implementation mapping (2026-12-07)

The first Research-owned code framework has been added to the canonical \`main\` branch. Implementation details and current limitations are tracked in \`docs/RESEARCH_LAYER_IMPLEMENTATION.md\` Section 13; the required verification matrix is \`docs/STRATEGY_PERFORMANCE_FEEDBACK_TEST_PLAN.md\`.

Implemented code contracts:
- \`events/recommendations.py\`: immutable recommendation snapshot builder, deterministic event/hash identity, current \`strategy_result_v1\` adapter, write-once per-event persistence.
- \`events/outcomes.py\`: exact trading-calendar outcome tracking, 1/3/5/10-session close returns, MFE/MAE, maturity and missing-bar blocking.
- \`replay/execution.py\` and \`replay/exit_policies.py\`: existing daily fill/cost proxy plus versioned exit policy simulation and conservative same-bar ambiguity.
- \`evaluation/performance.py\` and \`evaluation/attribution.py\`: event/opportunity metrics, risk/streak/fill summaries, descriptive attribution and matched benchmark comparisons.
- \`experiments/tracks.py\`: Formal/Candidate/Shadow version descriptors and paired comparison.
- \`monitoring/drift.py\`, \`monitoring/cadence.py\`, \`monitoring/feedback_cycle.py\`: evidence-only drift, pure cadence planner, structured proposal orchestration.
- Existing dataset manifests, readiness diagnostics, Strategy API adapter, walk-forward, point-in-time studies, portfolio ledger, experiment registry, artifact hashes and human promotion gate remain the common foundation.

Important integration finding:
- The formal Strategy API emits \`strategy_result_v1\`. Production callers were identified in \`ashare/orchestration/daily_close_task.py\`, \`ashare/orchestration/afternoon_1440_task.py\` and \`ashare/orchestration/auction_analysis_task.py\`.
- Research can adapt the result envelope, but automatic snapshot capture has not been connected to these callers. That connection changes orchestration/production behavior and requires separate explicit authorization. No cross-layer file was modified.
- Historical recommendation snapshots and point-in-time context coverage have not been proven complete. Reconstructed candidates must remain labelled as reconstructed/proxy.
- No schedule/workflow, historical backfill, shadow run, full replay, optimization or production task has been created or triggered.

Verification state: \`IMPLEMENTED_NOT_TESTED\`. No tests were run by request. The exact test matrix and deferred limitations are documented in \`docs/STRATEGY_PERFORMANCE_FEEDBACK_TEST_PLAN.md\`.

## 17. Phase 1 event-contract audit update (2026-12-08)

The first implementation pass inspected the current main Strategy API and all three real orchestration callers. The current `strategy_result_v1` envelope carries strategy/version, parameter version/hash, trade date, stock code, candidate state and score fields; its rank is currently null. The 15:30 and 14:40 callers unwrap the Strategy result before final report assembly, and the 14:40 caller sorts qualified candidates later. The auction caller merges auction analysis and strategy output; its source signal date may be the previous session while the decision date is the current 09:26 session.

Research-owned event snapshots now preserve source `signal_date` separately from `decision_date`, support an explicit decision timestamp and occurrence ID, disclose whether identity is exact-timestamp, explicit-occurrence or date-level fallback, and carry a stable stock/board/strategy/track opportunity-series key. The series key is not an independent opportunity/episode ID; episode grouping remains a separately versioned rule. Missing or non-positive decision price, score profile, point-in-time context and lineage are explicitly marked rather than inferred; a zero/negative price is stored as null and cannot become an outcome reference. Legacy snapshot identity validation is retained for pre-extension records.

The Research adapter now preserves `payload.signal_date` when present and records `result.trade_date` as the decision date. Existing event and snapshot hashes are validated; legacy identity validation remains compatible with snapshots created before the identity extension.

**Important limits:** this does not connect snapshot persistence to production callers. Automatic capture remains `NOT_WIRED` pending separate explicit approval for the three orchestration files. No source/production layer, workflow, collector, Analysis contract, Strategy contract, Reporting, notification or data asset was modified. No historical snapshot coverage or live point-in-time context completeness is claimed. The new contract remains pending Runner verification; Phase 1 is not yet accepted.
