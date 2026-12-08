#!/usr/bin/env python3
"""Read-only audit for cloud Sina/THS market-context assets. Never changes data files."""
from __future__ import annotations
import csv, hashlib, json, os
from collections import Counter
from datetime import datetime, timezone, timedelta
from pathlib import Path

BJ = timezone(timedelta(hours=8))
ROOT = Path(os.environ["ASHARE_DATA_ROOT"]).resolve()
RUN_ID = os.getenv("GITHUB_RUN_ID", "manual")
OUT_ROOT = Path(os.getenv("ASHARE_DIAGNOSTICS_ROOT", "/var/lib/ashare-cloud-assets/runtime/diagnostics"))
OUT_DIR = OUT_ROOT / "market-data-readonly-audit" / RUN_ID

def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def read_csv(path: Path):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

def file_info(path: Path):
    st = path.stat()
    return {"path": str(path), "size_bytes": st.st_size,
            "mtime": datetime.fromtimestamp(st.st_mtime, BJ).isoformat(),
            "sha256": sha256(path)}

def inspect_csv(path: Path, key_fields=()):
    result = {"file": str(path), "exists": path.is_file()}
    if not path.is_file():
        return result
    try:
        rows = read_csv(path)
        result.update({"rows": len(rows), "columns": list(rows[0].keys()) if rows else [],
                       "empty": len(rows) == 0, "duplicate_key_rows": 0,
                       "blank_key_rows": 0})
        if key_fields:
            seen, dup, blank = set(), 0, 0
            for row in rows:
                key = tuple((row.get(k) or "").strip() for k in key_fields)
                if not all(key):
                    blank += 1
                elif key in seen:
                    dup += 1
                seen.add(key)
            result.update({"duplicate_key_rows": dup, "blank_key_rows": blank,
                           "key_fields": list(key_fields)})
        result["sha256"] = sha256(path)
    except Exception as exc:
        result["read_error"] = repr(exc)
    return result

def json_file(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return {"_read_error": repr(exc)}

def walk_files(root: Path):
    if not root.exists():
        return []
    return sorted(p for p in root.rglob("*") if p.is_file())

def audit_sina(root: Path):
    base = root / "market_context" / "sina_sectors"
    out = {"root": str(base), "exists": base.is_dir(), "snapshots": [],
           "daily_files": [], "history_ranges": [], "other_files": []}
    if not base.is_dir():
        return out
    snap_root = base / "members" / "snapshots"
    if snap_root.is_dir():
        for d in sorted(p for p in snap_root.iterdir() if p.is_dir()):
            mf = d / "manifest.json"
            master, members = d / "sector_master.csv", d / "members.csv"
            m = json_file(mf) if mf.is_file() else {}
            mi = inspect_csv(master, ("sector_type", "sector_code")) if master.is_file() else {"exists": False}
            ci = inspect_csv(members, ("sector_type", "sector_code", "stock_code")) if members.is_file() else {"exists": False}
            sha_expected = m.get("files_sha256", {}) if isinstance(m, dict) else {}
            sha_actual = {}
            for name in ("sector_master.csv", "members.csv"):
                p = d / name
                if p.is_file(): sha_actual[name] = sha256(p)
            sha_match = {name: (sha_expected.get(name) == digest if sha_expected.get(name) else None)
                         for name, digest in sha_actual.items()}
            master_rows = read_csv(master) if master.is_file() and not mi.get("read_error") else []
            member_rows = read_csv(members) if members.is_file() and not ci.get("read_error") else []
            expected_by_board = {
                (r.get("sector_type",""), r.get("sector_code","")): r
                for r in master_rows
            }
            actual_by_board = Counter(
                (r.get("sector_type",""), r.get("sector_code","")) for r in member_rows
            )
            board_count_checks = []
            for key, row in expected_by_board.items():
                expected = row.get("member_count_expected", "")
                actual = actual_by_board.get(key, 0)
                try:
                    expected_n = int(expected)
                    match = expected_n == actual
                except (TypeError, ValueError):
                    expected_n, match = None, None
                board_count_checks.append({
                    "sector_type": key[0], "sector_code": key[1],
                    "sector_name": row.get("sector_name",""),
                    "expected": expected_n, "actual": actual, "count_match": match,
                    "membership_status": row.get("membership_status",""),
                })
            orphan_members = [
                {"sector_type": k[0], "sector_code": k[1], "rows": n}
                for k, n in actual_by_board.items() if k not in expected_by_board
            ]
            out["snapshots"].append({
                "snapshot_dir": str(d), "manifest_exists": mf.is_file(), "manifest": m,
                "sector_master": mi, "members": ci, "sha256_manifest_match": sha_match,
                "sector_types": dict(Counter(r.get("sector_type","") for r in master_rows)),
                "member_sources": dict(Counter(r.get("source","") for r in member_rows)),
                "historical_membership_values": dict(Counter(r.get("historical_membership","") for r in member_rows)),
                "board_member_count_checks": board_count_checks,
                "board_count_mismatch_count": sum(x["count_match"] is False for x in board_count_checks),
                "board_count_unknown_count": sum(x["count_match"] is None for x in board_count_checks),
                "orphan_member_board_keys": orphan_members,
                "manifest_sector_count_match": (m.get("sectors_total") == len(master_rows)) if isinstance(m,dict) and "sectors_total" in m else None,
                "manifest_member_count_match": (m.get("members_total") == len(member_rows)) if isinstance(m,dict) and "members_total" in m else None,
            })
    daily = base / "daily"
    if daily.is_dir():
        for p in sorted(daily.glob("*.csv")):
            out["daily_files"].append(inspect_csv(p, ("trade_date","sector_type","sector_code")))
    hist = base / "history" / "daily"
    if hist.is_dir():
        for d in sorted(p for p in hist.iterdir() if p.is_dir()):
            mf = d / "manifest.json"
            m = json_file(mf) if mf.is_file() else {}
            files = [p for p in d.glob("*.csv")]
            file_checks = [inspect_csv(p, ("date","sector_type","sector_code")) for p in files]
            expected_files = (m.get("files", []) if isinstance(m, dict) else [])
            manifest_hashes = {x.get("file"): x.get("sha256") for x in expected_files if isinstance(x,dict)}
            hash_checks = {p.name: (sha256(p) == manifest_hashes.get(p.name) if manifest_hashes.get(p.name) else None) for p in files}
            date_sets = []
            for p in files:
                try:
                    date_sets.append({(r.get("date") or "").strip() for r in read_csv(p)})
                except Exception:
                    date_sets.append(set())
            date_set_values = [x for x in date_sets if x]
            same_dates = len({tuple(sorted(x)) for x in date_set_values}) <= 1
            out["history_ranges"].append({"directory": str(d), "manifest_exists": mf.is_file(),
                "manifest": m, "csv_count": len(files), "csv_checks": file_checks,
                "date_coverage_consistent": same_dates,
                "date_coverage_count": len(date_set_values[0]) if date_set_values else 0,
                "date_coverage_first": min(date_set_values[0]) if date_set_values and date_set_values[0] else None,
                "date_coverage_last": max(date_set_values[0]) if date_set_values and date_set_values[0] else None,
                "manifest_sha256_match": hash_checks})
    known = {str(p) for p in [snap_root, daily, hist] if p.exists()}
    for p in walk_files(base):
        if not any(str(p).startswith(k + os.sep) for k in known):
            out["other_files"].append(file_info(p))
    return out

def audit_ths(root: Path):
    candidates = [root / "market_context" / "ths_sectors",
                  root / "market_context" / "ths",
                  root / "ths_sectors"]
    found = []
    for base in candidates:
        if base.is_dir():
            files = walk_files(base)
            manifests = [json_file(p) for p in files if p.name.lower() in {"manifest.json","data_manifest.json"}]
            csvs = [inspect_csv(p) for p in files if p.suffix.lower()==".csv"]
            found.append({"root": str(base), "exists": True,
                          "file_count": len(files), "total_bytes": sum(p.stat().st_size for p in files),
                          "files": [file_info(p) for p in files],
                          "manifests": manifests, "csv_checks": csvs})
    return {"candidate_roots": [str(p) for p in candidates], "found_roots": found,
            "found": bool(found)}

def main():
    if not ROOT.is_dir():
        raise SystemExit(f"DATA_ROOT_MISSING: {ROOT}")
    sina = audit_sina(ROOT)
    ths = audit_ths(ROOT)
    # Search only the market-context namespace for filenames explicitly related to capital flow.
    mc = ROOT / "market_context"
    market_context_files = walk_files(mc)
    flow_files = [file_info(p) for p in market_context_files
                  if any(k in p.name.lower() for k in ("flow","capital","moneyflow","资金"))]
    legacy_related_files = [file_info(p) for p in market_context_files
        if p != mc and not (ROOT / "market_context" / "sina_sectors") in p.parents
        and any(k in str(p.relative_to(mc)).lower()
                for k in ("ths","akshare","sector","concept","industry","板块","概念","行业"))]
    report = {
        "audit_type": "READ_ONLY_MARKET_DATA_ASSET_AUDIT",
        "created_at": datetime.now(BJ).isoformat(), "run_id": RUN_ID,
        "code_sha": os.getenv("GITHUB_SHA", ""), "data_root": str(ROOT),
        "no_source_requests_made": True, "no_data_files_modified": True,
        "sina_constituents": sina, "sina_sector_quotes": {
            "daily_file_count": len(sina.get("daily_files", [])),
            "history_range_count": len(sina.get("history_ranges", [])),
            "daily_files": sina.get("daily_files", []),
            "history_ranges": sina.get("history_ranges", []),
        },
        "ths_constituents": ths, "capital_flow_files": flow_files,
        "legacy_market_context_related_files": legacy_related_files,
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    output = OUT_DIR / "market_data_readonly_audit.json"
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
    summary = [
        "# Market data read-only audit",
        f"- Run: {RUN_ID}",
        f"- Code SHA: {os.getenv('GITHUB_SHA','')}",
        f"- Data root: {ROOT}",
        f"- Sina member snapshots: {len(sina['snapshots'])}",
        f"- Sina daily quote files: {len(sina['daily_files'])}",
        f"- Sina historical quote ranges: {len(sina['history_ranges'])}",
        f"- THS constituent roots found: {len(ths['found_roots'])}",
        f"- Capital-flow-related files: {len(flow_files)}",
        f"- Legacy THS/AkShare/sector-related files outside Sina root: {len(legacy_related_files)}",
        f"- Report: {output}",
        "- Read-only: no source requests and no data-file modifications.",
    ]
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
        f.write("\n".join(summary) + "\n")
    print(f"AUDIT_REPORT={output}", flush=True)

if __name__ == "__main__":
    main()
