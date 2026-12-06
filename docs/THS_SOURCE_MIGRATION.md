# Market-context source migration: Eastmoney → Tonghuashun

Date: 2026-12-06 (Beijing time)

## Decision

The user explicitly approved switching the global industry/concept market-context collector to Tonghuashun after two consecutive Eastmoney connection failures. The second 1+4 run (Run 47592267378, attempt 2) completed with market-context failed and all four independent daily-board jobs successful. The market-context log shows the runner proxy connection to `push2.eastmoney.com` was closed before the first industry list response.

Implementation commits on `refactor/ashare-business-system`: `482d388dca8ded0f24262273d9a472519f1b1551` and follow-up `46f37bc67c1d4d790b6a93361a1043f8c781b180`.

## Implemented design

- THS taxonomy lists: AKShare `stock_board_industry_name_ths` and `stock_board_concept_name_ths`.
- THS board daily bars: AKShare `stock_board_industry_index_ths` and `stock_board_concept_index_ths`.
- Current members: THS board detail pages, using the THS `v` cookie challenge and page tables. These are dated current snapshots only, never historical membership.
- Data root: `market_context/ths_sectors/`; the former `eastmoney_sectors/` files are not deleted, renamed, or overwritten.
- No sector capital-flow collection.
- Existing analysis contract is retained: `trade_date,source,sector_type,sector_code,sector_name,OHLCV,amplitude_pct,change_pct,change_amount,turnover_rate,source_timestamp,collected_at,snapshot_version`. THS does not provide turnover rate or source timestamp through this index endpoint; both remain null. Change/amplitude fields are derived from consecutive THS close/index values and clearly labeled.
- The historical-backfill orchestrator also uses the THS collector; the old root `collect_market_context_history.py` is now a compatibility wrapper and no longer contains an Eastmoney implementation.
- Four daily-board jobs and 1+4 orchestration are unchanged.

## Known limitations / release gate

- THS codes are not interchangeable with Eastmoney BK codes; downstream links must use the same THS taxonomy snapshot.
- Current member pages do not establish historical membership.
- This is code implementation, not a verified live THS collection. The first live 1+4 execution after migration must establish endpoint availability, row coverage, and actual CSV schemas before marking the source migration verified.


## Cleanup of retired Eastmoney code

On 2026-12-06, the development branch removed the obsolete Eastmoney source-audit workflow, its diagnostic implementation and root CLI, the old STAR Eastmoney endpoint-comparison script, and the dedicated audit unit test. The failed Eastmoney connection evidence remains documented. Historical Git objects, old Eastmoney data directories, archived output/report files, and the permanent data branch are intentionally preserved.

## Live THS test status

A real 1+4 execution against THS has not yet been dispatched from the latest source commit. The available GitHub integration can read workflow runs and commit repository changes but does not expose the Actions workflow-dispatch write operation. Re-running the prior failed run would execute its old commit SHA and is not a valid test of the THS implementation. Do not mark migration accepted until a new-SHA run executes on the Tencent Cloud Runner.

The PR validation run triggered by cleanup commit `72a18220d939feda97a2a0bff79b90ab1bba6253` (run `47599257903`) failed during repository-wide compilation at the pre-existing indentation error in `replay_hybrid_55day.py:100`; storage contract tests were skipped. The failing file was not modified by the source cleanup. This is a repository validation blocker, not evidence that the THS endpoint failed.


## Daily taxonomy and membership reuse optimization (2026-12-06)

- The dated sector master is shared as `sector_master_snapshot_YYYY-MM-DD.csv`; after the first successful fetch, later intraday snapshots reuse it instead of requesting industry/concept lists again.
- Current members are shared as `members/current_YYYY-MM-DD.csv`. The first intraday snapshot fetches memberships; subsequent snapshots reuse existing sector rows and fetch only sectors not yet represented.
- Index daily bars remain separate by snapshot version (`0926`, `1440`, `1530`) so each analysis point retains its own board-index values.
- The analysis reader now combines the shared daily taxonomy/member files with the selected version's daily index file. Current membership remains explicitly non-historical.
- Offline tests cover first-snapshot fetch and second-snapshot reuse. Live THS timing and coverage still require a new-SHA Tencent Cloud Runner execution; this code change alone is not live verification.
