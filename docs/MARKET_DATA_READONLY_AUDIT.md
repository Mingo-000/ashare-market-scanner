# Market Data Read-Only Asset Audit

## Purpose
A manually dispatched, read-only inventory of cloud Sina and legacy THS industry/concept assets. It does not contact Sina/THS endpoints, collect data, delete files, or modify authoritative data.

## Scope
- Sina constituent snapshots: `market_context/sina_sectors/members/snapshots/`
- Sina intraday sector quote snapshots: `market_context/sina_sectors/daily/`
- Sina sector daily history: `market_context/sina_sectors/history/daily/`
- Known legacy THS locations: `market_context/ths_sectors/`, `market_context/ths/`, `ths_sectors/`; additionally inventories non-Sina market-context paths containing THS/AkShare/sector/concept/industry markers.
- Market-context filenames associated with capital flow.

## Checks
- File inventory, sizes, modification timestamps and SHA-256.
- Snapshot manifests, declared source/status/date, board/member counts, per-board expected-vs-actual constituent counts, orphan board keys, duplicate keys, blank keys, empty CSVs and manifest SHA matches.
- Daily quote duplicate keys and row counts.
- Historical range manifests, per-board files, duplicate keys, cross-board trading-date consistency and SHA matches.
- THS legacy files/manifests and CSV structure.

The audit report is written only beneath the runtime diagnostics directory:
`runtime/diagnostics/market-data-readonly-audit/<run_id>/`.
No file beneath the authoritative data root is created, updated, renamed or deleted.

## Launch
Use GitHub Actions > Market Data Read-Only Asset Audit > Run workflow. This workflow has no schedule and only supports manual dispatch.
