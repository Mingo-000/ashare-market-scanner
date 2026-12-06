# 15:30 Market Context Data Dictionary

## Scope and source

Market-context collection is split into two independent datasets: daily Tonghuashun (10jqka) industry/concept index snapshots, and a separate weekly current-constituent snapshot. Daily index jobs never fetch constituents. The weekly constituent job runs before the daily 15:30 market-context job and refreshes only when no complete snapshot exists for the current ISO week. It does not collect stock daily bars, broad-market index quotes, or sector capital-flow estimates.

Snapshot versions are `0926`, `1440`, and `1530`. Board-index bars are persisted separately for each version. The taxonomy master is cached per collection date. The latest successful weekly constituent snapshot is shared across 09:26, 14:40, and 15:30; these intraday jobs never refresh constituent data.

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

Path: `market_context/ths_sectors/members/weekly_YYYY-Www.csv` (ISO year/week)

Columns: `snapshot_date,source,sector_type,sector_code,sector_name,stock_code,market,stock_name,historical_membership,collected_at,snapshot_version`.

`source` is `ths_current_snapshot`; `historical_membership` is always false. This is a current membership snapshot only and must never be backfilled into earlier dates. It is fetched at most once per ISO week by a dedicated collection task. The snapshot is reused by all 0926/1440/1530 index snapshots until the next successful weekly refresh. If a weekly refresh fails, the previous complete snapshot remains in use; an incomplete snapshot is never published as current.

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
