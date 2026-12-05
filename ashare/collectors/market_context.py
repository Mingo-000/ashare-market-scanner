"""Eastmoney industry/concept history, vendor flow and current-member snapshots.

This is a complete business collector: fetch -> normalize -> validate -> persist.
It deliberately does not collect stock daily bars; those belong to the daily collector.
Current constituent data is stored as a dated snapshot and is never backfilled as
historical membership. Capital-flow fields are vendor-calculated estimates.
"""
from __future__ import annotations

import csv
import json
import math
import socket
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable
from urllib.parse import urlencode

import requests

from ashare.storage.paths import data_root, diagnostics_root

BJ = timezone(timedelta(hours=8))
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36",
    "Referer": "https://quote.eastmoney.com/",
}
FLOW_METHODOLOGY = (
    "Eastmoney vendor-calculated order-size classification; "
    "not exchange-confirmed institutional flow"
)
SECTOR_TYPES = (("industry", "m:90+t:2+f:!50"), ("concept", "m:90+t:3+f:!50"))
KLINE_FIELDS = [
    "trade_date", "source", "sector_type", "sector_code", "sector_name",
    "open", "close", "high", "low", "volume", "amount", "amplitude_pct",
    "change_pct", "change_amount", "turnover_rate", "source_timestamp", "collected_at",
    "snapshot_expected_count", "snapshot_received_count", "snapshot_complete", "collection_token",
]
FLOW_FIELDS = [
    "trade_date", "source", "sector_type", "sector_code", "sector_name",
    "main_net_inflow", "small_net_inflow", "medium_net_inflow",
    "large_net_inflow", "super_large_net_inflow", "main_net_inflow_pct",
    "flow_methodology", "collected_at",
    "snapshot_expected_count", "snapshot_received_count", "snapshot_complete", "collection_token",
]
MEMBER_FIELDS = [
    "snapshot_date", "source", "sector_type", "sector_code", "sector_name",
    "stock_code", "market", "stock_name", "historical_membership", "collected_at",
]
MASTER_FIELDS = [
    "source", "sector_type", "sector_code", "sector_name",
    "first_seen_at", "last_seen_at", "snapshot_date",
    "reported_total", "received", "unique_valid", "pages",
    "snapshot_complete", "collected_at",
    "membership_reported_total", "membership_received",
    "membership_unique_valid", "membership_complete",
]


def clist_url(fs: str, fields: str, page: int = 1, size: int = 1000) -> str:
    params = {
        "pn": page, "pz": size, "po": 1, "np": 1, "fltt": 2,
        "invt": 2, "fid": "f3", "fs": fs, "fields": fields,
    }
    return "https://push2.eastmoney.com/api/qt/clist/get?" + urlencode(params, safe=",:+!")


def history_url(secid: str, start: str, end: str) -> str:
    params = {
        "secid": secid, "klt": 101, "fqt": 0,
        "beg": start.replace("-", ""), "end": end.replace("-", ""),
        "fields1": "f1,f2,f3,f4,f5,f6",
        "fields2": "f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61",
    }
    return "https://push2his.eastmoney.com/api/qt/stock/kline/get?" + urlencode(params)


def flow_url(secid: str, start: str, end: str) -> str:
    params = {
        "secid": secid, "klt": 101, "lmt": 1000,
        "fields1": "f1,f2,f3,f7",
        "fields2": "f51,f52,f53,f54,f55,f56,f57",
    }
    return "https://push2his.eastmoney.com/api/qt/stock/fflow/daykline/get?" + urlencode(params)


def _finite_number(value: str) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def normalize_sector_kline(sector: dict, line: str, start: str, end: str, collected_at: str):
    parts = line.split(",")
    if len(parts) < 11:
        return None
    date = parts[0]
    try:
        datetime.strptime(date, "%Y-%m-%d")
    except ValueError:
        return None
    if date < start or date > end:
        return None
    values = [_finite_number(value) for value in parts[1:11]]
    if any(value is None for value in values):
        return None
    open_price, close, high, low, volume, amount, amplitude, change_pct, change_amount, turnover = values
    if (
        min(open_price, close, high, low) <= 0
        or high < low
        or not (low <= open_price <= high and low <= close <= high)
        or volume < 0 or amount < 0 or amplitude < 0 or turnover < 0
    ):
        return None
    return {
        "trade_date": date, "source": "eastmoney",
        "sector_type": sector["sector_type"], "sector_code": sector["sector_code"],
        "sector_name": sector["sector_name"], "open": parts[1], "close": parts[2],
        "high": parts[3], "low": parts[4], "volume": parts[5], "amount": parts[6],
        "amplitude_pct": parts[7], "change_pct": parts[8], "change_amount": parts[9],
        "turnover_rate": parts[10], "source_timestamp": None, "collected_at": collected_at,
    }


def normalize_sector_flow(sector: dict, line: str, start: str, end: str, collected_at: str):
    parts = line.split(",")
    if len(parts) < 6:
        return None
    date = parts[0]
    try:
        datetime.strptime(date, "%Y-%m-%d")
    except ValueError:
        return None
    if date < start or date > end:
        return None
    if any(_finite_number(value) is None for value in parts[1:6]):
        return None
    if len(parts) > 6 and parts[6].strip() and _finite_number(parts[6]) is None:
        return None
    return {
        "trade_date": date, "source": "eastmoney_vendor_calculated",
        "sector_type": sector["sector_type"], "sector_code": sector["sector_code"],
        "sector_name": sector["sector_name"], "main_net_inflow": parts[1],
        "small_net_inflow": parts[2], "medium_net_inflow": parts[3],
        "large_net_inflow": parts[4], "super_large_net_inflow": parts[5],
        "main_net_inflow_pct": parts[6] if len(parts) > 6 else "",
        "flow_methodology": FLOW_METHODOLOGY, "collected_at": collected_at,
    }


def _valid_stock_code(value):
    code = str(value or "").strip()
    return code if len(code) == 6 and code.isdigit() else None


def normalize_member(sector: dict, row: dict, snapshot_date: str, collected_at: str):
    code = _valid_stock_code(row.get("f12"))
    if code is None:
        return None
    return {
        "snapshot_date": snapshot_date, "source": "eastmoney_current_snapshot",
        "sector_type": sector["sector_type"], "sector_code": sector["sector_code"],
        "sector_name": sector["sector_name"], "stock_code": code,
        "market": row.get("f13", ""), "stock_name": str(row.get("f14") or "").strip(),
        "historical_membership": False, "collected_at": collected_at,
    }


def _write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


class MarketContextCollector:
    """Collect Eastmoney sector context with injectable transport for isolated tests."""

    def __init__(
        self,
        fetch_json: Callable[[str], dict] | None = None,
        sleep: Callable[[float], None] = time.sleep,
        data_dir: Path | None = None,
        report_dir: Path | None = None,
        clock: Callable[[], datetime] | None = None,
    ):
        socket.setdefaulttimeout(30)
        self.session = requests.Session()
        self.session.headers.update(HEADERS)
        self.fetch_json = fetch_json or self._fetch_json
        self.sleep = sleep
        self.clock = clock or (lambda: datetime.now(BJ))
        self.data_dir = Path(data_dir) if data_dir is not None else data_root() / "market_context" / "eastmoney_sectors"
        self.report_dir = Path(report_dir) if report_dir is not None else diagnostics_root() / "market-context-history"

    def _available_at(self) -> str:
        stamp = self.clock()
        if not isinstance(stamp, datetime) or stamp.tzinfo is None:
            raise ValueError("market-context response clock must return a timezone-aware datetime")
        return stamp.astimezone(BJ).isoformat(timespec="microseconds")

    def _fetch_json(self, url: str, attempts: int = 3) -> dict:
        last_error = None
        for attempt in range(attempts):
            try:
                response = self.session.get(url, timeout=25)
                response.raise_for_status()
                payload = response.json()
                if payload.get("rc", 0) not in (0, None):
                    raise RuntimeError("Eastmoney rc=" + str(payload.get("rc")))
                return payload
            except Exception as exc:
                last_error = repr(exc)
                if attempt + 1 < attempts:
                    self.sleep(min(1.5 * (attempt + 1), 8))
        raise RuntimeError(last_error)

    def get_sector_universe(self, snapshot_date: str, audit: dict) -> list[dict]:
        sectors = []
        for sector_type, fs in SECTOR_TYPES:
            first = self.fetch_json(clist_url(fs, "f12,f14", 1, 1000))
            data = first.get("data") or {}
            total = int(data.get("total") or 0)
            pages = max(1, (total + 999) // 1000)
            rows = list(data.get("diff") or [])
            for page in range(2, pages + 1):
                payload = self.fetch_json(clist_url(fs, "f12,f14", page, 1000))
                rows.extend((payload.get("data") or {}).get("diff") or [])
                self.sleep(0.15)
            universe_collected_at = self._available_at()
            seen = set()
            valid = []
            for row in rows:
                code = str(row.get("f12") or "").strip()
                name = str(row.get("f14") or "").strip()
                if not code or not name or code in seen:
                    continue
                seen.add(code)
                valid.append((code, name))
            snapshot_complete = bool(total > 0 and len(seen) == total)
            for code, name in valid:
                sectors.append({
                    "source": "eastmoney", "sector_type": sector_type,
                    "sector_code": code, "sector_name": name,
                    "first_seen_at": snapshot_date, "last_seen_at": snapshot_date,
                    "snapshot_date": snapshot_date,
                    "reported_total": total, "received": len(rows),
                    "unique_valid": len(seen), "pages": pages,
                    "snapshot_complete": snapshot_complete,
                    "collected_at": universe_collected_at,
                })
            audit["sector_universe"][sector_type] = {
                "reported_total": total, "received": len(rows),
                "unique_valid": len(seen), "pages": pages,
                "duplicate_or_invalid_count": max(0, len(rows) - len(seen)),
                "snapshot_complete": snapshot_complete,
                "collected_at": universe_collected_at,
            }
            if not snapshot_complete:
                audit["warnings"].append(
                    f"{sector_type} universe incomplete: expected {total}, got {len(seen)} unique valid rows"
                )
        return sectors

    def collect(
        self, start_date: str, end_date: str, trade_dates: list[str],
        now: datetime | None = None, snapshot_date: str | None = None,
    ) -> dict:
        now = now or datetime.now(BJ)
        if now.tzinfo is None:
            raise ValueError("market-context collection time must be timezone-aware")
        collection_started_at = now.astimezone(BJ).isoformat(timespec="microseconds")
        actual_collection_date = now.astimezone(BJ).date().isoformat()
        snapshot_date = snapshot_date or actual_collection_date
        if snapshot_date != actual_collection_date:
            raise ValueError("current constituent endpoint cannot be labelled as a historical membership snapshot")
        snapshot_token = now.astimezone(BJ).strftime("%H%M%S%f")
        audit = {
            "created_at": collection_started_at,
            "collection_started_at": collection_started_at,
            "period": {"start": start_date, "end": end_date},
            "source_policy": "Eastmoney is the primary trading-sector taxonomy; no index data is collected.",
            "existing_data_policy": "Never overwrite an existing sector, flow, membership or master file.",
            "warnings": [], "sector_universe": {}, "sector_master": {},
            "sector_daily": {}, "sector_capital_flow": {}, "sector_membership": {},
        }
        def save_audit():
            self.report_dir.mkdir(parents=True, exist_ok=True)
            report_path = self.report_dir / f"{snapshot_date}_{snapshot_token}.json"
            audit["report_path"] = str(report_path)
            report_path.write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")

        try:
            sectors = self.get_sector_universe(snapshot_date, audit)
        except Exception as exc:
            audit["sector_universe"]["status"] = "SOURCE_ERROR"
            audit["sector_universe"]["error"] = repr(exc)
            audit["sector_master"] = {"status": "SOURCE_ERROR", "persisted": False}
            audit["sector_daily"] = {"status": "NOT_ATTEMPTED"}
            audit["sector_capital_flow"] = {"status": "NOT_ATTEMPTED"}
            audit["sector_membership"] = {"status": "NOT_ATTEMPTED"}
            save_audit()
            return audit
        if not sectors:
            audit["sector_universe"]["status"] = "EMPTY"
            audit["sector_master"] = {"status": "EMPTY", "persisted": False}
            audit["sector_daily"] = {"status": "NOT_ATTEMPTED"}
            audit["sector_capital_flow"] = {"status": "NOT_ATTEMPTED"}
            audit["sector_membership"] = {"status": "NOT_ATTEMPTED"}
            save_audit()
            return audit
        audit["sector_universe"]["total_sectors"] = len(sectors)
        universe_complete = all(
            audit["sector_universe"].get(kind, {}).get("snapshot_complete", False)
            for kind in ("industry", "concept")
        )

        klines_by_date, flows_by_date = defaultdict(list), defaultdict(list)
        invalid_kline_by_date, invalid_flow_by_date = defaultdict(list), defaultdict(list)
        missing_kline, missing_flow, member_rows, member_errors = [], [], [], []
        member_seen, member_audit = set(), []
        for index, sector in enumerate(sectors, 1):
            secid = "90." + sector["sector_code"]
            try:
                payload = self.fetch_json(history_url(secid, start_date, end_date))
                response_collected_at = self._available_at()
                lines = (payload.get("data") or {}).get("klines") or []
                for line in lines:
                    row = normalize_sector_kline(sector, line, start_date, end_date, response_collected_at)
                    if row:
                        klines_by_date[row["trade_date"]].append(row)
                    else:
                        raw_date = line.split(",", 1)[0].strip()
                        try:
                            datetime.strptime(raw_date, "%Y-%m-%d")
                            in_range = start_date <= raw_date <= end_date
                        except ValueError:
                            in_range = True
                        if in_range:
                            invalid_kline_by_date[raw_date].append({
                                "sector_code": sector["sector_code"],
                                "reason": "INVALID_SCHEMA_OR_NUMERIC_OHLC",
                            })
                if not lines:
                    missing_kline.append(sector["sector_code"])
            except Exception as exc:
                missing_kline.append({"code": sector["sector_code"], "error": repr(exc)})
            try:
                payload = self.fetch_json(flow_url(secid, start_date, end_date))
                response_collected_at = self._available_at()
                lines = (payload.get("data") or {}).get("klines") or []
                for line in lines:
                    row = normalize_sector_flow(sector, line, start_date, end_date, response_collected_at)
                    if row:
                        flows_by_date[row["trade_date"]].append(row)
                    else:
                        raw_date = line.split(",", 1)[0].strip()
                        try:
                            datetime.strptime(raw_date, "%Y-%m-%d")
                            in_range = start_date <= raw_date <= end_date
                        except ValueError:
                            in_range = True
                        if in_range:
                            invalid_flow_by_date[raw_date].append({
                                "sector_code": sector["sector_code"],
                                "reason": "INVALID_SCHEMA_OR_NUMERIC_FLOW",
                            })
                if not lines:
                    missing_flow.append(sector["sector_code"])
            except Exception as exc:
                missing_flow.append({"code": sector["sector_code"], "error": repr(exc)})
            try:
                fs = "b:" + sector["sector_code"] + "+f:!50"
                first = self.fetch_json(clist_url(fs, "f12,f13,f14", 1, 1000))
                member_data = first.get("data") or {}
                total = int(member_data.get("total") or 0)
                rows = list(member_data.get("diff") or [])
                pages = max(1, (total + 999) // 1000)
                for page in range(2, pages + 1):
                    more = self.fetch_json(clist_url(fs, "f12,f13,f14", page, 1000))
                    rows.extend(((more.get("data") or {}).get("diff") or []))
                member_collected_at = self._available_at()
                member_codes = {
                    code for item in rows
                    if (code := _valid_stock_code(item.get("f12"))) is not None
                }
                member_complete = bool(total > 0 and len(member_codes) == total)
                if not member_complete:
                    member_errors.append({
                        "sector_type": sector["sector_type"],
                        "sector_code": sector["sector_code"],
                        "expected": total, "received": len(rows),
                        "unique_valid": len(member_codes), "pages": pages,
                    })
                for item in rows:
                    row = normalize_member(sector, item, snapshot_date, member_collected_at)
                    code = str((row or {}).get("stock_code") or "").strip()
                    key = (sector["sector_type"], sector["sector_code"], code)
                    if row and code and key not in member_seen:
                        member_seen.add(key)
                        member_rows.append(row)
                member_audit.append({
                    "sector_type": sector["sector_type"],
                    "sector_code": sector["sector_code"],
                    "reported_total": total, "received": len(rows),
                    "unique_valid": len(member_codes), "pages": pages,
                    "snapshot_complete": member_complete,
                })
            except Exception as exc:
                member_errors.append({
                    "sector_type": sector["sector_type"],
                    "sector_code": sector["sector_code"], "error": repr(exc),
                })
            if index % 25 == 0:
                print(f"Eastmoney sectors progress {index}/{len(sectors)}", flush=True)
            self.sleep(0.12)

        saved_kline = saved_flow = 0
        saved_partial_kline = saved_partial_flow = 0
        daily_coverage, flow_coverage = {}, {}
        expected_sector_codes = {
            kind: {row["sector_code"] for row in sectors if row["sector_type"] == kind}
            for kind in ("industry", "concept")
        }
        for date in trade_dates:
            kline_path = self.data_dir / "daily" / f"{date}.csv"
            flow_path = self.data_dir / "capital_flow" / f"{date}.csv"
            kline_rows = klines_by_date.get(date, [])
            flow_rows_for_date = flows_by_date.get(date, [])
            kline_codes = {row["sector_code"] for row in kline_rows}
            flow_codes = {row["sector_code"] for row in flow_rows_for_date}
            expected_codes = expected_sector_codes["industry"] | expected_sector_codes["concept"]
            reported_expected = sum(
                int(audit["sector_universe"].get(kind, {}).get("reported_total") or 0)
                for kind in ("industry", "concept")
            )
            invalid_kline_codes = sorted({
                item["sector_code"] for item in invalid_kline_by_date.get(date, [])
            })
            invalid_flow_codes = sorted({
                item["sector_code"] for item in invalid_flow_by_date.get(date, [])
            })
            daily_coverage[date] = {
                "reported_expected": reported_expected,
                "known_expected": len(expected_codes), "received": len(kline_codes),
                "missing_sector_codes": sorted(expected_codes - kline_codes),
                "invalid_sector_codes": invalid_kline_codes,
                "invalid_rows": len(invalid_kline_by_date.get(date, [])),
                "universe_complete": universe_complete,
                "complete": universe_complete and bool(expected_codes)
                    and kline_codes == expected_codes and not invalid_kline_codes,
            }
            flow_coverage[date] = {
                "reported_expected": reported_expected,
                "known_expected": len(expected_codes), "received": len(flow_codes),
                "missing_sector_codes": sorted(expected_codes - flow_codes),
                "invalid_sector_codes": invalid_flow_codes,
                "invalid_rows": len(invalid_flow_by_date.get(date, [])),
                "universe_complete": universe_complete,
                "complete": universe_complete and bool(expected_codes)
                    and flow_codes == expected_codes and not invalid_flow_codes,
            }
            for row in kline_rows:
                row.update({
                    "snapshot_expected_count": reported_expected,
                    "snapshot_received_count": len(kline_codes),
                    "snapshot_complete": daily_coverage[date]["complete"],
                    "collection_token": snapshot_token,
                })
            for row in flow_rows_for_date:
                row.update({
                    "snapshot_expected_count": reported_expected,
                    "snapshot_received_count": len(flow_codes),
                    "snapshot_complete": flow_coverage[date]["complete"],
                    "collection_token": snapshot_token,
                })
            if daily_coverage[date]["complete"] and not kline_path.exists():
                _write_csv(kline_path, sorted(kline_rows, key=lambda row: row["sector_code"]), KLINE_FIELDS)
                saved_kline += 1
            elif kline_rows and not daily_coverage[date]["complete"]:
                partial_path = self.data_dir / "daily" / f"{date}_partial_{snapshot_token}.csv"
                if not partial_path.exists():
                    _write_csv(partial_path, sorted(kline_rows, key=lambda row: row["sector_code"]), KLINE_FIELDS)
                    saved_partial_kline += 1
            if flow_coverage[date]["complete"] and not flow_path.exists():
                _write_csv(flow_path, sorted(flow_rows_for_date, key=lambda row: row["sector_code"]), FLOW_FIELDS)
                saved_flow += 1
            elif flow_rows_for_date and not flow_coverage[date]["complete"]:
                partial_flow_path = self.data_dir / "capital_flow" / f"{date}_partial_{snapshot_token}.csv"
                if not partial_flow_path.exists():
                    _write_csv(partial_flow_path, sorted(flow_rows_for_date, key=lambda row: row["sector_code"]), FLOW_FIELDS)
                    saved_partial_flow += 1

        member_path = self.data_dir / "members" / f"current_{snapshot_date}_{snapshot_token}.csv"
        if member_rows and not member_path.exists():
            _write_csv(member_path, member_rows, MEMBER_FIELDS)
        audit["sector_daily"] = {
            "sectors_total": len(sectors), "rows_total": sum(map(len, klines_by_date.values())),
            "dates_with_data": len(klines_by_date), "files_saved": saved_kline,
            "partial_files_saved": saved_partial_kline,
            "date_coverage": daily_coverage,
            "sectors_without_history": missing_kline,
            "invalid_rows_count": sum(len(rows) for rows in invalid_kline_by_date.values()),
            "invalid_rows_sample": [
                {"trade_date": date, **item}
                for date, rows in invalid_kline_by_date.items() for item in rows[:20]
            ][:100],
            "status": "PASS" if universe_complete and daily_coverage
                and all(x["complete"] for x in daily_coverage.values())
                and not any(invalid_kline_by_date.values()) else "PARTIAL",
        }
        audit["sector_capital_flow"] = {
            "rows_total": sum(map(len, flows_by_date.values())),
            "dates_with_data": len(flows_by_date), "files_saved": saved_flow,
            "partial_files_saved": saved_partial_flow,
            "date_coverage": flow_coverage,
            "sectors_without_flow": missing_flow,
            "invalid_rows_count": sum(len(rows) for rows in invalid_flow_by_date.values()),
            "invalid_rows_sample": [
                {"trade_date": date, **item}
                for date, rows in invalid_flow_by_date.items() for item in rows[:20]
            ][:100],
            "status": "PASS" if universe_complete and flow_coverage
                and all(x["complete"] for x in flow_coverage.values())
                and not any(invalid_flow_by_date.values()) else "PARTIAL",
            "methodology": "Vendor-calculated order-size flow; not actual institutional ownership flow",
        }
        member_complete_count = sum(1 for item in member_audit if item["snapshot_complete"])
        member_audit_by_key = {
            (item["sector_type"], item["sector_code"]): item for item in member_audit
        }
        for sector in sectors:
            member_meta = member_audit_by_key.get((sector["sector_type"], sector["sector_code"]), {})
            sector["membership_reported_total"] = member_meta.get("reported_total")
            sector["membership_received"] = member_meta.get("received")
            sector["membership_unique_valid"] = member_meta.get("unique_valid")
            sector["membership_complete"] = member_meta.get("snapshot_complete", False)
        master = self.data_dir / f"sector_master_snapshot_{snapshot_date}_{snapshot_token}.csv"
        if sectors and not master.exists():
            _write_csv(master, sectors, MASTER_FIELDS)
            audit["sector_master"]["persisted"] = True
        else:
            audit["sector_master"]["persisted"] = False
        audit["sector_master"]["snapshot_file"] = str(master)
        audit["sector_master"]["status"] = "PASS" if universe_complete else "PARTIAL"
        audit["sector_membership"] = {
            "sectors_total": len(sectors),
            "sectors_with_member_snapshot": len(member_audit),
            "sectors_complete": member_complete_count,
            "sectors_incomplete": max(0, len(sectors) - member_complete_count),
            "current_snapshot_rows": len(member_rows),
            "current_snapshot_file": str(member_path),
            "current_snapshot_errors": member_errors,
            "status": "PASS" if universe_complete and len(member_audit) == len(sectors) and member_complete_count == len(sectors) else "PARTIAL",
            "historical_membership_backfill": "NOT_AVAILABLE_FROM_CURRENT_EASTMONEY_CONSTITUENT_ENDPOINT",
            "warning": "Current membership snapshot is not historical membership and must not be backfilled into prior dates.",
        }
        save_audit()
        return audit


def collect_market_context(start_date: str, end_date: str, trade_dates: list[str]) -> dict:
    """Convenience entry point. Caller supplies the authoritative trading calendar."""
    return MarketContextCollector().collect(start_date, end_date, trade_dates)

