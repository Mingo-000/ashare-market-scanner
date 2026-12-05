# 15:30 Market Context Data Dictionary

## Scope

The market-context collector is one global job, not four board-specific jobs. It collects Eastmoney industry and concept sectors across the market. It does not collect stock daily bars or index quotes.

Snapshot versions are `0926`, `1440`, and `1530`. Each version is persisted separately. This document describes the 15:30 snapshot; the same schema is used for the other named snapshots.

## 1. Sector daily bars

Path: `market_context/eastmoney_sectors/daily/YYYY-MM-DD_1530.csv`

| Column | Meaning |
|---|---|
| trade_date | Trading date |
| source | Source identifier (`eastmoney`) |
| sector_type | `industry` or `concept` |
| sector_code | Eastmoney sector code |
| sector_name | Sector display name |
| open | Sector open level |
| close | Sector close level |
| high | Sector high level |
| low | Sector low level |
| volume | Sector trading volume as returned by source |
| amount | Sector trading amount as returned by source |
| amplitude_pct | Amplitude percentage |
| change_pct | Change percentage |
| change_amount | Change amount |
| turnover_rate | Turnover rate |
| source_timestamp | Source timestamp; currently null/not populated by this endpoint |
| collected_at | Collector timestamp (Beijing timezone) |
| snapshot_version | Snapshot label, e.g. `1530` |

## 2. Sector capital flow

Path: `market_context/eastmoney_sectors/capital_flow/YYYY-MM-DD_1530.csv`

| Column | Meaning |
|---|---|
| trade_date | Trading date |
| source | `eastmoney_vendor_calculated` |
| sector_type | `industry` or `concept` |
| sector_code | Eastmoney sector code |
| sector_name | Sector display name |
| main_net_inflow | Vendor-calculated main-order net inflow |
| small_net_inflow | Vendor-calculated small-order net inflow |
| medium_net_inflow | Vendor-calculated medium-order net inflow |
| large_net_inflow | Vendor-calculated large-order net inflow |
| super_large_net_inflow | Vendor-calculated super-large-order net inflow |
| main_net_inflow_pct | Main net inflow percentage |
| flow_methodology | Methodology note |
| collected_at | Collector timestamp |
| snapshot_version | Snapshot label |

**Caveat:** these are Eastmoney order-size-classified estimates, not exchange-confirmed institutional flows or verified beneficial ownership.

## 3. Current sector constituents

Path: `market_context/eastmoney_sectors/members/current_YYYY-MM-DD_1530.csv`

| Column | Meaning |
|---|---|
| snapshot_date | Date of the current constituent snapshot |
| source | `eastmoney_current_snapshot` |
| sector_type | `industry` or `concept` |
| sector_code | Eastmoney sector code |
| sector_name | Sector display name |
| stock_code | Constituent stock code |
| market | Market identifier returned by source |
| stock_name | Stock name |
| historical_membership | Always false for this current-snapshot endpoint |
| collected_at | Collector timestamp |
| snapshot_version | Snapshot label |

**Caveat:** this is current membership only. It must not be treated as historical membership or backfilled into earlier dates.

## 4. Sector master snapshot

Path: `market_context/eastmoney_sectors/sector_master_snapshot_YYYY-MM-DD_1530.csv`

| Column | Meaning |
|---|---|
| source | Source identifier |
| sector_type | `industry` or `concept` |
| sector_code | Eastmoney sector code |
| sector_name | Sector display name |
| first_seen_at | First date the collector observed the sector |
| last_seen_at | Most recent date observed |
| snapshot_date | Snapshot date |
| snapshot_version | Snapshot label |

## 5. Derived analysis fields (not raw CSV columns)

The analysis layer derives sector counts, average change, positive-change ratio, average volume change, volume-increase ratio, total main net inflow, positive-flow ratio, top five gainers, top five main-inflow sectors, and per-stock linked industry/concept context.

These derived fields are outputs of analysis and must not be written back into the raw collection CSVs.

## 6. Explicitly not collected by this module

- Broad-market index OHLCV
- Tick-by-tick trades or order-book depth
- Exchange-confirmed institutional ownership/flows
- Historical constituent membership snapshots before the collector began storing them
- Stock daily bars (handled by the four independent board daily-bar jobs)
