# Tencent main-board three-year backfill rerun — 2026-12-17

## Execution scope

- Date range: 2023-12-18 through 2026-12-17 (inclusive).
- Universe: Shanghai and Shenzhen main-board securities, using BaoStock point-in-time membership for each historical trading date.
- BaoStock: historical trading calendar, stock metadata, and dated membership/name snapshots only.
- Tencent: sole daily OHLCV/volume/amount source; no BaoStock market-bar fallback.
- Limit-up field: regenerate `is_limit_up` using Tencent unadjusted daily bars and the existing date-effective rules.
- Overwrite boundary: regenerate and replace existing daily snapshots dated 2026-06-01 through 2026-12-17.
- Existing snapshot backups and publication/read-back validation remain mandatory.

## Runtime change

Historical BaoStock `query_all_stock(day=...)` calls now run sequentially through one authenticated BaoStock session. The previous five-process approach intermittently failed in production with `RuntimeError: 用户未登录` and logout errors. The single-session path preserves exact per-date membership, names (including ST names), suspension exclusions, and minimum-universe checks. The production job timeout is extended to 360 minutes to accommodate the slower, stable query path.

## Execution authorization

This commit intentionally carries the workflow marker `[run-main-board-3y-backfill]` to start the production rerun after the single-session fix is merged. A successful workflow must report PASS, zero fetch/persistence errors, and complete date/board coverage before the rerun is considered complete.


## Trigger

Production rerun trigger commit: `[run-main-board-3y-backfill]`.
