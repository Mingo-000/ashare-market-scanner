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

Historical BaoStock `query_all_stock(day=...)` calls are now distributed over up to five isolated sessions. This uses the existing host-wide five-connection semaphore and preserves per-date membership, ST names, suspension exclusions, and minimum-universe checks. The previous serial implementation did not finish within the 180-minute workflow limit.

## Execution authorization

This commit intentionally carries the workflow marker `[run-main-board-3y-backfill]` to start the production rerun after the implementation change has been merged and validated. A successful workflow must report PASS, zero fetch/persistence errors, and complete date/board coverage before the rerun is considered complete.
