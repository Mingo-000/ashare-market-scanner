"""THS industry/concept index-data collection primitives.

This module owns index-series retrieval and normalization only. Scheduling and
persistence of the 09:26/14:40/15:30 snapshots remain in the orchestrator.
"""
from __future__ import annotations

import pandas as pd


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
