# A-share authoritative data branch

Validated historical data only; strategy code and workflows remain on main.

- 2026-06-01 to 2026-12-02: 126 trading days.
- Stock daily: 4 boards, 504 CSVs, 5,032 stocks; source reports show 100% coverage.
- THS board daily: 465 CSVs (90 industries + 375 concepts), 126 trading days; AKShare-only report shows 100% coverage.
- THS membership: 216 of 465 JSONs (46.45%), **partial**, not daily point-in-time snapshots.
- Capital flow: not collected. Eastmoney sector history: not verified / not included.

Rules: preserve historical files; daily updates append new trading-date files only; validate before accepting; do not overwrite historical dates. Workflows must be separately tested before switching to this branch.

See DATA_MANIFEST.json. Source snapshot: test/ths-source-failover @ 50d8b5ca3d77de4767194f6feb822f7af152ef82.
