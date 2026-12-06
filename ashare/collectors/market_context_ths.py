"""THS industry/concept market-context collector.

Source: Tonghuashun (10jqka). This module collects board index daily bars and
current constituent snapshots only; current members are never backfilled as
historical membership. No sector capital-flow data is collected.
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
import requests
from bs4 import BeautifulSoup

from ashare.storage.paths import data_root, diagnostics_root

BJ = timezone(timedelta(hours=8))
KLINE_FIELDS = [
    "trade_date", "source", "sector_type", "sector_code", "sector_name",
    "open", "close", "high", "low", "volume", "amount", "amplitude_pct",
    "change_pct", "change_amount", "turnover_rate", "source_timestamp",
    "collected_at", "snapshot_version",
]
MEMBER_FIELDS = [
    "snapshot_date", "source", "sector_type", "sector_code", "sector_name",
    "stock_code", "market", "stock_name", "historical_membership",
    "collected_at", "snapshot_version",
]
MASTER_FIELDS = [
    "source", "sector_type", "sector_code", "sector_name",
    "first_seen_at", "last_seen_at", "snapshot_date", "snapshot_version",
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


class MarketContextCollector:
    """Collect THS board taxonomy, index bars and current constituent snapshots."""

    def __init__(
        self,
        data_dir: Path | None = None,
        report_dir: Path | None = None,
        sleep=time.sleep,
        ak_module=None,
        session=None,
    ):
        self.data_dir = Path(data_dir) if data_dir is not None else (
            data_root() / "market_context" / "ths_sectors"
        )
        self.report_dir = Path(report_dir) if report_dir is not None else (
            diagnostics_root() / "market-context-history"
        )
        self.sleep = sleep
        self.ak = ak_module
        self.session = session or requests.Session()
        self.session.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 Chrome/131.0 Safari/537.36"
            ),
            "Referer": "https://q.10jqka.com.cn/",
        })
        self._v_code = None

    def _ak(self):
        if self.ak is None:
            import akshare as ak
            self.ak = ak
        return self.ak

    def _get_v_code(self) -> str:
        if self._v_code:
            return self._v_code
        # Use AKShare's bundled, maintained THS JavaScript challenge function.
        from akshare.datasets import get_ths_js
        import py_mini_racer

        with open(get_ths_js("ths.js"), encoding="utf-8") as handle:
            js = handle.read()
        runtime = py_mini_racer.MiniRacer()
        runtime.eval(js)
        self._v_code = str(runtime.call("v"))
        return self._v_code

    def _ths_headers(self) -> dict:
        return {
            "User-Agent": self.session.headers["User-Agent"],
            "Referer": "https://q.10jqka.com.cn/",
            "Cookie": f"v={self._get_v_code()}",
        }

    def _retry(self, operation):
        last_error = None
        for attempt in range(3):
            try:
                return operation()
            except Exception as exc:
                last_error = exc
                if attempt < 2:
                    self.sleep(1.5 * (attempt + 1))
        raise RuntimeError(repr(last_error))

    def get_sector_universe(self, snapshot_date: str, audit: dict) -> list[dict]:
        # The taxonomy is stable within a trading day; all intraday snapshots
        # reuse one dated master rather than requesting both lists repeatedly.
        master_path = self.data_dir / f"sector_master_snapshot_{snapshot_date}.csv"
        if master_path.is_file():
            cached = pd.read_csv(master_path, dtype=str, keep_default_na=False)
            required = {"sector_type", "sector_code", "sector_name"}
            if required.issubset(cached.columns) and not cached.empty:
                sectors = cached.to_dict("records")
                keys = {(row["sector_type"], row["sector_code"]) for row in sectors}
                sector_types = {row["sector_type"] for row in sectors}
                complete_rows = all(
                    row["sector_type"] in {"industry", "concept"}
                    and bool(row["sector_code"]) and bool(row["sector_name"])
                    for row in sectors
                )
                if len(keys) == len(sectors) and sector_types == {"industry", "concept"} and complete_rows:
                    audit["sector_universe"]["cache_hit"] = True
                    audit["sector_universe"]["total_sectors"] = len(sectors)
                    audit["sector_universe"]["industry"] = sum(row["sector_type"] == "industry" for row in sectors)
                    audit["sector_universe"]["concept"] = sum(row["sector_type"] == "concept" for row in sectors)
                    return sectors

        ak = self._ak()
        sectors = []
        for sector_type, function in (
            ("industry", ak.stock_board_industry_name_ths),
            ("concept", ak.stock_board_concept_name_ths),
        ):
            frame = self._retry(function)
            if frame is None or frame.empty or not {"name", "code"}.issubset(frame.columns):
                raise RuntimeError(f"THS {sector_type} list returned an empty/invalid schema")
            seen = set()
            valid = []
            for item in frame[["name", "code"]].to_dict("records"):
                code, name = _as_text(item["code"]), _as_text(item["name"])
                if not code or not name or code in seen:
                    continue
                seen.add(code)
                valid.append({
                    "source": "ths", "sector_type": sector_type,
                    "sector_code": code, "sector_name": name,
                    "first_seen_at": snapshot_date, "last_seen_at": snapshot_date,
                    "snapshot_date": snapshot_date,
                })
            if not valid:
                raise RuntimeError(f"THS {sector_type} list has no valid rows")
            audit["sector_universe"][sector_type] = {
                "reported_total": len(frame), "received": len(frame),
                "unique_valid": len(valid), "pages": 1,
            }
            sectors.extend(valid)
        _write_csv(master_path, sectors, MASTER_FIELDS)
        audit["sector_universe"]["cache_hit"] = False
        audit["sector_universe"]["total_sectors"] = len(sectors)
        return sectors

    def _index_frame(self, sector: dict, start_date: str, end_date: str) -> pd.DataFrame:
        ak = self._ak()
        # Include two weeks of look-back so the first requested trading day's
        # change is calculated against a real previous THS close.
        history_start = (pd.Timestamp(start_date) - pd.Timedelta(days=14)).strftime("%Y%m%d")
        start, end = history_start, end_date.replace("-", "")
        if sector["sector_type"] == "industry":
            frame = ak.stock_board_industry_index_ths(
                symbol=sector["sector_name"], start_date=start, end_date=end
            )
        else:
            frame = ak.stock_board_concept_index_ths(
                symbol=sector["sector_name"], start_date=start, end_date=end
            )
        if frame is None or frame.empty:
            return pd.DataFrame()
        required = ["日期", "开盘价", "最高价", "最低价", "收盘价", "成交量", "成交额"]
        missing = [column for column in required if column not in frame.columns]
        if missing:
            raise ValueError(f"THS index schema missing columns: {missing}")
        result = frame[required].copy()
        result["trade_date"] = pd.to_datetime(result["日期"], errors="coerce").dt.strftime("%Y-%m-%d")
        result = result.dropna(subset=["trade_date"])
        result = result[(result["trade_date"] >= pd.Timestamp(history_start).strftime("%Y-%m-%d")) & (result["trade_date"] <= end_date)]
        for column in required[1:]:
            result[column] = pd.to_numeric(result[column], errors="coerce")
        return result.sort_values("trade_date").reset_index(drop=True)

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
        for index, sector in enumerate(sectors, 1):
            try:
                members = self._retry(lambda sector=sector: self._members(sector))
                if not members:
                    errors.append({"sector_code": sector["sector_code"], "error": "THS returned no constituents"})
                    continue
                for row in members:
                    row.update({
                        "snapshot_date": trade_date,
                        "collected_at": now.isoformat(),
                        "snapshot_version": "WEEKLY",
                        "historical_membership": False,
                    })
                rows.extend(members)
                audit["sectors_fetched"] += 1
            except Exception as exc:
                errors.append({"sector_code": sector["sector_code"], "error": repr(exc)})
            if index % 25 == 0:
                print(f"THS weekly members progress {index}/{len(sectors)}", flush=True)
            self.sleep(0.12)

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
            audit.update({
                "status": "PASS",
                "current_snapshot_file": str(weekly_path),
                "current_snapshot_rows": len(unique),
            })
        self.report_dir.mkdir(parents=True, exist_ok=True)
        report_path = self.report_dir / f"{trade_date}_weekly_members.json"
        report_path.write_text(json.dumps(audit, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        audit["report_path"] = str(report_path)
        return audit

    def collect(
        self,
        start_date: str,
        end_date: str,
        trade_dates: list[str],
        now: datetime | None = None,
        snapshot_version: str | None = None,
        collect_members: bool = True,
    ) -> dict:
        if snapshot_version is not None and snapshot_version not in {"0926", "1440", "1530"}:
            raise ValueError(f"Unsupported market-context snapshot version: {snapshot_version}")
        now = now or datetime.now(BJ)
        snapshot_date = start_date if snapshot_version else now.date().isoformat()
        collected_at = now.isoformat()
        suffix = f"_{snapshot_version}" if snapshot_version else ""
        audit = {
            "created_at": collected_at,
            "snapshot_version": snapshot_version or "HISTORICAL",
            "period": {"start": start_date, "end": end_date},
            "source_policy": "Tonghuashun (10jqka) industry/concept taxonomy and board index data.",
            "existing_data_policy": (
                "Replace only the same named intraday snapshot version; preserve all other versions."
                if snapshot_version else
                "Never overwrite an existing sector, membership or master file."
            ),
            "warnings": [],
            "sector_universe": {},
            "sector_master": {},
            "sector_daily": {},
            "sector_membership": {},
        }
        sectors = self.get_sector_universe(snapshot_date, audit)
        audit["sector_universe"]["total_sectors"] = len(sectors)
        for sector in sectors:
            sector["snapshot_version"] = snapshot_version or ""

        # Taxonomy is cached by collection date. All intraday versions read
        # the latest completed weekly membership snapshot; only index bars
        # remain version-specific.
        master = self.data_dir / f"sector_master_snapshot_{snapshot_date}.csv"
        audit["sector_master"] = {"path": str(master), "shared_daily_snapshot": True}

        member_path = self.data_dir / "members" / f"current_{snapshot_date}.csv"
        member_rows = []
        cached_member_keys = set()
        if collect_members:
            if member_path.is_file():
                cached_frame = pd.read_csv(member_path, dtype=str, keep_default_na=False)
                if {"sector_type", "sector_code", "stock_code"}.issubset(cached_frame.columns):
                    member_rows = cached_frame.to_dict("records")
            else:
                cached_path, cached_rows = self._latest_members_snapshot()
                if cached_path is not None:
                    member_path, member_rows = cached_path, cached_rows
        else:
            cached_path, cached_rows = self._latest_members_snapshot()
            if cached_path is not None:
                member_path, member_rows = cached_path, cached_rows
        cached_member_keys = {
            (row["sector_type"], row["sector_code"]) for row in member_rows
            if row.get("sector_type") and row.get("sector_code")
        }
        klines_by_date: dict[str, list[dict]] = {}
        missing_kline = []
        member_errors = []
        fetched_member_keys = set()
        reused_member_keys = set(cached_member_keys)
        for index, sector in enumerate(sectors, 1):
            try:
                frame = self._retry(lambda: self._index_frame(sector, start_date, end_date))
                if frame.empty:
                    missing_kline.append(sector["sector_code"])
                else:
                    previous_close = None
                    for item in frame.to_dict("records"):
                        close = item.get("收盘价")
                        open_price = item.get("开盘价")
                        high = item.get("最高价")
                        low = item.get("最低价")
                        volume = item.get("成交量")
                        amount = item.get("成交额")
                        if any(pd.isna(x) for x in (close, open_price, high, low, volume, amount)):
                            missing_kline.append({
                                "code": sector["sector_code"],
                                "date": item["trade_date"],
                                "error": "null OHLCV",
                            })
                            previous_close = close
                            continue
                        change_pct = (
                            (close / previous_close - 1) * 100
                            if previous_close is not None and previous_close > 0 else None
                        )
                        change_amount = close - previous_close if previous_close is not None else None
                        amplitude = (
                            (high - low) / previous_close * 100
                            if previous_close is not None and previous_close > 0 else None
                        )
                        row = {
                            "trade_date": item["trade_date"], "source": "ths",
                            "sector_type": sector["sector_type"],
                            "sector_code": sector["sector_code"],
                            "sector_name": sector["sector_name"],
                            "open": open_price, "close": close, "high": high, "low": low,
                            "volume": volume, "amount": amount,
                            "amplitude_pct": amplitude, "change_pct": change_pct,
                            "change_amount": change_amount, "turnover_rate": None,
                            "source_timestamp": None, "collected_at": collected_at,
                            "snapshot_version": snapshot_version or "",
                        }
                        klines_by_date.setdefault(item["trade_date"], []).append(row)
                        previous_close = close
            except Exception as exc:
                missing_kline.append({"code": sector["sector_code"], "error": repr(exc)})

            sector_key = (sector["sector_type"], sector["sector_code"])
            if collect_members and sector_key not in cached_member_keys:
                try:
                    rows = self._retry(lambda: self._members(sector))
                    for row in rows:
                        row.update({
                            "snapshot_date": snapshot_date, "collected_at": collected_at,
                            "snapshot_version": "",
                        })
                        member_rows.append(row)
                    if rows:
                        fetched_member_keys.add(sector_key)
                    else:
                        member_errors.append({
                            "sector_code": sector["sector_code"],
                            "error": "THS current constituent table returned no rows",
                        })
                except Exception as exc:
                    member_errors.append({"sector_code": sector["sector_code"], "error": repr(exc)})

            if index % 25 == 0:
                print(f"THS sectors progress {index}/{len(sectors)}", flush=True)
            self.sleep(0.12)

        saved_kline = 0
        for date in trade_dates:
            path = self.data_dir / "daily" / f"{date}{suffix}.csv"
            if snapshot_version or (not path.exists() and klines_by_date.get(date)):
                _write_csv(
                    path,
                    sorted(klines_by_date.get(date, []), key=lambda row: (row["sector_type"], row["sector_code"])),
                    KLINE_FIELDS,
                )
                saved_kline += 1

        # Persist a single dated constituent snapshot shared by all intraday
        # versions. Existing rows are retained; only newly fetched sectors append.
        if collect_members and fetched_member_keys:
            unique_members = {}
            for row in member_rows:
                key = (row.get("sector_type", ""), row.get("sector_code", ""), row.get("stock_code", ""))
                unique_members[key] = row
            _write_csv(member_path, list(unique_members.values()), MEMBER_FIELDS)
        expected_member_keys = {(row["sector_type"], row["sector_code"]) for row in sectors}
        present_member_keys = {
            (row.get("sector_type", ""), row.get("sector_code", "")) for row in member_rows
        }
        missing_member_keys = expected_member_keys - present_member_keys
        for sector_type, sector_code in sorted(missing_member_keys):
            if not any(item.get("sector_code") == sector_code for item in member_errors):
                member_errors.append({"sector_code": sector_code, "error": "No cached or newly fetched members"})
        audit["sector_daily"] = {
            "sectors_total": len(sectors),
            "rows_total": sum(map(len, klines_by_date.values())),
            "dates_with_data": len(klines_by_date),
            "files_saved": saved_kline,
            "sectors_without_history": missing_kline,
            "status": "PASS" if not missing_kline else "PARTIAL",
        }
        audit["sector_membership"] = {
            "current_snapshot_rows": len(member_rows),
            "current_snapshot_file": str(member_path),
            "shared_weekly_snapshot": True,
            "cache_hit": bool(reused_member_keys),
            "sectors_reused": len(reused_member_keys),
            "sectors_fetched": len(fetched_member_keys),
            "sectors_missing": len(missing_member_keys),
            "current_snapshot_errors": member_errors,
            "historical_membership_backfill": "NOT_AVAILABLE_FROM_CURRENT_THS_CONSTITUENT_ENDPOINT",
            "warning": "Current membership snapshot is not historical membership and must not be backfilled into prior dates.",
        }
        self.report_dir.mkdir(parents=True, exist_ok=True)
        report_path = self.report_dir / f"{snapshot_date}{suffix}.json"
        report_path.write_text(json.dumps(audit, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        audit["report_path"] = str(report_path)
        return audit

    def collect_snapshot(
        self,
        snapshot_version: str,
        trade_date: str | None = None,
        now: datetime | None = None,
    ) -> dict:
        if snapshot_version not in {"0926", "1440", "1530"}:
            raise ValueError("snapshot_version must be one of: 0926, 1440, 1530")
        now = now or datetime.now(BJ)
        trade_date = trade_date or now.date().isoformat()
        return self.collect(
            trade_date, trade_date, [trade_date], now=now,
            snapshot_version=snapshot_version, collect_members=False,
        )


def collect_market_context(start_date: str, end_date: str, trade_dates: list[str]) -> dict:
    return MarketContextCollector().collect(start_date, end_date, trade_dates)


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Collect a named THS market-context snapshot.")
    parser.add_argument("--snapshot-version", required=True, choices=("0926", "1440", "1530"))
    parser.add_argument("--trade-date", default=None)
    args = parser.parse_args()
    result = MarketContextCollector().collect_snapshot(args.snapshot_version, trade_date=args.trade_date)
    print(json.dumps({
        "snapshot_version": result.get("snapshot_version"),
        "sector_daily": result.get("sector_daily"),
        "sector_membership": result.get("sector_membership"),
        "report_path": result.get("report_path"),
    }, ensure_ascii=False, indent=2, default=str), flush=True)
    return 0 if result.get("sector_daily", {}).get("status") == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
