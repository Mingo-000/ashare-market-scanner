"""Compatibility entry point for the preparation universe collector."""
from ashare.collectors.preparation.universe import main, refresh, resolve_as_of, fetch_all, stage_csv

if __name__ == "__main__":
    raise SystemExit(main())
