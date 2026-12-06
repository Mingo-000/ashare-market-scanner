"""Read-only live smoke test for Sina's market-context endpoints."""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ashare.collectors.market_context_sina import SinaClient
from ashare.storage.paths import diagnostics_root

BJ = timezone(timedelta(hours=8))


def main() -> int:
    now = datetime.now(BJ)
    client = SinaClient()
    report = {
        "created_at": now.isoformat(), "source": "sina",
        "test_scope": "read-only: two sector lists and one sample constituent page per type",
        "status": "IN_PROGRESS", "sector_counts": {}, "sample_members": {},
    }
    try:
        sectors = client.get_sector_spot()
        for kind in ("industry", "concept"):
            group = [row for row in sectors if row["sector_type"] == kind]
            if not group:
                raise RuntimeError(f"Sina returned no {kind} sectors")
            sample = group[0]
            count = client.get_member_count(sample["sector_code"])
            page = client.get_members_page(sample["sector_code"], 1) if count else []
            report["sector_counts"][kind] = len(group)
            report["sample_members"][kind] = {
                "sector_code": sample["sector_code"], "sector_name": sample["sector_name"],
                "expected_count": count, "first_page_rows": len(page),
            }
            if count and not page:
                raise RuntimeError(f"Sina member endpoint returned an empty {kind} sample page")
        report["status"] = "PASS"
    except Exception as exc:
        report["status"] = "FAILED"
        report["fatal_error"] = repr(exc)
    report["http_request_count"] = len(client.http_log)
    report["http_status_counts"] = client.status_counts()
    report["http_log"] = client.http_log
    report["circuit_breaker_open"] = client.breaker_open
    output_dir = diagnostics_root() / "sina-market-context-smoke"
    output_dir.mkdir(parents=True, exist_ok=True)
    run_id = os.getenv("GITHUB_RUN_ID") or os.getenv("ASHARE_RUN_ID") or "local"
    output = output_dir / f"{now.strftime('%Y%m%dT%H%M%S%z')}_{run_id}.json"
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    report["report_path"] = str(output)
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
    return 0 if report["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
