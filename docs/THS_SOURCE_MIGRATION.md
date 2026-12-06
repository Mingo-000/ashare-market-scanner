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
