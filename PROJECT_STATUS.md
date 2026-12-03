# Project Status — A-share Daily Scanner and Replay

Last updated: 2026-12-03 (Beijing time)

> Detailed cross-chat decision history: [docs/PROJECT_HISTORY.md](docs/PROJECT_HISTORY.md). This file is the short live dashboard; update it after every meaningful operation. Read both files when continuing in a new chat.

## Live execution dashboard — 2026-12-03

- Current repository: Mingo-000/ashare-market-scanner.
- Default branch: main. Historical collection jobs checkout and write to test/star-60session-100pct. Always inspect both branches explicitly.
- Current main HEAD at last verification: de808f75d62d8926e6df5e194825a0d6e26e6fd7.
- Latest half-year job: Run 47006629129 — Half-Year Backfill 3/4 - Shenzhen Main Board; attempt 1 failed 100% gate; attempt 2 was rerun via failed-job rerun and is currently queued (checked 2026-12-03 09:26 Beijing). It clears and overwrites only the Shenzhen daily directory and universe file on test/star-60session-100pct. Collection step failed the 100% gate. Report: NEEDS_REVIEW, 1,420 stocks × 126 sessions, coverage 99.9296%, one API failure (sz.000856 冀东装备) causing 126 missing sessions; persisted_valid_rows=0. Only the report was committed; no validated Shenzhen daily CSV was committed. Artifact ID 15672744947. Since this run failed, ChiNext should not be auto-triggered under the current success-only chain; verify Actions to confirm.
- This is the third board's Shenzhen Main Board collection, not a separate unrelated workflow. The commit title “Allow validated Shenzhen collection launch trigger” describes the trigger fix.
- Four-board half-year range: 2026-06-01 through 2026-12-02; order star → main_sh → main_sz → chinext; each board must independently pass 100% quality gate before the next begins.
- User requirements: fixed 2026-12-02 reference universe, exclude ST, pre-listing dates use -1, real quotes from listing date onward, 100% coverage, report anomalies before remediation. Verify the actual script on the collection branch satisfies these requirements.
- Previously reported STAR and Shanghai results (608/126/76,608 and 1,634/126/205,884 respectively) remain REPORTED_NOT_REVERIFIED until confirmed against the corresponding reports, CSVs and commits.
- Immediate next step: monitor attempt 2; verify the new report, full data persistence and commit. If Shenzhen passes, the pre-agreed serial chain automatically triggers ChiNext; if it fails, ChiNext is skipped. Do not claim overwrite complete before file and commit verification.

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
