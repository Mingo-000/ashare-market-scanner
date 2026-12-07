"""Historical daily OHLCV collection for Sina industry/concept boards.

Separate from intraday snapshots and constituent refresh. Reads the existing
Sina board master; never refreshes membership or collects capital-flow data.
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import shutil
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from ashare.collectors.market_context_sina import (
    SinaClient, _json_payload, _number, _read_csv, _write_csv,
    MarketConstituentsCollector,
)
from ashare.storage.paths import data_root, diagnostics_root

BJ = timezone(timedelta(hours=8))
SINA_KLINE_URL = (
    "https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/"
    "CN_MarketData.getKLineData"
)
HISTORY_FIELDS = [
    "date", "source", "sector_type", "sector_code", "sector_name",
    "open", "high", "low", "close", "volume", "amount",
    "volume_unit", "amount_unit", "collected_at",
]


def _date(value):
    raw = str(value or "").strip()
    for fmt in ("%Y-%m-%d", "%Y%m%d", "%Y/%m/%d"):
        try:
            return datetime.strptime(raw[:10], fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Invalid Sina K-line date: {value!r}")


def normalize_sina_kline(payload, start_date, end_date):
    start, end = date.fromisoformat(start_date), date.fromisoformat(end_date)
    if start > end:
        raise ValueError("start_date must not be later than end_date")
    if isinstance(payload, dict):
        payload = payload.get("data", payload.get("items", payload.get("result")))
    if not isinstance(payload, list) or not payload:
        raise ValueError("Sina historical K-line response is not a non-empty list")
    rows, seen = [], set()
    for raw in payload:
        if not isinstance(raw, dict):
            raise ValueError("Sina historical K-line row is not an object")
        trade_date = _date(raw.get("day") or raw.get("date") or raw.get("trade_date"))
        if not start <= trade_date <= end:
            continue
        key = trade_date.isoformat()
        if key in seen:
            raise ValueError(f"Duplicate Sina historical K-line date: {key}")
        seen.add(key)
        values = {name: _number(raw.get(name)) for name in ("open", "high", "low", "close", "volume")}
        if any(value is None for value in values.values()):
            raise ValueError(f"Sina K-line {key} has missing/non-numeric OHLCV fields")
        if min(values[name] for name in ("open", "high", "low", "close")) <= 0:
            raise ValueError(f"Sina K-line {key} has non-positive OHLC price")
        if values["high"] < max(values["open"], values["close"], values["low"]):
            raise ValueError(f"Sina K-line {key} has inconsistent high")
        if values["low"] > min(values["open"], values["close"], values["high"]):
            raise ValueError(f"Sina K-line {key} has inconsistent low")
        if values["volume"] < 0:
            raise ValueError(f"Sina K-line {key} has negative volume")
        amount = _number(raw.get("amount"))
        if amount is not None and amount < 0:
            raise ValueError(f"Sina K-line {key} has negative amount")
        rows.append({"date": key, **values, "amount": amount})
    rows.sort(key=lambda item: item["date"])
    if not rows:
        raise ValueError(f"Sina returned no K-line rows inside {start_date}..{end_date}")
    return rows


class SinaSectorHistoryClient(SinaClient):
    """Sina historical daily K-line client.

    The public K-line route is documented for index symbols, not every virtual
    sector symbol. Sector IDs are passed through unchanged and require live
    endpoint validation before a full production backfill.
    """

    def get_sector_history(self, sector_code, start_date, end_date, datalen=1023):
        if not sector_code or any(char.isspace() for char in str(sector_code)):
            raise ValueError(f"Invalid Sina sector symbol: {sector_code!r}")
        response = self.request(
            SINA_KLINE_URL,
            params={
                "symbol": str(sector_code), "scale": "240", "ma": "5",
                "datalen": str(max(1, min(1023, int(datalen)))),
            },
        )
        if not getattr(response, "encoding", None) or response.encoding.lower() in {"iso-8859-1", "ascii"}:
            response.encoding = getattr(response, "apparent_encoding", None) or "utf-8"
        return normalize_sina_kline(_json_payload(response.text), start_date, end_date)


class SinaSectorHistoryCollector:
    """Collect a historical date range for Sina's index-enabled board universe."""

    def __init__(self, data_dir=None, report_dir=None, client=None):
        self.data_dir = Path(data_dir) if data_dir is not None else (
            data_root() / "market_context" / "sina_sectors"
        )
        self.report_dir = Path(report_dir) if report_dir is not None else (
            diagnostics_root() / "sina-sector-history"
        )
        self.client = client or SinaSectorHistoryClient()

    def _save_audit(self, audit):
        self.report_dir.mkdir(parents=True, exist_ok=True)
        run_id = os.getenv("ASHARE_RUN_ID") or os.getenv("GITHUB_RUN_ID") or "local"
        path = self.report_dir / f"{audit['start_date']}_{audit['end_date']}_{run_id}.json"
        path.write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")
        audit["report_path"] = str(path)
        return audit

    def collect_range(self, start_date, end_date, sector_type=None, now=None):
        start, end = date.fromisoformat(start_date), date.fromisoformat(end_date)
        if start > end:
            raise ValueError("start_date must not be later than end_date")
        if sector_type not in (None, "industry", "concept"):
            raise ValueError("sector_type must be industry, concept, or None")
        now = now or datetime.now(BJ)
        audit = {
            "created_at": now.isoformat(), "source": "sina",
            "start_date": start.isoformat(), "end_date": end.isoformat(),
            "sector_type_filter": sector_type, "status": "IN_PROGRESS",
            "endpoint": SINA_KLINE_URL, "interval": "daily",
            "requested_board_count": 0, "successful_board_count": 0,
            "failed_board_count": 0, "rows_total": 0, "errors": [],
            "volume_unit": "SOURCE_NATIVE_UNVERIFIED",
            "amount_unit": "SOURCE_NATIVE_UNVERIFIED_IF_RETURNED",
        }
        snapshot_dir = MarketConstituentsCollector.latest_snapshot_dir(self.data_dir)
        if snapshot_dir is None:
            audit.update({"status": "BASELINE_REQUIRED"})
            return self._save_audit(audit)
        master = _read_csv(snapshot_dir / "sector_master.csv")
        sectors = [
            row for row in master
            if str(row.get("index_available", "")).strip().lower() in {"true", "1", "yes"}
            and (sector_type is None or row.get("sector_type") == sector_type)
        ]
        sectors.sort(key=lambda row: (row["sector_type"], row["sector_code"]))
        audit["membership_snapshot_id"] = snapshot_dir.name
        audit["requested_board_count"] = len(sectors)
        if not sectors:
            audit["status"] = "NO_ELIGIBLE_BOARDS"
            return self._save_audit(audit)

        history_root = self.data_dir / "history" / "daily"
        final_dir = history_root / f"{start.isoformat()}_{end.isoformat()}"
        if final_dir.exists():
            audit.update({"status": "BLOCKED_OUTPUT_EXISTS", "existing_output_dir": str(final_dir)})
            return self._save_audit(audit)

        history_root.mkdir(parents=True, exist_ok=True)
        stage = Path(tempfile.mkdtemp(prefix=".sina-history-", dir=history_root))
        all_rows, board_results = [], []
        try:
            for index, sector in enumerate(sectors, 1):
                kind, code = sector["sector_type"], sector["sector_code"]
                try:
                    bars = self.client.get_sector_history(code, start.isoformat(), end.isoformat())
                    normalized = normalize_sina_kline(bars, start.isoformat(), end.isoformat())
                    rows = [{
                        "date": bar["date"], "source": "sina",
                        "sector_type": kind, "sector_code": code,
                        "sector_name": sector.get("sector_name", ""),
                        "open": bar["open"], "high": bar["high"], "low": bar["low"],
                        "close": bar["close"], "volume": bar["volume"],
                        "amount": bar.get("amount"),
                        "volume_unit": "source_native_unverified",
                        "amount_unit": "source_native_unverified_if_returned", "collected_at": now.isoformat(),
                    } for bar in normalized]
                    filename = f"{kind}_{code}.csv"
                    _write_csv(stage / filename, rows, HISTORY_FIELDS)
                    digest = hashlib.sha256((stage / filename).read_bytes()).hexdigest()
                    board_results.append({
                        "sector_type": kind, "sector_code": code,
                        "sector_name": sector.get("sector_name", ""),
                        "status": "PASS", "rows": len(rows),
                        "first_date": rows[0]["date"], "last_date": rows[-1]["date"],
                        "file": filename, "sha256": digest,
                    })
                    all_rows.extend(rows)
                except Exception as exc:
                    board_results.append({
                        "sector_type": kind, "sector_code": code,
                        "sector_name": sector.get("sector_name", ""),
                        "status": "FAILED", "error": repr(exc)[:1000],
                    })
                if index % 25 == 0:
                    print(f"Sina sector history progress {index}/{len(sectors)}", flush=True)

            successful = [row for row in board_results if row["status"] == "PASS"]
            failed = [row for row in board_results if row["status"] != "PASS"]
            audit.update({
                "successful_board_count": len(successful), "failed_board_count": len(failed),
                "rows_total": len(all_rows), "board_results": board_results,
                "http_request_count": len(getattr(self.client, "http_log", [])),
                "http_status_counts": self.client.status_counts(),
                "circuit_breaker_open": bool(getattr(self.client, "breaker_open", False)),
            })
            if failed or len(successful) != len(sectors) or getattr(self.client, "breaker_open", False):
                audit.update({
                    "status": "PARTIAL_NOT_PUBLISHED",
                    "coverage": round(len(successful) / len(sectors), 6),
                    "previous_data_preserved": True,
                })
                return self._save_audit(audit)

            date_sets = {
                tuple(item["date"] for item in _read_csv(stage / board["file"]))
                for board in successful
            }
            if len(date_sets) != 1:
                audit.update({
                    "status": "DATE_COVERAGE_MISMATCH_NOT_PUBLISHED",
                    "date_coverage_consistent": False,
                    "previous_data_preserved": True,
                })
                return self._save_audit(audit)

            manifest = {
                "dataset_id": f"sina_sector_daily_{start.isoformat()}_{end.isoformat()}",
                "schema_version": "1.0", "source": "sina",
                "endpoint": SINA_KLINE_URL, "interval": "daily",
                "start_date": start.isoformat(), "end_date": end.isoformat(),
                "created_at": now.isoformat(), "membership_snapshot_id": snapshot_dir.name,
                "sector_count": len(sectors), "successful_sector_count": len(successful),
                "row_count": len(all_rows), "trading_date_count": len(next(iter(date_sets))),
                "date_coverage_consistent": True,
                "volume_unit": "SOURCE_NATIVE_UNVERIFIED",
                "amount_unit": "SOURCE_NATIVE_UNVERIFIED_IF_RETURNED", "status": "PASS",
                "files": board_results,
            }
            (stage / "manifest.json").write_text(
                json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            if final_dir.exists():
                raise FileExistsError(f"Refusing to overwrite {final_dir}")
            stage.rename(final_dir)
            audit.update({
                "status": "PASS", "coverage": 1.0,
                "output_dir": str(final_dir), "manifest": manifest,
            })
            return self._save_audit(audit)
        finally:
            if stage.exists():
                shutil.rmtree(stage, ignore_errors=True)
