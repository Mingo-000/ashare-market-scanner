"""Read-only live smoke test for Sina's market-context endpoints."""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ashare.collectors.market_context_sina import (
    ACCEPTED_MEMBER_COUNTS, SinaClient, _stock_identity,
)
from ashare.storage.paths import diagnostics_root

BJ = timezone(timedelta(hours=8))


def count_mismatch_labels(report: dict) -> list[str]:
    """Return sample boards whose independent count disagrees with fetched rows."""
    mismatches = [
        f"sample_members.{kind}"
        for kind, sample in report.get("sample_members", {}).items()
        if sample.get("count_match") is False
    ]
    duplicate_probe = report.get("duplicate_probe", {})
    if duplicate_probe:
        accepted_match = duplicate_probe.get(
            "accepted_count_matches_unique",
            duplicate_probe.get("source_count_matches_unique"),
        )
        if accepted_match is False:
            mismatches.append("duplicate_probe")
    return mismatches


def main() -> int:
    now = datetime.now(BJ)
    client = SinaClient()
    report = {
        "created_at": now.isoformat(), "source": "sina",
        "test_scope": "read-only: Sina taxonomy, three spot-list endpoints, sample member pages and independent counts",
        "status": "IN_PROGRESS", "sector_counts": {}, "sample_members": {},
    }
    try:
        tree_rows = client.get_board_tree()
        sectors = client.get_sector_spot()
        report["board_tree_counts"] = {
            "total": len(tree_rows),
            "industry": sum(row["sector_type"] == "industry" for row in tree_rows),
            "concept": sum(row["sector_type"] == "concept" for row in tree_rows),
        }
        report["spot_endpoint_counts"] = dict(client.sector_endpoint_counts)
        tree_keys = {(row["sector_type"], row["sector_code"]) for row in tree_rows}
        spot_keys = {(row["sector_type"], row["sector_code"]) for row in sectors}
        report["universe_comparison"] = {
            "tree_total": len(tree_keys),
            "spot_total": len(spot_keys),
            "tree_and_spot_overlap": len(tree_keys & spot_keys),
            "tree_only_membership_boards": len(tree_keys - spot_keys),
            "spot_only_boards": len(spot_keys - tree_keys),
        }
        for kind in ("industry", "concept"):
            group = [row for row in sectors if row["sector_type"] == kind]
            if not group:
                raise RuntimeError(f"Sina returned no {kind} sectors")
            sample = group[0]
            source_count = client.get_member_count(sample["sector_code"])
            accepted_count = ACCEPTED_MEMBER_COUNTS.get(
                (sample["sector_type"], sample["sector_code"]), source_count
            )
            members = client.get_members(
                sample["sector_code"], expected_count=accepted_count
            )
            count = len({_stock_identity(item)[0] for item in members})
            report["sector_counts"][kind] = len(group)
            report["sample_members"][kind] = {
                "sector_code": sample["sector_code"], "sector_name": sample["sector_name"],
                "source_member_count": source_count,
                "accepted_member_count": accepted_count,
                "member_count": count,
                "count_match": count == accepted_count,
                "count_override_applied": accepted_count != source_count,
                "first_page_rows": min(count, client.page_size),
            }
            if count == 0:
                raise RuntimeError(f"Sina member endpoint returned an empty {kind} sample board")
        # Regression probe for the board that previously returned one repeated
        # constituent across pages; report raw and unique counts separately.
        duplicate_probe_source_count = client.get_member_count("new_swzz")
        duplicate_probe_expected = ACCEPTED_MEMBER_COUNTS[("industry", "new_swzz")]
        duplicate_probe_rows = client.get_members(
            "new_swzz", expected_count=duplicate_probe_expected
        )
        duplicate_counts = {}
        for item in duplicate_probe_rows:
            code, _market = _stock_identity(item)
            duplicate_counts[code] = duplicate_counts.get(code, 0) + 1
        report["duplicate_probe"] = {
            "sector_code": "new_swzz",
            "source_member_count": duplicate_probe_source_count,
            "accepted_member_count": duplicate_probe_expected,
            "raw_rows": len(duplicate_probe_rows),
            "unique_codes": len(duplicate_counts),
            "source_count_matches_unique": len(duplicate_counts) == duplicate_probe_source_count,
            "accepted_count_matches_unique": len(duplicate_counts) == duplicate_probe_expected,
            "count_override_applied": duplicate_probe_source_count != duplicate_probe_expected,
            "duplicate_codes": sorted(code for code, count in duplicate_counts.items() if count > 1),
        }
        count_mismatches = count_mismatch_labels(report)
        report["accepted_count_overrides"] = [{
            "sector_type": "industry",
            "sector_code": "new_swzz",
            "source_count_reported": duplicate_probe_source_count,
            "accepted_count": duplicate_probe_expected,
            "reason": "user_approved_155_unique_constituents",
        }]
        if count_mismatches:
            report["status"] = "PARTIAL"
            report["warnings"] = [{
                "code": "SOURCE_MEMBER_COUNT_MISMATCH",
                "message": "HTTP requests succeeded, but source member counts disagree with fetched unique stock codes.",
                "affected_probes": count_mismatches,
            }]
        else:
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
