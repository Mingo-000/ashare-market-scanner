"""Coordinate STAR BaoStock collection with independent Tencent source diagnostics."""
from __future__ import annotations

import csv
import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ashare.collectors.five_minute import collect_star_five_minute, load_star_universe
from ashare.diagnostics.five_minute_source_comparison import (
    compare_five_minute_sources,
    fetch_tencent_all,
)
from ashare.storage.paths import diagnostics_root

BJ = timezone(timedelta(hours=8))


def load_baostock_rows(csv_path: str | Path | None) -> dict[str, list[dict]]:
    grouped: dict[str, list[dict]] = {}
    if not csv_path:
        return grouped
    path = Path(csv_path)
    if not path.is_file():
        return grouped
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            grouped.setdefault(row.get("code", ""), []).append(row)
    return grouped


def run_star_five_minute(
    collector=collect_star_five_minute,
    universe_loader=load_star_universe,
    tencent_fetcher=fetch_tencent_all,
    now: datetime | None = None,
    report_dir: Path | None = None,
) -> dict:
    started = time.monotonic()
    now = now or datetime.now(BJ)
    stocks = universe_loader()
    collection = collector(stocks=stocks, now=now)
    trade_date = collection["trade_date_collected"]
    baostock_by_code = load_baostock_rows(collection.get("baostock_data_csv"))
    tencent_by_code = tencent_fetcher(stocks, trade_date)
    comparison = compare_five_minute_sources(
        stocks, baostock_by_code, tencent_by_code,
        collection.get("baostock_errors_by_code"),
    )

    audit = dict(collection)
    audit["provider_comparison"] = "Tencent Finance native m5 endpoint"
    audit["note"] = "BaoStock rows are saved as raw returned fields. Tencent timestamp comparison checks both raw label and raw label + 5 minutes; no assumption is made about timestamp semantics."
    audit.update(comparison)
    audit["elapsed_seconds"] = round(time.monotonic() - started, 2)
    output_dir = Path(report_dir) if report_dir is not None else diagnostics_root() / "star-5min-source-comparison"
    output_dir.mkdir(parents=True, exist_ok=True)
    report_path = output_dir / f"{trade_date}.json"
    audit["collection_report_path"] = audit.get("report_path")
    audit["report_path"] = str(report_path)
    audit["source_comparison_report_path"] = str(report_path)
    report_path.write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")
    return audit


def main() -> int:
    report = run_star_five_minute()
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
    return 0 if report.get("collection_verdict") in (
        "BAOSTOCK_FULL_UNIVERSE_COLLECTED",
        "EXISTING_DATA_PRESERVED_NOT_OVERWRITTEN",
    ) else 2


if __name__ == "__main__":
    raise SystemExit(main())
