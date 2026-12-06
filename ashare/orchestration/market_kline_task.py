"""14:40 collection-only task for the 14:35-14:40 five-minute K-line."""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone

from ashare.collectors.afternoon_1440 import collect_board

BJ = timezone(timedelta(hours=8))
BOARDS = ("main_sh", "main_sz", "chinext", "star")
TARGET_TIME = "14:40"


def main(trade_date: str | None = None) -> int:
    trade_date = trade_date or os.getenv("TRADE_DATE") or datetime.now(BJ).strftime("%Y-%m-%d")
    results = []
    for board in BOARDS:
        result = collect_board(board, trade_date, target_time=TARGET_TIME, max_workers=12)
        target_closes = []
        for stock, bars, _stats in result["results"]:
            matches = [
                bar for bar in bars
                if bar["dt"].strftime("%Y-%m-%d %H:%M") == f"{trade_date} {TARGET_TIME}"
            ]
            if len(matches) == 1:
                target_closes.append({
                    "board": board,
                    "code": stock["code"],
                    "name": stock["name"],
                    "bar_start": "14:35",
                    "bar_end": "14:40",
                    "close": matches[0]["close"],
                    "volume": matches[0]["volume"],
                })
        results.append({
            "board": board,
            "universe_count": len(result["stocks"]),
            "valid_1435_1440_bars": len(target_closes),
            "missing_1435_1440_bars": len(result["stocks"]) - len(target_closes),
            "collection_file": result["collection_file"],
            "target_close_records": target_closes,
        })
    summary = {
        "trade_date": trade_date,
        "task": "14:40 five-minute K-line collection only",
        "target_interval": "14:35-14:40",
        "target_bar_end_time": TARGET_TIME,
        "boards": results,
        "total_valid_bars": sum(x["valid_1435_1440_bars"] for x in results),
        "total_missing_bars": sum(x["missing_1435_1440_bars"] for x in results),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)
    return 0 if summary["total_missing_bars"] == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
