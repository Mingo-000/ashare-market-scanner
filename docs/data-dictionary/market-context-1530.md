# 15:30 Market Context Data Dictionary

## Scope and source

One global market-context job collects Tonghuashun (10jqka) industry and concept board taxonomy, daily board-index bars, and current constituent snapshots. It does not collect stock daily bars, broad-market index quotes, or sector capital-flow estimates.

Snapshot versions are `0926`, `1440`, and `1530`. Board-index bars are persisted separately for each version. The taxonomy master and current constituent snapshot are shared once per trading day across all three versions.

## 1. Sector daily bars

Path: `market_context/ths_sectors/daily/YYYY-MM-DD_1530.csv`

| Column | Meaning |
|---|---|
| trade_date | Trading date |
| source | `ths` |
| sector_type | `industry` or `concept` |
| sector_code | THS board code |
| sector_name | THS board name |
| open / close / high / low | THS board-index OHLC |
| volume | THS board-index trading volume |
| amount | THS board-index trading amount |
| amplitude_pct | Calculated as (high-low)/previous close × 100 |
| change_pct | Calculated from consecutive THS closes |
| change_amount | Calculated as close minus previous close |
| turnover_rate | Null; not supplied by the THS index endpoint used |
| source_timestamp | Null; endpoint does not expose a source timestamp |
| collected_at | Collector timestamp (Beijing timezone) |
| snapshot_version | Snapshot label, e.g. `1530` |

The first available bar in a requested range has no previous-close comparison; its derived change fields remain null rather than being fabricated.

## 2. Current sector constituents

Path: `market_context/ths_sectors/members/current_YYYY-MM-DD.csv`

Columns: `snapshot_date,source,sector_type,sector_code,sector_name,stock_code,market,stock_name,historical_membership,collected_at,snapshot_version`.

`source` is `ths_current_snapshot`; `historical_membership` is always false. This is a current membership snapshot only and must never be backfilled into earlier dates. It is fetched once per trading day and reused by the 0926/1440/1530 analysis snapshots.

## 3. Sector master snapshot

Path: `market_context/ths_sectors/sector_master_snapshot_YYYY-MM-DD.csv`

Columns: `source,sector_type,sector_code,sector_name,first_seen_at,last_seen_at,snapshot_date,snapshot_version`.

## 4. Explicitly not collected

- Sector capital-flow estimates
- Broad-market index OHLCV
- Tick-by-tick trades or order-book depth
- Historical constituent membership before snapshots are retained
- Stock daily bars (handled by the four independent board daily-bar jobs)

## 5. Data limitations

THS board codes and taxonomy are source-specific and must not be assumed equivalent to Eastmoney BK codes. The THS index endpoint provides OHLCV but not a reliable turnover-rate or source publication timestamp; those fields remain null. Current constituent snapshots are not historical membership records.
