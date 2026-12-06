"""THS industry/concept index-data collection primitives.

This module owns index-series retrieval and normalization only. Scheduling and
persistence of the 09:26/14:40/15:30 snapshots remain in the orchestrator.
"""
from __future__ import annotations

import csv
from pathlib import Path

import pandas as pd

KLINE_FIELDS = [
    "trade_date", "source", "sector_type", "sector_code", "sector_name",
    "open", "close", "high", "low", "volume", "amount", "amplitude_pct",
    "change_pct", "change_amount", "turnover_rate", "source_timestamp",
    "collected_at", "snapshot_version",
]


def _write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


class THSIndexMixin:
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

    def collect_index_data(
        self,
        sectors: list[dict],
        start_date: str,
        end_date: str,
        trade_dates: list[str],
        collected_at: str,
        snapshot_version: str | None,
    ) -> dict:
        """Collect and persist only the THS index series for the requested timepoint."""
        suffix = f"_{snapshot_version}" if snapshot_version else ""
        klines_by_date: dict[str, list[dict]] = {}
        missing_kline = []
        attempted = 0
        completed = 0
        consecutive_failures = 0
        circuit_breaker = None

        for sector in sectors:
            attempted += 1
            try:
                frame = self._retry(lambda sector=sector: self._index_frame(sector, start_date, end_date))
                consecutive_failures = 0
                if frame.empty:
                    missing_kline.append({
                        "code": sector["sector_code"],
                        "error": "THS index returned no rows",
                    })
                else:
                    completed += 1
                    previous_close = None
                    for item in frame.to_dict("records"):
                        close = item.get("收盘价")
                        open_price = item.get("开盘价")
                        high = item.get("最高价")
                        low = item.get("最低价")
                        volume = item.get("成交量")
                        amount = item.get("成交额")
                        if any(pd.isna(value) for value in (close, open_price, high, low, volume, amount)):
                            missing_kline.append({
                                "code": sector["sector_code"],
                                "date": item.get("trade_date"),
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
                            "trade_date": item["trade_date"],
                            "source": "ths",
                            "sector_type": sector["sector_type"],
                            "sector_code": sector["sector_code"],
                            "sector_name": sector["sector_name"],
                            "open": open_price,
                            "close": close,
                            "high": high,
                            "low": low,
                            "volume": volume,
                            "amount": amount,
                            "amplitude_pct": amplitude,
                            "change_pct": change_pct,
                            "change_amount": change_amount,
                            "turnover_rate": None,
                            "source_timestamp": None,
                            "collected_at": collected_at,
                            "snapshot_version": snapshot_version or "",
                        }
                        klines_by_date.setdefault(item["trade_date"], []).append(row)
                        previous_close = close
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
                missing_kline.append({
                    "code": sector["sector_code"],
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
                        "sectors_completed": completed,
                        "sectors_unattempted": len(sectors) - attempted,
                    }
                    break
                if consecutive_failures >= 3:
                    circuit_breaker = {
                        "triggered": True,
                        "reason": "three_consecutive_collection_failures",
                        "failed_sector": sector.get("sector_code"),
                        "sectors_attempted": attempted,
                        "sectors_completed": completed,
                        "sectors_unattempted": len(sectors) - attempted,
                    }
                    break
            self.sleep(0.12)

        files_saved = 0
        for trade_date in trade_dates:
            path = self.data_dir / "daily" / f"{trade_date}{suffix}.csv"
            if circuit_breaker:
                continue
            if snapshot_version or (not path.exists() and klines_by_date.get(trade_date)):
                _write_csv(
                    path,
                    sorted(
                        klines_by_date.get(trade_date, []),
                        key=lambda row: (row["sector_type"], row["sector_code"]),
                    ),
                    KLINE_FIELDS,
                )
                files_saved += 1

        return {
            "sectors_total": len(sectors),
            "rows_total": sum(map(len, klines_by_date.values())),
            "dates_with_data": len(klines_by_date),
            "files_saved": files_saved,
            "sectors_without_history": missing_kline,
            "sectors_attempted": attempted,
            "sectors_completed": completed,
            "sectors_unattempted": len(sectors) - attempted,
            "circuit_breaker": circuit_breaker,
            "status": (
                "FAILED_CIRCUIT_BREAKER" if circuit_breaker
                else ("PASS" if not missing_kline else "PARTIAL")
            ),
        }
