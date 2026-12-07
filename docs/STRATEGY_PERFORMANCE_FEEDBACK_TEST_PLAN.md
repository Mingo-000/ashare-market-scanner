# Strategy Performance & Feedback — Verification Plan

- Status: **TESTS ADDED; EXECUTION BLOCKED** — the GitHub connector available in this session has no workflow-dispatch action. No test result is claimed. The existing validation workflow remains manual-only.
- Scope: Research-owned code only.
- Canonical code branch: \`main\`.
- Test environment when later authorized: isolated temporary workspace; no production data writes, no formal notifications, no production workflow.
- This plan is a verification checklist. The only completed Runner result so far is Run #44 against earlier code SHA `ada93eb4dd3a26bc2b7934ada7033418ce60f927`; it is not validation of the current HEAD.

## 1. Recommendation event contract

| ID | Test | Expected result |
|---|---|---|
| EVT-01 | Build identical snapshot twice from identical inputs | Same event ID and strategy/parameter/score hashes; snapshot hash includes capture timestamp |
| EVT-02 | Omit each required identity field in turn | Validation error; no snapshot written |
| EVT-03 | Adapt a valid \`strategy_result_v1\` candidate | Correct code/date/strategy/parameter/score fields captured |
| EVT-04 | Adapt rejected/non-candidate Strategy result | Rejected; not counted as recommendation |
| EVT-05 | Unsupported result contract | Fail closed |
| EVT-06 | Append the same event ID twice | Second write fails; first record unchanged |
| EVT-07 | Concurrent duplicate writes | Exactly one exclusive create succeeds |
| EVT-08 | Missing price/context/lineage fields | Explicit null/UNKNOWN state; no invented values |
| EVT-09 | Historical reconstruction flag | Persisted as reconstructed/proxy, never formal capture |
| EVT-10 | Tamper with event identity or snapshot body before persistence | Hash validation rejects the snapshot |
| EVT-11 | Strategy-reported parameter hash differs from caller-supplied effective parameters | Both hashes and an explicit MISMATCH state are retained |
| EVT-12 | Capture decision timestamp, decision price, rank and top-N metadata | Supplied values are preserved without inferred substitutions |

## 2. Outcome tracking, price path and maturity

| ID | Test | Expected result |
|---|---|---|
| OUT-01 | 1/3/5/10-session exact-date outcomes | Correct date-indexed closes |
| OUT-02 | Missing bar inside a horizon | DATA_BLOCKED; later bars are not shifted backward |
| OUT-03 | Horizon extends beyond available calendar | IN_PROGRESS, not a loss |
| OUT-04 | Missing/invalid signal-day bar | DATA_BLOCKED with reason |
| OUT-05 | High/low path calculation | MFE and MAE computed from signal close, separately from close return |
| OUT-06 | Invalid OHLC/zero/NaN/infinite prices | DATA_BLOCKED |
| OUT-07 | Suspended, delisted, corporate-action or special-outcome records | Explicit special/unavailable status; no silent deletion |
| OUT-08 | Repeated recommendation for same stock | Each event retained with unique identity |
| OUT-09 | Maturity denominator audit | Matured, in-progress, blocked and special counts reconcile |
| OUT-10 | Intraday event has a frozen decision price different from daily close | Return/MFE/MAE use the frozen decision price; fallback is explicitly labelled |
| OUT-11 | Duplicate, unsorted or malformed trading calendar | Input is rejected before any outcome is calculated |

## 3. Execution and exit policy

| ID | Test | Expected result |
|---|---|---|
| EXE-01 | T+1 same-day sell | NO_FILL |
| EXE-02 | One-price limit-up BUY / limit-down SELL | NO_FILL |
| EXE-03 | Zero volume / invalid / suspended bar | NO_FILL with reason |
| EXE-04 | Participation cap | Correct partial fill and unfilled quantity |
| EXE-05 | Cost calculation | Slippage, commission, transfer fee and stamp duty applied by side |
| EXE-06 | Stop loss only / target only | Correct exit rule and proxy price |
| EXE-07 | Same daily bar touches stop and target | STOP_FIRST conservative result or AMBIGUOUS; never favorable-first |
| EXE-08 | Trailing stop update | High-water mark and stop level are chronological |
| EXE-09 | T+1 exit restriction in exit simulation | Entry-day exit is prohibited |
| EXE-10 | Gap-through stop/target, price-limit queue, suspension and corporate action | Known limitations surfaced; no false claim of verified fill |
| EXE-11 | Exit-policy version change | Different immutable policy identity/hash in experiment metadata |
| EXE-12 | Exit horizon has only entry-day or partial future bars | IN_PROGRESS; never a premature TIME_EXIT |
| EXE-13 | Stop gap-through and invalid moving-average input | Conservative opening-price proxy or DATA_BLOCKED |

## 4. Evaluation and statistical integrity

| ID | Test | Expected result |
|---|---|---|
| EVA-01 | Win rate and denominator | Only matured valid observations enter metric denominator |
| EVA-02 | Empty sample / all wins / all losses | Null/finite values handled consistently; no divide-by-zero |
| EVA-03 | Mean, median, payoff, profit factor, expected value | Match hand-calculated fixtures |
| EVA-04 | Compound sequence and drawdown | Clearly labelled event sequence, never portfolio NAV |
| EVA-05 | Volatility, tails, consecutive wins/losses | Match deterministic fixtures |
| EVA-06 | Signal-event vs independent-opportunity view | Kept separate; repeated signals not counted as independent events |
| EVA-07 | Calendar gap grouping edge cases | Grouping rule applied consistently and documented as a proxy |
| EVA-08 | Bootstrap interval | Deterministic under fixed seed; IID limitation reported |
| EVA-09 | Per-horizon maturity | Each 1/3/5/10-day evaluation uses its own maturity field |
| EVA-10 | Execution statistics | Fill, partial-fill, no-fill and holding-period denominators reconcile |

## 5. Attribution, benchmark and candidate/shadow comparison

| ID | Test | Expected result |
|---|---|---|
| ATT-01 | Board/regime/industry/concept/liquidity/signal/score groups | Missing dimension shown explicitly, not silently dropped |
| ATT-02 | Market benchmark matched dates | Only matched observations compared; missing count reported |
| ATT-03 | Point-in-time sector benchmark | Invalid/current-only membership cannot be represented as historical truth |
| ATT-04 | Candidate vs Formal paired dates and universe | Only exact common keys form paired comparison |
| ATT-05 | Duplicate event key in either track | Fail closed |
| ATT-06 | Candidate-only/formal-only events | Counted separately; not mistaken for paired performance |
| ATT-07 | Failure attribution | Descriptive associations only; no unsupported causal labels |
| ATT-08 | Formal/Candidate paired key exists but either horizon is immature | Pair excluded and counted as unmatured, not compared |

## 6. Monitoring, cadence and governance

| ID | Test | Expected result |
|---|---|---|
| GOV-01 | Empty or undersized drift windows | INSUFFICIENT_DATA; no automatic action |
| GOV-02 | Drift beyond tolerance | Alert evidence only; production parameters unchanged |
| GOV-03 | Weekly/monthly/quarterly cadence | Correct Beijing-date due flags; no scheduler/job launched |
| GOV-04 | Candidate under 20 trading days or 100 valid events | CONTINUE_OBSERVATION |
| GOV-05 | Missing effective sample size/regime coverage | Process gate remains closed |
| GOV-06 | Missing promotion evidence | BLOCKED with exact missing keys |
| GOV-07 | Evidence complete but no human approval | Not READY_FOR_HUMAN_REVIEW |
| GOV-08 | Evidence complete and explicit review approval recorded | At most READY_FOR_HUMAN_REVIEW |
| GOV-09 | Any proposal path | No Strategy parameter/config write, no activation |
| GOV-10 | Write-once experiment/artifact/proposal records | Duplicate IDs cannot overwrite existing records |
| GOV-11 | Ordinary trading day vs exchange week/month/quarter-end | Due flags fire only on explicit exchange-calendar period-end inputs |

## 7. Integration, isolation and regression

| ID | Test | Expected result |
|---|---|---|
| INT-01 | Formal Strategy API adapter contract | Research calls \`execute_strategy\`; no duplicated production filter implementation |
| INT-02 | Daily-close / 14:40 / auction caller mapping | Correct strategy, board, date, decision time and recommendation type |
| INT-03 | Production snapshot capture hook | Only after separately authorized orchestration integration; otherwise marked NOT WIRED |
| INT-04 | Data access | Source CSVs opened read-only; hashes unchanged |
| INT-05 | Storage isolation | Only \`research_root\` experiment/event paths written |
| INT-06 | Notifications and workflow isolation | No production email, scan, collection or scheduled workflow triggered |
| INT-07 | Reproducibility | Code SHA, dataset manifest, strategy/parameter/score/exit versions and hashes retained |
| INT-08 | Existing Research regression suite | V2/V3 and current 12-module contracts unchanged |
| INT-09 | Whole-repository compile blocker | Existing Reporting syntax issue is not bypassed or described as full-suite success |
| INT-10 | No tests executed during this implementation | Verify no test workflow/Run was triggered by this change |

## 8. Known limitations that tests must not conceal

1. Daily OHLC does not establish intraday event order or real queue fills. Daily execution/exit prices remain proxies.
2. Historical corporate-action adjustment and delisting/suspension semantics require validation against the actual normalized Analysis data contract.
3. Point-in-time industry/concept membership and matched benchmark data are not proven complete; affected attribution must remain blocked or marked unavailable.
4. Historical formal recommendation snapshots are not proven to exist. Backfilled candidates cannot be called actual recommendations.
5. The Research adapter now understands the current \`strategy_result_v1\` envelope, but automatic capture is not wired into production callers. Current call sites include \`ashare/orchestration/daily_close_task.py\`, \`ashare/orchestration/afternoon_1440_task.py\`, and \`ashare/orchestration/auction_analysis_task.py\`. Wiring those callers crosses the orchestration/production boundary and requires separate explicit authorization.
6. No dedicated research tracking workflow is created. Cadence logic is a pure planner only until Phases 1–5 are validated and workflow authorization is separately granted.
7. The current promotion gate reports review readiness only; it is not a deployment mechanism.

## 9. Test execution order after authorization

1. Run `tests/unit/test_strategy_performance_feedback.py` and static compile/import on the Tencent self-hosted Runner.
2. Run the complete `python -m compileall -q ashare tests` and `python -m unittest discover -s tests -p 'test*.py' -v` suite; retain the full logs and Run ID.
3. Existing Research regression tests in an isolated environment.
4. Read-only smoke test against a tiny, explicitly selected persisted-data sample; no long replay.
5. Validate event capture against actual production output in shadow/read-only mode after caller integration is approved.
6. Small historical outcome sample and coverage audit.
7. Execution/exit edge-case fixtures.
8. Full historical replay, candidate optimization, and scheduled tracking only after separate scope, data readiness and resource approval.


## 10. Observed Runner result and current retest requirement

### Run #44 — historical evidence, not current-HEAD sign-off

- Run: [47760688278](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47760688278)
- Code SHA: \`ada93eb4dd3a26bc2b7934ada7033418ce60f927\`
- Bootstrap / exact SHA preparation: PASS.
- Offline dependency installation: PASS.
- Legacy workflow branch-reference audit: PASS.
- \`python -m compileall -q ashare tests\`: PASS.
- Full unittest discovery: **282 tests; 2 failures and 15 errors**.
- All 12 tests in \`tests/unit/test_strategy_performance_feedback.py\` passed on that SHA.
- Existing Research foundation tests also passed on that SHA.
- The observed suite failures/errors were in pre-existing Collector, Reporting, Auction-pool/notification and test-module import areas; none of the Research feedback tests failed. These failures still prevent a whole-repository green result and must not be hidden.

### Changes after Run #44

The following correctness fixes and additional fixtures were committed after the Run #44 SHA, so they remain unverified by Runner:
- Snapshot persistence now validates event identity and content hashes.
- Decision-time price is used as the outcome reference when present; close-price fallback is explicitly labelled.
- Trading calendars and horizons are validated.
- Exit simulation no longer reports a premature time exit when the required holding horizon is incomplete; it handles suspended/delisted/corporate-action bars explicitly.
- Daily fill simulation blocks suspended, delisted and corporate-action bars.
- Cadence now requires exchange-calendar week/month/quarter-end flags rather than treating every day as a monthly due date.
- Formal/Candidate paired comparison excludes immature or non-finite returns.
- Tests were extended for the above behaviors.

**Required next action:** trigger the manual-only Main Offline Full-System Validation workflow against the latest \`main\` HEAD and retain its new Run ID and logs. Do not start production workflows, long historical replay or optimization as part of this validation.


## 11. Main full-suite retest after interface-alignment fix (2026-12-07)

- Run #45: [47762525221](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47762525221), executed on `main` at SHA `494129394fefc2d25639e174ac5ef1307df8f4f6`.
- Bootstrap, legacy-branch audit and compileall passed. Full unittest discovery ran 288 tests: 287 passed and one errored.
- The sole error was `tests/unit/test_afternoon_1440_reporting.py::test_missing_secrets_does_not_attempt_smtp`, which called the obsolete three-argument notification API. The current Notifications contract is `send_email(draft)`; report rendering and draft construction belong to Reporting.
- Fixed the test to call `build_email_draft(report, paths, self.out)` and pass the resulting draft to `send_email(draft)`. It still asserts that missing SMTP secrets prevent any call to `send_mime_message`.
- Fix commit: `47d6e0eba148200fcc61a0ca9283b12f9e6bd7f8`, on `main`.
- **Status: FIX COMMITTED, RUNNER VERIFICATION PENDING.** Do not mark the complete suite green until the Main Offline Full-System Validation workflow passes on a commit containing this fix.


## 12. Main full-suite retest — chart identity defect (2026-12-07)

- Run #46: [47763288891](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47763288891), tested SHA `96401e9085d3075d2fc9b30f6c377f419fe4498b`.
- Bootstrap, dependency installation, main-only audit, compileall and cleanup passed. Full unittest: 289 tests, 288 passed, one error.
- The only error was `test_candidate_chart_uses_persisted_daily_history_and_excludes_future_bars`: Reporting's chart title read `code` and `name` from the recommendation record, although these identity fields are supplied by the stock object.
- Corrected `ashare/reporting/afternoon_1440.py` to use `stock["code"]` and `stock["name"]` in the title; chart data, date filtering, moving averages and recommendation shape are unchanged.
- Production fix commit: `1050441ce6edfd9cf4cde1410ff410f8e80873f2` on main.
- **Status: FIX COMMITTED; CURRENT-HEAD RUNNER VERIFICATION PENDING.**

## 11. Phase 1 event-contract additions (2026-12-08)

| ID | Test | Expected result |
|---|---|---|
| EVT-01 | Snapshot with date-only identity | Explicit `DATE_LEVEL_ONLY` quality; no false intraday precision |
| EVT-02 | Distinct signal timestamps for same stock/session/strategy | Different event IDs but same opportunity-series ID |
| EVT-03 | Auction source signal date differs from decision date | Preserve payload signal date and Strategy trade date separately |
| EVT-04 | Decision price absent or invalid | Mark price missing; never infer from close |
| EVT-05 | Missing point-in-time context or lineage | Explicit missing-field lists; do not fabricate values |
| EVT-06 | Snapshot tampering and duplicate persistence | Content hash validation and exclusive write-once persistence remain enforced |
| EVT-07 | Legacy snapshot identity | Integrity validation remains compatible with pre-extension identity fields |

Current code adds unit coverage for EVT-01, EVT-02, EVT-03, EVT-04, EVT-05 and EVT-07. EVT-04 verifies zero/non-positive decision prices are stored as missing rather than usable references. EVT-06 retains the existing tamper/duplicate test. EVT-07 reconstructs a pre-extension identity and verifies write-once persistence still accepts its valid legacy hash. All newly changed tests remain pending a Runner execution on the exact latest main SHA.
