"""Eastmoney industry/concept history, vendor flow and current-member snapshots.

This is a complete business collector: fetch -> normalize -> validate -> persist.
It deliberately does not collect stock daily bars; those belong to the daily collector.
Current constituent data is stored as a dated snapshot and is never backfilled as
historical membership. Capital-flow fields are vendor-calculated estimates.
"""
from __future__ import annotations

import csv
import json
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
    "change_pct", "change_amount", "turnover_rate", "source_timestamp", "collected_at", "snapshot_version",
]
FLOW_FIELDS = [
    "trade_date", "source", "sector_type", "sector_code", "sector_name",
    "main_net_inflow", "small_net_inflow", "medium_net_inflow",
    "large_net_inflow", "super_large_net_inflow", "main_net_inflow_pct",
    "flow_methodology", "collected_at", "snapshot_version",
]
MEMBER_FIELDS = [
    "snapshot_date", "source", "sector_type", "sector_code", "sector_name",
    "stock_code", "market", "stock_name", "historical_membership", "collected_at", "snapshot_version",
]
MASTER_FIELDS = [
    "source", "sector_type", "sector_code", "sector_name",
    "first_seen_at", "last_seen_at", "snapshot_date", "snapshot_version",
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


def normalize_sector_kline(sector: dict, line: str, start: str, end: str, collected_at: str, snapshot_version: str | None = None):
    parts = line.split(",")
    if len(parts) < 11:
        return None
    date = parts[0]
    if date < start or date > end:
        return None
    return {
        "trade_date": date, "source": "eastmoney",
        "sector_type": sector["sector_type"], "sector_code": sector["sector_code"],
        "sector_name": sector["sector_name"], "open": parts[1], "close": parts[2],
        "high": parts[3], "low": parts[4], "volume": parts[5], "amount": parts[6],
        "amplitude_pct": parts[7], "change_pct": parts[8], "change_amount": parts[9],
        "turnover_rate": parts[10], "source_timestamp": None, "collected_at": collected_at,
        "snapshot_version": snapshot_version or "",
    }


def normalize_sector_flow(sector: dict, line: str, start: str, end: str, collected_at: str, snapshot_version: str | None = None):
    parts = line.split(",")
    if len(parts) < 6:
        return None
    date = parts[0]
    if date < start or date > end:
        return None
    return {
        "trade_date": date, "source": "eastmoney_vendor_calculated",
        "sector_type": sector["sector_type"], "sector_code": sector["sector_code"],
        "sector_name": sector["sector_name"], "main_net_inflow": parts[1],
        "small_net_inflow": parts[2], "medium_net_inflow": parts[3],
        "large_net_inflow": parts[4], "super_large_net_inflow": parts[5],
        "main_net_inflow_pct": parts[6] if len(parts) > 6 else "",
        "flow_methodology": FLOW_METHODOLOGY, "collected_at": collected_at,
        "snapshot_version": snapshot_version or "",
    }


def normalize_member(sector: dict, row: dict, snapshot_date: str, collected_at: str, snapshot_version: str | None = None):
    code = row.get("f12")
    return {
        "snapshot_date": snapshot_date, "source": "eastmoney_current_snapshot",
        "sector_type": sector["sector_type"], "sector_code": sector["sector_code"],
        "sector_name": sector["sector_name"], "stock_code": code,
        "market": row.get("f13", ""), "stock_name": row.get("f14", ""),
        "historical_membership": False, "collected_at": collected_at,
        "snapshot_version": snapshot_version or "",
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
    ):
        socket.setdefaulttimeout(30)
        self.session = requests.Session()
        self.session.headers.update(HEADERS)
        self.fetch_json = fetch_json or self._fetch_json
        self.sleep = sleep
        self.data_dir = Path(data_dir) if data_dir is not None else data_root() / "market_context" / "eastmoney_sectors"
        self.report_dir = Path(report_dir) if report_dir is not None else diagnostics_root() / "market-context-history"

    def _fetch_json(self, url: str, attempts: int = 4) -> dict:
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
            seen = set()
            for row in rows:
                code, name = row.get("f12"), row.get("f14")
                if not code or not name or code in seen:
                    continue
                seen.add(code)
                sectors.append({
                    "source": "eastmoney", "sector_type": sector_type,
                    "sector_code": code, "sector_name": name,
                    "first_seen_at": snapshot_date, "last_seen_at": snapshot_date,
                    "snapshot_date": snapshot_date,
                })
            audit["sector_universe"][sector_type] = {
                "reported_total": total, "received": len(rows),
                "unique_valid": len(seen), "pages": pages,
            }
            if total and len(seen) < total:
                audit["warnings"].append(
                    f"{sector_type} list short: expected {total}, got {len(seen)}"
                )
        return sectors

    def collect(
        self,
        start_date: str,
        end_date: str,
        trade_dates: list[str],
        now: datetime | None = None,
        snapshot_version: str | None = None,
    ) -> dict:
        if snapshot_version is not None and snapshot_version not in {"0926", "1440", "1530"}:
            raise ValueError(f"Unsupported market-context snapshot version: {snapshot_version}")
        now = now or datetime.now(BJ)
        snapshot_date = start_date if snapshot_version else now.date().isoformat()
        collected_at = now.isoformat()
        version_suffix = f"_{snapshot_version}" if snapshot_version else ""
        audit = {
            "created_at": collected_at, "snapshot_version": snapshot_version or "HISTORICAL",
            "period": {"start": start_date, "end": end_date},
            "source_policy": "Eastmoney is the primary trading-sector taxonomy; no index data is collected.",
            "existing_data_policy": (
                "Replace only the same named intraday snapshot version; preserve all other versions."
                if snapshot_version else
                "Never overwrite an existing sector, flow, membership or master file."
            ),
            "warnings": [], "sector_universe": {}, "sector_master": {},
            "sector_daily": {}, "sector_capital_flow": {}, "sector_membership": {},
        }
        sectors = self.get_sector_universe(snapshot_date, audit)
        if not sectors:
            raise RuntimeError("Eastmoney returned no industry/concept sectors")
        audit["sector_universe"]["total_sectors"] = len(sectors)

        for sector in sectors:
            sector["snapshot_version"] = snapshot_version or ""
        master = self.data_dir / f"sector_master_snapshot_{snapshot_date}{version_suffix}.csv"
        if snapshot_version or not master.exists():
            _write_csv(master, sectors, MASTER_FIELDS)
            audit["sector_master"]["persisted"] = True
        else:
            audit["sector_master"]["persisted"] = False

        klines_by_date, flows_by_date = defaultdict(list), defaultdict(list)
        missing_kline, missing_flow, member_rows, member_errors = [], [], [], []
        for index, sector in enumerate(sectors, 1):
            secid = "90." + sector["sector_code"]
            try:
                payload = self.fetch_json(history_url(secid, start_date, end_date))
                lines = (payload.get("data") or {}).get("klines") or []
                for line in lines:
                    row = normalize_sector_kline(sector, line, start_date, end_date, collected_at, snapshot_version)
                    if row:
                        klines_by_date[row["trade_date"]].append(row)
                if not lines:
                    missing_kline.append(sector["sector_code"])
            except Exception as exc:
                missing_kline.append({"code": sector["sector_code"], "error": repr(exc)})
            try:
                payload = self.fetch_json(flow_url(secid, start_date, end_date))
                lines = (payload.get("data") or {}).get("klines") or []
                for line in lines:
                    row = normalize_sector_flow(sector, line, start_date, end_date, collected_at, snapshot_version)
                    if row:
                        flows_by_date[row["trade_date"]].append(row)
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
                if total and len(rows) < total:
                    member_errors.append({
                        "sector_code": sector["sector_code"], "expected": total, "received": len(rows)
                    })
                for item in rows:
                    row = normalize_member(sector, item, snapshot_date, collected_at, snapshot_version)
                    if row:
                        member_rows.append(row)
            except Exception as exc:
                member_errors.append({"sector_code": sector["sector_code"], "error": repr(exc)})
            if index % 25 == 0:
                print(f"Eastmoney sectors progress {index}/{len(sectors)}", flush=True)
            self.sleep(0.12)

        saved_kline = saved_flow = 0
        for date in trade_dates:
            kline_path = self.data_dir / "daily" / f"{date}{version_suffix}.csv"
            flow_path = self.data_dir / "capital_flow" / f"{date}{version_suffix}.csv"
            if snapshot_version or (not kline_path.exists() and klines_by_date.get(date)):
                _write_csv(kline_path, sorted(klines_by_date.get(date, []), key=lambda row: row["sector_code"]), KLINE_FIELDS)
                saved_kline += 1
            if snapshot_version or (not flow_path.exists() and flows_by_date.get(date)):
                _write_csv(flow_path, sorted(flows_by_date.get(date, []), key=lambda row: row["sector_code"]), FLOW_FIELDS)
                saved_flow += 1

        member_path = self.data_dir / "members" / f"current_{snapshot_date}{version_suffix}.csv"
        if snapshot_version or (member_rows and not member_path.exists()):
            _write_csv(member_path, member_rows, MEMBER_FIELDS)
        audit["sector_daily"] = {
            "sectors_total": len(sectors), "rows_total": sum(map(len, klines_by_date.values())),
            "dates_with_data": len(klines_by_date), "files_saved": saved_kline,
            "sectors_without_history": missing_kline,
            "status": "PASS" if not missing_kline else "PARTIAL",
        }
        audit["sector_capital_flow"] = {
            "rows_total": sum(map(len, flows_by_date.values())),
            "dates_with_data": len(flows_by_date), "files_saved": saved_flow,
            "sectors_without_flow": missing_flow,
            "status": "PASS" if not missing_flow else "PARTIAL",
            "methodology": "Vendor-calculated order-size flow; not actual institutional ownership flow",
        }
        audit["sector_membership"] = {
            "current_snapshot_rows": len(member_rows),
            "current_snapshot_file": str(member_path),
            "current_snapshot_errors": member_errors,
            "historical_membership_backfill": "NOT_AVAILABLE_FROM_CURRENT_EASTMONEY_CONSTITUENT_ENDPOINT",
            "warning": "Current membership snapshot is not historical membership and must not be backfilled into prior dates.",
        }
        self.report_dir.mkdir(parents=True, exist_ok=True)
        report_path = self.report_dir / f"{snapshot_date}{version_suffix}.json"
        report_path.write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")
        audit["report_path"] = str(report_path)
        return audit


    def collect_snapshot(
        self,
        snapshot_version: str,
        trade_date: str | None = None,
        now: datetime | None = None,
    ) -> dict:
        """Collect one of the three named daily market-context snapshots."""
        if snapshot_version not in {"0926", "1440", "1530"}:
            raise ValueError("snapshot_version must be one of: 0926, 1440, 1530")
        now = now or datetime.now(BJ)
        trade_date = trade_date or now.date().isoformat()
        return self.collect(
            trade_date, trade_date, [trade_date],
            now=now, snapshot_version=snapshot_version,
        )



def collect_market_context(start_date: str, end_date: str, trade_dates: list[str]) -> dict:
    """Convenience entry point. Caller supplies the authoritative trading calendar."""
    return MarketContextCollector().collect(start_date, end_date, trade_dates)


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Collect a named daily market-context snapshot.")
    parser.add_argument("--snapshot-version", required=True, choices=("0926", "1440", "1530"))
    parser.add_argument("--trade-date", default=None)
    args = parser.parse_args()
    result = MarketContextCollector().collect_snapshot(
        args.snapshot_version, trade_date=args.trade_date
    )
    print(json.dumps({
        "snapshot_version": result.get("snapshot_version"),
        "sector_daily": result.get("sector_daily"),
        "sector_capital_flow": result.get("sector_capital_flow"),
        "sector_membership": result.get("sector_membership"),
        "report_path": result.get("report_path"),
    }, ensure_ascii=False, indent=2), flush=True)
    return 0 if (
        result.get("sector_daily", {}).get("status") == "PASS"
        and result.get("sector_capital_flow", {}).get("status") == "PASS"
    ) else 2


if __name__ == "__main__":
    raise SystemExit(main())
