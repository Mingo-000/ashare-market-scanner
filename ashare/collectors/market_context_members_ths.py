"""Independent weekly THS industry/concept constituent collection.

The collector records a complete weekly snapshot. It does not pretend that a
full snapshot is an upstream change log; historical membership is not inferred.
"""
from __future__ import annotations

import csv
import json
import re
import time
from datetime import datetime, timedelta, timezone
from io import StringIO
from pathlib import Path

import pandas as pd
from bs4 import BeautifulSoup
import requests

BJ = timezone(timedelta(hours=8))
MEMBER_FIELDS = [
    "snapshot_date", "source", "sector_type", "sector_code", "sector_name",
    "stock_code", "market", "stock_name", "historical_membership",
    "collected_at", "snapshot_version",
]


def _write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def _as_text(value) -> str:
    if pd.isna(value):
        return ""
    if hasattr(value, "strftime"):
        return value.strftime("%Y-%m-%d")
    return str(value).strip()


def _market(code: str) -> str:
    if code.startswith(("60", "68")):
        return "SH"
    if code.startswith(("00", "30")):
        return "SZ"
    return ""


class THSMembersMixin:
    def _members(self, sector: dict) -> list[dict]:
        """Fetch the live constituent table; this is not historical membership."""
        category = "thshy" if sector["sector_type"] == "industry" else "gn"
        code = sector["sector_code"]
        base = f"https://q.10jqka.com.cn/{category}/detail/code/{code}"
        headers = self._ths_headers()
        first = self.session.get(f"{base}/", headers=headers, timeout=25)
        first.raise_for_status()
        soup = BeautifulSoup(first.text, "lxml")
        page_info = soup.find("span", attrs={"class": "page_info"})
        page_count = 1
        if page_info:
            match = re.search(r"/\s*(\d+)", page_info.get_text())
            if match:
                page_count = max(1, int(match.group(1)))
        rows = []
        for page in range(1, page_count + 1):
            url = f"{base}/page/{page}/ajax/1/"
            response = first if page == 1 else self.session.get(
                url, headers=headers, timeout=25
            )
            response.raise_for_status()
            try:
                tables = pd.read_html(StringIO(response.text))
            except ValueError:
                continue
            for table in tables:
                code_col = next((c for c in ("代码", "股票代码", "证券代码") if c in table.columns), None)
                name_col = next((c for c in ("名称", "股票简称", "股票名称", "证券简称") if c in table.columns), None)
                if code_col is None or name_col is None:
                    continue
                for item in table[[code_col, name_col]].to_dict("records"):
                    raw_code = _as_text(item[code_col])
                    if raw_code.endswith(".0"):
                        raw_code = raw_code[:-2]
                    stock_code = re.sub(r"\D", "", raw_code).zfill(6)
                    stock_name = _as_text(item[name_col])
                    if len(stock_code) == 6 and stock_code.isdigit() and stock_name:
                        rows.append({
                            "snapshot_date": "", "source": "ths_current_snapshot",
                            "sector_type": sector["sector_type"],
                            "sector_code": code, "sector_name": sector["sector_name"],
                            "stock_code": stock_code, "market": _market(stock_code),
                            "stock_name": stock_name, "historical_membership": False,
                            "collected_at": "", "snapshot_version": "",
                        })
                break
            if page < page_count:
                self.sleep(0.2)
        # Preserve source order while removing duplicate rows.
        unique = {}
        for row in rows:
            unique[row["stock_code"]] = row
        return list(unique.values())

    def _latest_members_snapshot(self) -> tuple[Path | None, list[dict]]:
        """Load the newest complete weekly snapshot; fall back to legacy daily snapshots."""
        members_dir = self.data_dir / "members"
        weekly = sorted(members_dir.glob("weekly_*.csv"), reverse=True)
        legacy = sorted(members_dir.glob("current_*.csv"), reverse=True)
        for path in weekly + legacy:
            try:
                frame = pd.read_csv(path, dtype=str, keep_default_na=False)
            except Exception:
                continue
            required = {"sector_type", "sector_code", "stock_code"}
            if required.issubset(frame.columns) and not frame.empty:
                return path, frame.to_dict("records")
        return None, []

    def collect_members_snapshot(
        self,
        trade_date: str | None = None,
        now: datetime | None = None,
    ) -> dict:
        """Refresh current THS constituents at most once per ISO week."""
        now = now or datetime.now(BJ)
        trade_date = trade_date or now.date().isoformat()
        iso_year, iso_week, _ = datetime.fromisoformat(trade_date).date().isocalendar()
        weekly_path = self.data_dir / "members" / f"weekly_{iso_year}-W{iso_week:02d}.csv"
        audit = {
            "created_at": now.isoformat(),
            "snapshot_version": "WEEKLY_MEMBERS",
            "snapshot_date": trade_date,
            "source_policy": "Tonghuashun current constituent tables; not historical membership.",
            "status": "IN_PROGRESS",
            "sectors_total": 0,
            "sectors_fetched": 0,
            "sectors_missing": [],
        }
        if weekly_path.is_file():
            frame = pd.read_csv(weekly_path, dtype=str, keep_default_na=False)
            if not frame.empty and {"sector_type", "sector_code", "stock_code"}.issubset(frame.columns):
                audit.update({
                    "status": "SKIPPED_ALREADY_COLLECTED_THIS_WEEK",
                    "current_snapshot_file": str(weekly_path),
                    "current_snapshot_rows": len(frame),
                })
                return audit

        previous_path, previous_rows = self._latest_members_snapshot()
        universe_audit = {"sector_universe": {}}
        sectors = self.get_sector_universe(trade_date, universe_audit)
        audit["sectors_total"] = len(sectors)
        rows, errors = [], []
        consecutive_failures = 0
        attempted = 0
        circuit_breaker = None
        for index, sector in enumerate(sectors, 1):
            attempted += 1
            try:
                members = self._retry(lambda sector=sector: self._members(sector))
                if not members:
                    raise ValueError("THS returned no constituents or no recognizable table")
                for row in members:
                    row.update({
                        "snapshot_date": trade_date,
                        "collected_at": now.isoformat(),
                        "snapshot_version": "WEEKLY",
                        "historical_membership": False,
                    })
                rows.extend(members)
                audit["sectors_fetched"] += 1
                consecutive_failures = 0
            except Exception as exc:
                response = getattr(exc, "response", None)
                status_code = getattr(response, "status_code", None)
                failed_url = getattr(getattr(exc, "request", None), "url", None)
                if not failed_url and response is not None:
                    failed_url = getattr(response, "url", None)
                safe_headers = {}
                if response is not None:
                    for header in ("server", "content-type", "retry-after", "x-cache", "via", "date", "location"):
                        value = response.headers.get(header)
                        if value:
                            safe_headers[header] = value
                body_excerpt = ""
                if response is not None:
                    try:
                        body_excerpt = str(response.text or "")[:300]
                    except Exception:
                        body_excerpt = ""
                classification = (
                    "authentication_or_session_rejected" if status_code == 401
                    else ("access_denied_or_anti_bot" if status_code == 403
                    else ("rate_limited" if status_code == 429
                    else ("upstream_server_error" if status_code and status_code >= 500
                    else "network_or_parser_error")))
                )
                errors.append({
                    "sector_type": sector.get("sector_type"),
                    "sector_code": sector.get("sector_code"),
                    "error_type": type(exc).__name__,
                    "error": str(exc)[:500],
                    "http_status": status_code,
                    "failure_classification": classification,
                    "url": failed_url,
                    "response_headers": safe_headers,
                    "response_body_excerpt": body_excerpt,
                })
                consecutive_failures += 1
                if status_code in (401, 403, 429):
                    circuit_breaker = {
                        "triggered": True,
                        "reason": "access_denied" if status_code in (401, 403) else "rate_limited",
                        "http_status": status_code,
                        "failed_sector": sector.get("sector_code"),
                        "failed_url": failed_url,
                        "sectors_attempted": attempted,
                        "sectors_completed": audit["sectors_fetched"],
                        "sectors_unattempted": len(sectors) - attempted,
                        "action": "stopped immediately; previous complete snapshot preserved",
                    }
                    break
                if consecutive_failures >= 3:
                    circuit_breaker = {
                        "triggered": True,
                        "reason": "three_consecutive_collection_failures",
                        "failed_sector": sector.get("sector_code"),
                        "sectors_attempted": attempted,
                        "sectors_completed": audit["sectors_fetched"],
                        "sectors_unattempted": len(sectors) - attempted,
                        "action": "stopped after three consecutive failures; previous complete snapshot preserved",
                    }
                    break
            if index % 25 == 0:
                print(f"THS weekly members progress {index}/{len(sectors)}", flush=True)
            self.sleep(0.12)
        audit["sectors_attempted"] = attempted
        audit["sectors_completed"] = audit["sectors_fetched"]
        audit["sectors_unattempted"] = len(sectors) - attempted
        if circuit_breaker:
            audit["circuit_breaker"] = circuit_breaker


        expected = {(x["sector_type"], x["sector_code"]) for x in sectors}
        present = {(x["sector_type"], x["sector_code"]) for x in rows}
        missing = expected - present
        if errors or missing:
            audit["status"] = "PARTIAL"
            audit["sectors_missing"] = sorted(f"{kind}:{code}" for kind, code in missing)
            audit["errors"] = errors
            if previous_path is not None and previous_rows:
                audit["status"] = "PARTIAL_USING_PREVIOUS_SNAPSHOT"
                audit["fallback_snapshot_file"] = str(previous_path)
                audit["fallback_snapshot_rows"] = len(previous_rows)
            # Do not publish an incomplete weekly snapshot as the latest usable one.
        else:
            unique = {}
            for row in rows:
                unique[(row["sector_type"], row["sector_code"], row["stock_code"])] = row
            temporary_path = weekly_path.with_suffix(".csv.tmp")
            _write_csv(temporary_path, list(unique.values()), MEMBER_FIELDS)
            temporary_path.replace(weekly_path)

            # Derive a local weekly add/remove ledger by comparing two complete
            # snapshots. This is NOT an upstream THS change-log endpoint.
            current_keys = set(unique)
            previous_keys = {
                (row.get("sector_type", ""), row.get("sector_code", ""), row.get("stock_code", ""))
                for row in previous_rows
            } if previous_path is not None else set(current_keys)
            change_rows = []
            # The first complete snapshot establishes a baseline; only later
            # snapshots can produce meaningful locally-derived add/remove rows.
            for key in sorted(current_keys - previous_keys):
                row = unique[key]
                change_rows.append({
                    "snapshot_date": trade_date, "action": "add",
                    "sector_type": key[0], "sector_code": key[1],
                    "sector_name": row.get("sector_name", ""),
                    "stock_code": key[2], "stock_name": row.get("stock_name", ""),
                    "previous_snapshot": str(previous_path or ""),
                })
            previous_by_key = {
                (row.get("sector_type", ""), row.get("sector_code", ""), row.get("stock_code", "")): row
                for row in previous_rows
            }
            for key in sorted(previous_keys - current_keys):
                row = previous_by_key[key]
                change_rows.append({
                    "snapshot_date": trade_date, "action": "remove",
                    "sector_type": key[0], "sector_code": key[1],
                    "sector_name": row.get("sector_name", ""),
                    "stock_code": key[2], "stock_name": row.get("stock_name", ""),
                    "previous_snapshot": str(previous_path or ""),
                })
            changes_dir = self.data_dir / "members" / "changes"
            changes_path = changes_dir / f"weekly_changes_{iso_year}-W{iso_week:02d}.csv"
            if not changes_path.exists():
                _write_csv(changes_path, change_rows, [
                    "snapshot_date", "action", "sector_type", "sector_code",
                    "sector_name", "stock_code", "stock_name", "previous_snapshot",
                ])
            audit.update({
                "status": "PASS",
                "current_snapshot_file": str(weekly_path),
                "current_snapshot_rows": len(unique),
                "changes_file": str(changes_path),
                "changes_added": sum(row["action"] == "add" for row in change_rows),
                "changes_removed": sum(row["action"] == "remove" for row in change_rows),
                "change_log_source": "locally_derived_from_two_complete_weekly_snapshots",
            })
        self.report_dir.mkdir(parents=True, exist_ok=True)
        report_path = self.report_dir / f"{trade_date}_weekly_members.json"
        report_path.write_text(json.dumps(audit, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        audit["report_path"] = str(report_path)
        return audit
