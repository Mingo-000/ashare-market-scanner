# Research Layer Architecture Baseline V1.0

- Status: USER-APPROVED DESIGN BASELINE; implementation not yet authorized by this document alone.
- Repository: Mingo-000/ashare-market-scanner
- Current business-code and workflow source: `main` (sole authoritative branch)
- Design baseline date: 2026-12-07 (Beijing time)
- Last documentation status review: 2026-12-12 (Beijing time)

`main` remains the sole authoritative source for business code, tests, active documentation and GitHub Actions workflows. Research code, where present, is research-only and does not become a production runtime source by virtue of existing on `main`.

## 1. Mission and positioning

The research layer is the system's model research, experimentation, historical validation, and controlled-promotion center. It is not a second production strategy engine and is not merely a backtest script collection.

It answers four questions:
1. Is the selected historical dataset sufficiently complete, point-in-time correct, and suitable for the research question?
2. Which event definitions, features, scoring approaches, parameter sets, strategy prototypes, and combinations show useful behavior?
3. Are observed results robust after realistic execution constraints, costs, out-of-sample validation, and regime/board breakdowns?
4. How can a research finding become a traceable proposal without silently changing production collectors, analysis, or strategy behavior?

The research layer owns research orchestration and evaluation. It must reuse the existing analysis layer for production feature computation and the strategy layer for formal strategy execution wherever possible.

## 2. System-level flow

Collectors -> Analysis -> Strategies -> Reporting remain the production business flow. Research is a controlled, primarily read-only consumer of historical datasets and versioned outputs, with explicit calls into Analysis and Strategies.

Research may produce dataset manifests and readiness diagnostics; event samples and forward labels; replay/backtest results and performance metrics; factor/score studies and candidate scoring profiles; candidate parameter sets and optimization comparisons; experimental strategy prototypes; market-regime, sector/concept rotation, and portfolio studies; robustness reports and change proposals.

Research outputs are not production configuration. Candidate artifacts must never automatically overwrite formal analysis parameters, strategy parameters, collector settings, workflows, or production data.

## 3. Twelve business modules

These are responsibility modules, not a requirement to create twelve independent workflows. Keep code grouped by stable responsibility and avoid splitting into unnecessary micro-modules.

### 3.1 Dataset management (datasets)
- Select date ranges, boards, universes, data families, and exact source versions.
- Create immutable dataset manifests and record coverage.
- Respect historical universe membership and point-in-time availability.
- Pin data, feature, and snapshot versions per experiment.
- Never silently substitute current constituents for historical constituents.

### 3.2 Research diagnostics (diagnostics)
- Read-only completeness, duplicate, anomaly, missing-field, date-coverage, and cross-source consistency checks.
- Report data readiness by research task and identify which questions are blocked.
- Distinguish valid pre-listing -1 placeholders from malformed OHLCV records according to the established data contract.
- Findings about missing collector fields, data sources, or collection cadence are proposals only.

### 3.3 Event studies (events)
- Define and sample events such as volume/price patterns, moving-average behavior, first-board/limit-up behavior, auction behavior, sector strength, and relative strength.
- Measure event frequency and conditional forward outcomes.
- Event definitions must use only information available at the signal timestamp.
- Forward-return labels and execution proxies are owned by backtest/evaluation utilities, not duplicated in analysis.

### 3.4 Replay and backtesting (replay, backtest)
- Replay formal strategies against historical, point-in-time inputs.
- Build an extensible execution simulation covering signal time, order timing, fillability, limit-up/down, suspensions, T+1, fees, slippage, liquidity, and holding/exit rules.
- Distinguish signal qualification, theoretical eligibility, executable fills, and realized simulated P&L.
- The current daily_v3 future-label/next-open proxy is not yet a complete portfolio backtest engine; extend it without misrepresenting current capabilities.

### 3.5 Performance evaluation (evaluation)
- Win rate, average/compound return, profit factor, payoff ratio, drawdown, volatility, consecutive losses, holding time, turnover, capital utilization, and trade count.
- Breakdowns by board, month/period, market regime, sector/concept strength, liquidity, signal family, score band, and holding horizon.
- Keep event-sequence descriptive statistics distinct from portfolio-level compounded backtest results.

### 3.6 Scoring research (scoring)
- Single-factor studies, factor direction/shape, interaction analysis, composite score construction, weight comparison, score calibration, and candidate ranking research.
- Candidate dimensions may include volume/price quality, trend, market regime, sector/concept strength, relative strength, and risk.
- Formal hard filters remain owned by the strategy layer and cannot be softened or replaced by a score.
- Dynamic weights are hypotheses to validate, not assumed improvements.

### 3.7 Parameter optimization (optimization)
- Parameter-space definitions, sensitivity analysis, grid/random/other search, multi-parameter comparison, per-strategy profiles, and environment-conditional parameter studies.
- Dynamic parameter research must specify input variables, decision timestamp, update cadence, valid range, fallback behavior, and version.
- Optimizers create candidate parameter versions only; they do not activate or overwrite formal parameters.

### 3.8 Strategy laboratory (strategy_lab)
- Research-only prototypes for new patterns, auction strategies, limit-up follow-through, trend, rotation, and multi-strategy concepts.
- Prototypes remain isolated from production strategy registration and execution.
- Promotion requires documented evidence and explicit user approval before formal strategy-layer implementation.

### 3.9 Market regime and sector/concept studies (regime_studies)
- Study market breadth, turnover, trend/oscillation/downtrend regimes, sector/concept strength and persistence, rotation speed, leaders, and stock-relative-to-sector behavior.
- Analysis computes factual features; research tests their predictive/conditional value.
- Historical sector/concept membership and snapshots must be point-in-time correct. Current membership must not be backfilled as historical truth.

### 3.10 Portfolio and risk research (portfolio)
- Study simultaneous candidates, capital allocation, position sizing, sector concentration, overlapping signals, strategy conflicts, correlation, exposure, drawdown, and cash utilization.
- Research-only allocation simulations do not authorize automated trading or production position changes.

### 3.11 Experiment tracking (experiments)
Every experiment must record at least:
- experiment_id and status;
- repository commit SHA and code version;
- dataset manifest/version and date range;
- analysis/feature contract version;
- strategy identifier, strategy version, and parameter snapshot/hash;
- score model/profile version;
- execution/cost model version;
- train/validation/out-of-sample windows;
- search space, random seed, and objective;
- start/end time (Beijing time), runtime, outputs, metrics, and warnings.

Support reproducibility, comparison, lineage, and immutable experiment artifacts.

### 3.12 Monitoring and governance (monitoring, governance)
- Monitor live-vs-backtest drift, performance deterioration, score/factor drift, and regime changes using available production outcomes.
- Produce change proposals and promotion-gate evidence.
- Promotion is a human-approved process; no automatic mutation of production layers.

## 4. Target package layout

This is the target structure, not a claim that every file already exists. Migrate only after current tree, imports, workflow references, and tests have been inventoried.

    ashare/research/
    ├── __init__.py
    ├── datasets/
    │   ├── __init__.py
    │   ├── registry.py
    │   ├── manifest.py
    │   └── selectors.py
    ├── diagnostics/
    │   ├── __init__.py
    │   ├── data_quality.py
    │   └── readiness.py
    ├── events/
    │   ├── __init__.py
    │   ├── definitions.py
    │   └── event_study.py
    ├── replay/
    │   ├── __init__.py
    │   └── daily_v2.py
    ├── backtest/
    │   ├── __init__.py
    │   ├── engine.py
    │   ├── execution.py
    │   ├── costs.py
    │   ├── portfolio.py
    │   └── daily_v3.py
    ├── evaluation/
    │   ├── __init__.py
    │   ├── metrics.py
    │   ├── breakdowns.py
    │   ├── risk.py
    │   └── robustness.py
    ├── scoring/
    │   ├── __init__.py
    │   ├── factors.py
    │   ├── profiles.py
    │   ├── weighting.py
    │   └── comparison.py
    ├── optimization/
    │   ├── __init__.py
    │   ├── daily_v3.py
    │   ├── search.py
    │   ├── parameter_space.py
    │   ├── objectives.py
    │   └── walk_forward.py
    ├── strategy_lab/
    │   ├── __init__.py
    │   ├── registry.py
    │   ├── prototypes/
    │   └── evaluation.py
    ├── regime_studies/
    │   ├── __init__.py
    │   ├── market_regimes.py
    │   ├── sector_rotation.py
    │   └── relative_strength.py
    ├── portfolio/
    │   ├── __init__.py
    │   ├── allocation.py
    │   └── exposure.py
    ├── experiments/
    │   ├── __init__.py
    │   ├── context.py
    │   ├── registry.py
    │   └── artifacts.py
    ├── governance/
    │   ├── __init__.py
    │   ├── promotion_gate.py
    │   └── change_proposals.py
    └── monitoring/
        ├── __init__.py
        ├── performance_drift.py
        └── model_drift.py

Existing code mapping (to re-verify against the latest branch before any move):
- ashare/research/replay/daily_v2.py: retain under replay.
- ashare/research/backtest/daily_v3.py: retain and incrementally extend; it currently provides forward labels/execution proxies, not a complete portfolio simulator.
- ashare/research/optimization/daily_v3.py: retain as the current optimization entry, then split stable reusable responsibilities.
- ashare/research/optimization/scoring.py: assess migration to research/scoring/; update all imports/tests/workflows atomically.
- ashare/strategies/research_bridge.py: stays in Strategies as an explicit bridge; it delegates to Research and does not own research calculations.

Do not blindly create all target files in one commit. Create a file only when its responsibility and caller are established.

## 5. Cross-layer contracts and hard permissions

### Research -> Collectors
- Read existing persisted data only through approved storage/data access routes.
- May diagnose coverage/quality and propose source, field, schedule, or collection improvements.
- Must not import/call collector execution paths, trigger collection, modify collector code/config/workflows, alter schemas, or write collector data.
- Any collector change requires a concrete proposal and a separate explicit second confirmation from the user.

### Research -> Analysis
- Consume existing analysis data-access and feature contracts.
- May run comparative studies over existing features and propose new features/formula changes.
- Must not directly patch analysis code, feature formulas, interfaces, data paths, or production analysis parameters.
- Any analysis-layer change requires a concrete proposal and a separate explicit second confirmation.

### Research -> Strategies
- Read strategy registry, rules, formal parameter versions, and standard outputs.
- Backtests should call the real strategy execution interface with a pinned strategy and parameter version; do not reimplement filters/scoring in the research engine.
- Research can generate candidate parameters, score profiles, and strategy prototypes in its own namespace.
- It cannot update formal strategy parameters, enable/disable strategies, change hard filters, or publish a prototype.
- Any formal strategy-layer change requires a concrete proposal and a separate explicit second confirmation.

### Research -> Reporting / orchestration
- Research may produce its own structured artifacts for reporting/archival, but must not move report rendering into research.
- Workflow/orchestration changes require review of current workflow ownership and explicit authorization if they affect protected production workflows.
- Research jobs must not send production emails or invoke production scan workflows.

### Storage
- Use the established research output root, not repository data/, collector asset directories, or production result directories.
- Experiment artifacts must be immutable/versioned and traceable. Do not upload runtime datasets/results to GitHub as routine artifacts unless a separate explicit project rule authorizes a specific artifact class.
- Never delete, overwrite, migrate, or clean existing raw data or historical assets.

## 6. Dynamic model design principles

Maintain at least two comparable model tracks:
1. Static baseline: current formal strategy rules, scoring, and pinned formal parameters.
2. Dynamic candidate: research-generated regime-aware parameter/weight profiles.

Every dynamic rule must declare:
- allowed point-in-time input fields;
- signal/decision timestamp and data availability;
- regime classifier/version, if used;
- update cadence (per signal/day/week/etc.);
- parameter bounds and fallback;
- behavior when inputs are missing or stale;
- parameter/profile version and hash.

Dynamic parameters must be evaluated with walk-forward/out-of-sample tests. They must not use future regime labels or future outcomes to choose historical parameters. Formal strategy hard filters remain unchanged unless separately approved.

## 7. Validation standards

- Separate code/unit/interface tests from strategy profitability evidence.
- Use realistic execution constraints, transaction costs, slippage, T+1, limit constraints, suspension and liquidity assumptions.
- Use train/validation/out-of-sample partitions and preferably rolling walk-forward tests.
- Compare candidate models against the static baseline.
- Report performance by board, time period, regime, sector/concept, liquidity, and score band where data supports it.
- Run parameter perturbation and stress tests; avoid selecting a fragile single optimum.
- Explicitly label data limitations. Existing data validation reported historical 0926/1440/1530 market snapshots missing; do not assume auction or intraday context history is available until a fresh read-only readiness check confirms it.

## 8. Six-phase implementation plan

1. Foundation: current-tree/dependency inventory, research module map, dataset manifest/readiness, experiment identity and artifact lineage.
2. Historical research core: replay, event samples, forward labels, and a point-in-time backtest engine.
3. Evidence and robustness: performance metrics, breakdowns, risk, walk-forward and stress tests.
4. Model research: factor/score studies, parameter spaces, optimization and dynamic-profile comparisons.
5. Expansion: strategy laboratory, regime/sector rotation, relative-strength, and portfolio allocation studies.
6. Operations/governance: monitoring, change proposals, approval gate, reproducible research workflow and documentation.

Do not start parameter optimization before dataset versioning, point-in-time correctness, execution assumptions, experiment tracking, and out-of-sample validation are established.

## 9. Current implementation status (documentation review: 2026-12-12)

- This file remains the user-approved Research architecture/design baseline; it is not blanket authorization to implement every module or change protected production layers.
- The following Research code files were confirmed to exist on the reviewed main baseline: ashare/research/events/recommendations.py, events/outcomes.py, replay/execution.py, evaluation/performance.py, experiments/tracks.py, and monitoring/drift.py.
- File existence does not establish complete module coverage, test success, production integration, historical-data readiness, or strategy profitability. This documentation review did not run code tests.
- The target package layout in Section 4 remains a responsibility map, not a claim that every target file exists or that all phases are complete.
- Before any Research implementation task, inspect the current main tree, actual callers, tests, workflows, data readiness and storage paths. Work on an isolated branch and obtain the relevant authorization for protected-layer changes.
- Production recommendation capture, historical snapshot coverage, full execution/backtest validity, and candidate strategy efficacy must be verified from current code and evidence before being described as complete.

## 10. Non-negotiable promotion boundary

Research outputs are proposals and evidence only. They do not automatically alter Collectors, Analysis, formal Strategies, Reporting, Notifications, orchestration, production parameters, workflows, or production data. Promotion requires a scoped implementation task, validation evidence, and explicit user approval.
