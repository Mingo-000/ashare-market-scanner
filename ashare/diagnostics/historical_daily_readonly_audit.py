#!/usr/bin/env python3
"""Read-only audit of the previous six months of four-board daily bars.

Reads only the configured cloud data and collection-receipt trees. Writes reports
only to AUDIT_OUTPUT_DIR (the disposable GitHub Actions workspace), never to
business data, receipts, reports, or cloud asset directories.
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

BOARDS = ("main_sh", "main_sz", "chinext", "star")
PRICE_FIELDS = ("open", "high", "low", "close")


def parse_date(value: str) -> date:
    return date.fromisoformat(value)


def six_months_before(day: date) -> date:
    month_index = day.year * 12 + day.month - 1 - 6
    year, month0 = divmod(month_index, 12)
    month = month0 + 1
    import calendar
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def safe_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return {"_read_error": repr(exc)}


def receipt_index(receipts_root: Path, start: date, end: date):
    indexed = defaultdict(list)
    malformed = []
    if not receipts_root.is_dir():
        return indexed, malformed
    for path in sorted(receipts_root.rglob("*.json")):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            if payload.get("workflow") != "daily_close":
                continue
            trade_date = parse_date(str(payload.get("trade_date", "")))
            if not start <= trade_date <= end:
                continue
            component = str(payload.get("component", ""))
            if not component.startswith("daily_bars_"):
                continue
            board = component.removeprefix("daily_bars_")
            if board not in BOARDS:
                continue
            indexed[(board, trade_date.isoformat())].append((path, payload))
        except Exception as exc:
            malformed.append({"path": str(path), "error": repr(exc)})
    return indexed, malformed


def audit_csv(path: Path, board: str, file_date: date):
    result = {
        "board": board, "trade_date": file_date.isoformat(),
        "path": str(path), "size_bytes": path.stat().st_size,
        "sha256": sha256(path), "rows": 0, "valid_rows": 0,
        "duplicate_code_rows": 0, "blank_code_rows": 0,
        "date_mismatch_rows": 0, "invalid_price_rows": 0,
        "invalid_volume_amount_rows": 0, "invalid_status_rows": 0,
        "ohlc_logic_anomaly_rows": 0, "read_error": None,
    }
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            required = {"date", "code", "name", *PRICE_FIELDS, "volume", "amount", "tradestatus"}
            result["columns"] = reader.fieldnames or []
            result["missing_columns"] = sorted(required - set(reader.fieldnames or []))
            seen = set()
            for row in reader:
                result["rows"] += 1
                code = (row.get("code") or "").strip()
                row_date = (row.get("date") or "").strip()
                bad = False
                if not code:
                    result["blank_code_rows"] += 1
                    bad = True
                elif code in seen:
                    result["duplicate_code_rows"] += 1
                    bad = True
                seen.add(code)
                if row_date != file_date.isoformat():
                    result["date_mismatch_rows"] += 1
                    bad = True
                values = {}
                for field in PRICE_FIELDS:
                    try:
                        values[field] = float((row.get(field) or "").strip())
                        if values[field] <= 0:
                            raise ValueError("non-positive")
                    except Exception:
                        result["invalid_price_rows"] += 1
                        bad = True
                        break
                if len(values) == 4:
                    if values["high"] < max(values["open"], values["close"], values["low"]) or values["low"] > min(values["open"], values["close"], values["high"]):
                        result["ohlc_logic_anomaly_rows"] += 1
                        bad = True
                for field in ("volume", "amount"):
                    try:
                        if float((row.get(field) or "").strip()) < 0:
                            raise ValueError("negative")
                    except Exception:
                        result["invalid_volume_amount_rows"] += 1
                        bad = True
                        break
                if (row.get("tradestatus") or "").strip() not in {"0", "1"}:
                    result["invalid_status_rows"] += 1
                    bad = True
                if not bad and not result["missing_columns"]:
                    result["valid_rows"] += 1
    except Exception as exc:
        result["read_error"] = repr(exc)
    result["invalid_rows"] = result["rows"] - result["valid_rows"]
    return result


def audit_receipt(file_record, receipt_entries):
    if not receipt_entries:
        return {"classification": "LEGACY_NO_RUN_RECEIPT", "receipt_count": 0, "verified_receipts": []}
    expected_path = Path(file_record["path"]).resolve()
    verified, problems = [], []
    for receipt_path, payload in receipt_entries:
        details = payload.get("details") or {}
        recorded_path = details.get("snapshot_path")
        recorded_sha = details.get("snapshot_path_sha256")
        if not recorded_path:
            problems.append({"receipt": str(receipt_path), "problem": "SNAPSHOT_PATH_MISSING"})
            continue
        if Path(recorded_path).resolve() != expected_path:
            problems.append({"receipt": str(receipt_path), "problem": "SNAPSHOT_PATH_MISMATCH",
                             "recorded_path": recorded_path})
            continue
        if not recorded_sha:
            problems.append({"receipt": str(receipt_path), "problem": "SNAPSHOT_SHA256_MISSING"})
            continue
        if recorded_sha != file_record["sha256"]:
            problems.append({"receipt": str(receipt_path), "problem": "SNAPSHOT_SHA256_MISMATCH",
                             "expected": recorded_sha, "actual": file_record["sha256"]})
            continue
        if payload.get("status") not in {"PASS", "PARTIAL"}:
            problems.append({"receipt": str(receipt_path), "problem": "COLLECTION_STATUS_NOT_PASS_OR_PARTIAL",
                             "status": payload.get("status")})
            continue
        verified.append({
            "receipt_path": str(receipt_path),
            "run_id": payload.get("run_id"),
            "run_attempt": payload.get("run_attempt"),
            "commit_sha": payload.get("commit_sha"),
            "status": payload.get("status"),
        })
    if verified:
        return {"classification": "RUN_RECEIPT_AND_SHA_VERIFIED",
                "receipt_count": len(receipt_entries), "verified_receipts": verified,
                "receipt_problems": problems}
    return {"classification": "RECEIPT_PRESENT_BUT_NOT_VERIFIED",
            "receipt_count": len(receipt_entries), "verified_receipts": [],
            "receipt_problems": problems}


def audit_market_context(root: Path):
    base = root / "market_context"
    result = {"exists": base.is_dir(), "root": str(base), "file_count": 0,
              "total_bytes": 0, "sina_files": [], "sina_manifest_files": [],
              "other_market_files": []}
    if not base.is_dir():
        return result
    for path in sorted(p for p in base.rglob("*") if p.is_file()):
        info = {"path": str(path), "size_bytes": path.stat().st_size,
                "sha256": sha256(path)}
        result["file_count"] += 1
        result["total_bytes"] += info["size_bytes"]
        relative = str(path.relative_to(base)).lower()
        if "sina" in relative:
            result["sina_files"].append(info)
            if path.name.lower() in {"manifest.json", "data_manifest.json"}:
                result["sina_manifest_files"].append({**info, "manifest": safe_json(path)})
        else:
            result["other_market_files"].append(info)
    return result


def main():
    root = Path(os.environ["ASHARE_DATA_ROOT"]).resolve()
    if not root.is_dir():
        raise SystemExit(f"DATA_ROOT_MISSING: {root}")
    today = date.today()
    start = parse_date(os.getenv("AUDIT_START_DATE", "")) if os.getenv("AUDIT_START_DATE") else six_months_before(today)
    end = parse_date(os.getenv("AUDIT_END_DATE", "")) if os.getenv("AUDIT_END_DATE") else today
    if start > end:
        raise SystemExit("AUDIT_START_DATE must not be after AUDIT_END_DATE")
    output = Path(os.environ.get("AUDIT_OUTPUT_DIR", "audit-output")).resolve()
    output.mkdir(parents=True, exist_ok=True)

    receipts_root = Path(os.getenv("ASHARE_RESULTS_ROOT", "/var/lib/ashare-cloud-assets/runtime/results")) / "collection-receipts"
    receipts, malformed_receipts = receipt_index(receipts_root, start, end)
    board_summaries, files, missing_dates = {}, [], {}
    all_dates = set()
    for board in BOARDS:
        daily_root = root / "boards" / board / "daily"
        board_files = []
        if daily_root.is_dir():
            for path in sorted(daily_root.glob("*.csv")):
                try:
                    day = parse_date(path.stem)
                except ValueError:
                    continue
                if start <= day <= end:
                    record = audit_csv(path, board, day)
                    record.update(audit_receipt(record, receipts.get((board, day.isoformat()), [])))
                    board_files.append(record)
                    files.append(record)
                    all_dates.add(day.isoformat())
        board_summaries[board] = {
            "directory_exists": daily_root.is_dir(),
            "file_count": len(board_files),
            "total_rows": sum(x["rows"] for x in board_files),
            "valid_rows": sum(x["valid_rows"] for x in board_files),
            "invalid_rows": sum(x["invalid_rows"] for x in board_files),
            "verified_run_files": sum(x["classification"] == "RUN_RECEIPT_AND_SHA_VERIFIED" for x in board_files),
            "legacy_files": sum(x["classification"] == "LEGACY_NO_RUN_RECEIPT" for x in board_files),
            "unverified_receipt_files": sum(x["classification"] == "RECEIPT_PRESENT_BUT_NOT_VERIFIED" for x in board_files),
            "first_file_date": min((x["trade_date"] for x in board_files), default=None),
            "last_file_date": max((x["trade_date"] for x in board_files), default=None),
        }
        missing_dates[board] = sorted(all_dates - {x["trade_date"] for x in board_files})

    # Recompute per-board date gaps against the combined observed date set.
    for board in BOARDS:
        have = {x["trade_date"] for x in files if x["board"] == board}
        missing_dates[board] = sorted(all_dates - have)

    market = audit_market_context(root)
    report = {
        "audit_type": "READ_ONLY_HISTORICAL_FOUR_BOARD_DAILY_AUDIT",
        "generated_at": datetime.now().astimezone().isoformat(),
        "github_run_id": os.getenv("GITHUB_RUN_ID", ""),
        "github_run_attempt": os.getenv("GITHUB_RUN_ATTEMPT", ""),
        "code_sha": os.getenv("GITHUB_SHA", ""),
        "data_root": str(root),
        "receipt_root": str(receipts_root),
        "date_range": {"start": start.isoformat(), "end": end.isoformat()},
        "no_market_data_source_requests": True,
        "business_data_modified": False,
        "receipts_modified": False,
        "observed_trade_dates_union": sorted(all_dates),
        "boards": board_summaries,
        "board_missing_dates_vs_observed_union": missing_dates,
        "files": files,
        "malformed_receipts": malformed_receipts,
        "market_context_inventory": market,
        "classification_legend": {
            "RUN_RECEIPT_AND_SHA_VERIFIED": "A matching daily_close receipt identifies this exact file path and SHA256.",
            "LEGACY_NO_RUN_RECEIPT": "No daily_close receipt was found; content checks still apply, but run-level provenance is unavailable.",
            "RECEIPT_PRESENT_BUT_NOT_VERIFIED": "Receipts exist but none matches the file path, SHA256 and usable collection status.",
        },
    }
    json_path = output / "historical_daily_readonly_audit.json"
    csv_path = output / "historical_daily_file_inventory.csv"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    columns = ["board", "trade_date", "path", "rows", "valid_rows", "invalid_rows",
               "duplicate_code_rows", "blank_code_rows", "date_mismatch_rows",
               "invalid_price_rows", "invalid_volume_amount_rows", "invalid_status_rows",
               "ohlc_logic_anomaly_rows", "classification", "receipt_count", "size_bytes", "sha256"]
    with csv_path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(files)
    summary = [
        "# Historical four-board daily data read-only audit",
        f"- Run ID / attempt: {os.getenv('GITHUB_RUN_ID','')} / {os.getenv('GITHUB_RUN_ATTEMPT','')}",
        f"- Code SHA: {os.getenv('GITHUB_SHA','')}",
        f"- Range: {start.isoformat()} to {end.isoformat()}",
        f"- Data root: {root}",
        f"- Receipts root: {receipts_root}",
        "- No market data source requests; no business data or receipts modified.",
    ]
    for board, item in board_summaries.items():
        summary.append(f"- {board}: files={item['file_count']}, rows={item['total_rows']}, valid={item['valid_rows']}, invalid={item['invalid_rows']}, run+SHA verified={item['verified_run_files']}, legacy={item['legacy_files']}, receipt-unverified={item['unverified_receipt_files']}")
    summary += [f"- Market-context files inventoried: {market['file_count']}",
                f"- JSON report: {json_path}", f"- CSV inventory: {csv_path}"]
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as stream:
        stream.write("\n".join(summary) + "\n")
    print("\n".join(summary), flush=True)


if __name__ == "__main__":
    main()
