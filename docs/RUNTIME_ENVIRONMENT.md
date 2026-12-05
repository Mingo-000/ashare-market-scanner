# Python Runtime Policy

## Production baseline

- Production and cloud Runner workflows currently use CPython 3.11 through `actions/setup-python@v5`.
- Keep the minor version pinned to `3.11` during this architecture migration. This selects the latest available 3.11 patch release without silently changing the minor-version compatibility surface.
- Do not replace the cloud operating system's system Python. Workflow-selected Python is an isolated execution runtime; changing system Python can affect the self-hosted Runner and unrelated system tools.
- Do not upgrade the cloud Runner globally merely because a workflow log says the requested Python version was not found in the local cache. First distinguish a missing Actions tool-cache entry from the system interpreter version.

## Compatibility upgrade path

1. Keep production on Python 3.11 while migrating existing business code.
2. Add isolated compatibility validation on Python 3.12, then 3.13 and 3.14. Do not run market-data collection, backtests, report delivery or production writes in these checks.
3. Validate all direct dependencies and actual imports, not only syntax compilation. Core packages include BaoStock, requests and pandas; optional workflows additionally use AkShare, matplotlib and other workflow-specific packages.
4. Python 3.15 is not a production target until all required third-party packages and complete offline tests have passed on it. A package publishing a universal wheel does not by itself prove application compatibility.
5. Change the production minor version only after compatibility results are recorded in the master ledger and the migration has explicit approval.

## Dependency management

- Keep dependencies scoped to the business workflows that use them; do not install every optional package on every Runner job.
- Avoid unbounded system-wide package upgrades. Use the workflow's selected interpreter and `python -m pip`.
- Record the Python minor version and installed package versions in diagnostic output when investigating environment inconsistencies.
- A Python patch release update is different from a minor-version migration. The `3.11` selector can receive 3.11 security/bug-fix releases without moving production to 3.12+.
