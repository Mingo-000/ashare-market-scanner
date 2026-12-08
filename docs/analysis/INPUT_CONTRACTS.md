# Analysis and strategy input contracts

This document is the interface reference for the analysis-layer refactor. Collection remains frozen and owns all external acquisition and persistence. Analysis reads persisted data and computes features; strategy modules apply eligibility rules, A/B classification, scoring and buy/skip decisions.

## Shared metadata

Every task-specific input carries `DataVersion`:

- `trade_date`: Beijing trading date to which the input belongs.
- `decision_time`: optional collection-provided provenance; analysis and strategy code must not define or enforce a clock time.
- `snapshot_version`: opaque collection-provided identifier used only to locate and audit the exact persisted input; downstream layers must not maintain time allowlists or require a specific clock version.
- `source`: human-readable provenance.
- `completeness_status`: `AVAILABLE`, `PARTIAL`, or `MISSING`.
- `missing_sources` / `manifest_id`: explicit missing-source and version evidence when available.

Collection alone defines the acquisition cutoff and persists it with the input. Downstream analysis, strategy, scoring, reporting and archive layers consume the exact collection manifest and its provenance without hard-coded time branches or time-based input rejection. Data integrity and point-in-time visibility remain mandatory.

## Task-specific contracts

| Contract | Decision cutoff | Inputs | Analysis output | Strategy output |
|---|---|---|---|---|
| `Intraday1440Input` | Collection manifest defines cutoff | One stock, persisted intraday 5-minute bars through the collection cutoff, completed daily bars strictly before trade date | Session OHLC/volume through the supplied cutoff, normalized volume, previous-day comparisons, temporary MA5/MA10/MA25 and MA5 deviation, candle geometry, prior 25 completed bars; no chart or report artifacts | Base filters, A/B tags, limit-up annotation, candidate flag, failure reason and ranking score |
| `DailyCloseInput` | Collection manifest / target-date daily data | One stock, persisted daily bars through the target trading date | Target-day OHLCV, prior close, volume ratios, MA5/deviation, candle geometry, prior five completed bars | Main-board close-limit-up eligibility, A/B intersection, limit-up-only pool status |
| `AuctionInput` | Collection manifest / source-row provenance | Standardized auction final-result rows, frozen prior-session limit-up pool, prior-session A/B-and-limit-up subset, optional prior daily history by code | Auction price/volume features, prior up to 60 sessions of OHLCV features, MA5/10/20/25/60, 5/10/20-session returns, 20/60-session range position, stock stage facts, collection-provided market summary, per-stock industry/concept membership and strength, explicit rejected-history reasons | Independent ordinary-limit-up and prior-A/B auction strategy states; shared auction-change gate |
| `HistoricalReplayInput` | Each historical decision date | Only daily history observable on that date; evaluation horizons are separate | Date-bounded features and data completeness | Historical strategy classification; future bars are labels/evaluation only, never inputs |

### Strategy-specific boundaries

**Intraday:** `analysis.afternoon_1440.extract_intraday_features` does not apply base filters or A/B rules. `strategies.afternoon_1440.evaluate_intraday_strategy` owns those rules and score. The collection manifest supplies the cutoff; no downstream module assumes 14:40 or another fixed clock. Chart generation uses persisted daily history plus the collected partial-session candle; it does not make a second daily-chart network request.

**15:30:** `analysis.daily_close.analyze_daily_close` only builds daily features. `strategies.daily_close.evaluate_daily_close` owns ST/delisting exclusion, main-board scope, closing-limit-up qualification, base filters and A/B intersection.

**Auction:** `analysis.auction.build_prior_day_metrics` / `analyze_auction_input` calculate prior-session features. `strategies.auction.evaluate_auction_input` joins standardized 09:26 source rows to the frozen prior pool and the A/B subset. The current strategy implementation intentionally does not invent strategy-specific buy/risk rules or scores: those remain `PENDING_RULES` / `NOT_CONFIGURED` until confirmed from an authoritative implementation.

**Market context:** `analysis.data_access.market_snapshots.resolve_market_context_files` resolves the exact requested date and opaque collection-provided version. It does not maintain a fixed version allowlist or silently fall back to another version/date. Weekly membership uses the latest complete manifest-backed snapshot. Previous-volume comparison uses the latest earlier date from the same collection version only.

**Research:** daily replay and optimization now load their source rows through `analysis.data_access.daily_bars`. Their outputs are written through `research_root()` to the cloud research area. The two obsolete replay programs `replay_hybrid_55day.py` and `replay_four_boards_historical.py` are retired and are not part of this interface.

## Output rules

- Analysis output describes measured data and feature status; it does not silently convert missing data into strategy failure.
- Strategy output distinguishes data-not-evaluated, strategy-rejected, qualified candidate, and unconfigured rules.
- Market-context fields are enrichment/context only unless a strategy explicitly declares them as an input.
- Historical evaluation targets at horizons 1/2/3/5 (or other explicit horizons) must be kept separate from the features visible at the signal date.


## daily_v3 layer separation (2026-12-07)

- `ashare/analysis/daily_v3.py` owns historical signal-date market/board context, stock price/volume features, and A/B tags. It must use only rows available on the signal date.
- `ashare/research/backtest/daily_v3.py` owns limit-up next-open execution proxies and forward return labels (1/2/3/5 sessions). These labels are never imported into analysis features.
- `ashare/research/optimization/daily_v3.py` owns parameter-space generation, profile scoring, candidate ranking, train/OOS selection and optimization reports. It consumes analysis features after backtest labels have been attached.
- The optimizer's `build_context` and `build_events` remain thin compatibility adapters only. No forward price, trade path or future-return label is computed by the analysis module.


### daily_v3 analysis / backtest / optimization split

- `analysis.daily_v3.build_market_context` computes board/market cross-sectional context from signal-date-visible daily rows.
- `analysis.daily_v3.build_daily_features` computes signal-date stock price/volume features and obtains the shared A/B tags from `analysis.patterns`. The analysis output contains no future price, entry path or forward-return label.
- `analysis.patterns` is the canonical pure A/B feature-identification implementation. `strategies.patterns` remains a compatibility re-export for existing strategy callers.
- `research.backtest.daily_v3.attach_forward_labels` adds future 1/2/3/5-session return labels and limit-up next-open execution proxies.
- `research.optimization.daily_v3` only orchestrates parameter pools, profile scoring, ranking and train/OOS search over the analysis features after backtest labels are attached.


### Auction percentage interpretation (supersedes any fixed 3% gate)
Auction percentage change is a continuous feature, not a hard strategy gate. There is no fixed maximum. Research bands are: below previous close (low open), flat open, 2%–5%, 5%–7%, 7%–9%, and 9%+. These are observation buckets only, not eligibility or buy thresholds. Interpret them with auction volume/value, 09:15–09:20 and 09:20–09:25 price path, prior-day turnover/volume context, market breadth, industry/concept 1D/5D strength and volume/value changes, leading stocks, stock relative strength, prior-day reversal evidence, and the stock's stage/leader position. Keep pre-09:26 facts separate from intraday facts and prevent look-ahead leakage.


## Production orchestration and persisted-file interfaces (2026-12-07)

### 09:26 auction chain

1. The 15:30 collection workflow completes the four-board daily-bar jobs, then invokes `--task auction-pool`. The existing `collectors.preparation.auction_pool.build_prior_limit_up_pool_snapshot` writes the immutable prior-session main-board limit-up pool to:
   - `data/auction_daily/<signal_date>_pool.csv`
2. The 09:26 collection entry remains `ashare/orchestration/auction_task.py` / `--task auction`. It writes the standardized collector output to:
   - `data/auction_daily/<trade_date>_final.csv`
   - raw minute rows to `data/auction_daily/<trade_date>.csv`
3. The independent analysis entry is `ashare/orchestration/auction_analysis_task.py` / `--task auction-analysis`. It reads the exact trade-date final file, the matching prior-session pool, the exact signal-date `close_candidates.csv` from the 15:30 analysis result, and prior daily bars through the signal date. It then calls `analysis.auction.analyze_auction_input` followed by `strategies.auction.evaluate_auction_input`.
4. It writes:
   - `runtime/results/auction-analysis/<run_id>/auction_analysis.json` (full analysis, strategy-input status and data-integrity details)
   - `runtime/results/auction-analysis/<run_id>/auction_analysis.csv` (one row per analyzed stock; nested fields omitted)
   - `runtime/results/auction-analysis/<run_id>/manifest.json` (source file references, run date and completeness status)
5. Completeness values are `AVAILABLE`, `PARTIAL`, or `MISSING`. They reflect missing required files, per-stock final-result coverage, incomplete 09:26 rows, missing prior daily history and market-context status. An empty frozen pool is a valid zero-stock day; it does not require a non-empty final-result CSV. A message-only empty-candidate CSV marker is not treated as a stock record.
6. The analysis entry never calls collectors, sends email, makes a buy decision, runs a backtest, or applies a fixed auction-change threshold. Partial collector/context status is preserved so the analysis task can still write its diagnostic result.

### 14:40 reporting boundary and execution

- `ashare/orchestration/afternoon_1440_task.py` owns collection/analysis/strategy/report orchestration and the 4-board task lifecycle; it does not import matplotlib or render charts.
- Four board scans execute concurrently (4 board workers × 3 collector workers = the previous maximum of 12 concurrent collector requests). Candidate chart generation is serialized in the main thread to avoid concurrent matplotlib use.
- `ashare/reporting/afternoon_1440.py` owns the three-month daily chart, MA overlays, CSV and report-file generation. Outputs are under `runtime/results/four-board-afternoon-scan/<run_id>/`, with charts under `charts/`.
- The workflow is scheduled at 14:46 Beijing time so the 14:40–14:45 five-minute bar has closed before collection begins.

### 15:30 close analysis

- `four-board-daily-close.yml` remains the collection workflow and freezes the prior-session auction pool only after all four daily-board jobs complete.
- `four-board-daily-close-analysis.yml` is the separate analysis/report workflow. It invokes `--task daily-close-analysis` and writes the close report and `close_candidates.csv` under `runtime/results/four-board-daily-close/<run_id>/`.
- The 09:26 analysis locates the A/B candidate file by exact `trade_date == signal_date`; it does not use a stale file from another session.

### Research evaluation

- `ashare/research/evaluation/daily_v3.py` consumes forward labels from the backtest layer and reports descriptive 1/2/3/5-session distributions and caller-selected factual groupings. Event-sequence compounding/drawdown are explicitly descriptive and are not a portfolio simulation.
