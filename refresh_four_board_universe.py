#!/usr/bin/env python3
"""Refresh the current eligible stock universe for all four A-share boards.

Writes only the four canonical universe.csv files under ASHARE_DATA_ROOT.
All four pools are fetched and validated before any existing file is replaced.
"""
from __future__ import annotations

import csv
import json
import os
import re
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import baostock as bs
from storage_paths import data_root, universe_path

BJ = timezone(timedelta(hours=8))
BOARDS = ("main_sh", "main_sz", "chinext", "star")
MINIMUMS = {"main_sh": 1000, "main_sz": 900, "chinext": 900, "star": 400}
FIELDS = ("code", "name", "board")


def board_for(code: str) -> str | None:
    if re.fullmatch(r"sh\.60\d{4}", code):
        return "main_sh"
    if re.fullmatch(r"sh\.68\d{4}", code):
        return "star"
    if re.fullmatch(r"sz\.00\d{4}", code):
        return "main_sz"
    if re.fullmatch(r"sz\.30\d{4}", code):
        return "chinext"
    return None


def resolve_as_of(today: date, require_today: bool) -> date | None:
    start = (today - timedelta(days=14)).isoformat()
    end = today.isoformat()
    q = bs.query_trade_dates(start_date=start, end_date=end)
    if q.error_code != "0":
        raise RuntimeError("BaoStock trade calendar failed: " + q.error_msg)
    trading_days = []
    while q.next():
        row = dict(zip(q.fields, q.get_row_data()))
        if row.get("is_trading_day") == "1":
            trading_days.append(date.fromisoformat(row["calendar_date"]))
    if q.error_code != "0":
        raise RuntimeError("BaoStock trade calendar read failed: " + q.error_msg)
    if require_today:
        return today if today in trading_days else None
    prior = [d for d in trading_days if d <= today]
    if not prior:
        raise RuntimeError("No recent trading day found in BaoStock calendar")
    return max(prior)


def fetch_all(as_of: date) -> dict[str, list[dict[str, str]]]:
    q = bs.query_all_stock(day=as_of.isoformat())
    if q.error_code != "0":
        raise RuntimeError("BaoStock all-stock query failed: " + q.error_msg)
    pools = {b: [] for b in BOARDS}
    seen = {b: set() for b in BOARDS}
    while q.next():
        row = dict(zip(q.fields, q.get_row_data()))
        code = (row.get("code") or "").strip()
        name = (row.get("code_name") or "").strip()
        board = board_for(code)
        if board is None or not name:
            continue
        if row.get("tradeStatus") != "1":
            continue
        if "ST" in name.upper() or "退" in name:
            continue
        if code in seen[board]:
            raise RuntimeError(f"Duplicate stock code in {board}: {code}")
        seen[board].add(code)
        pools[board].append({"code": code, "name": name, "board": board})
    if q.error_code != "0":
        raise RuntimeError("BaoStock all-stock read failed: " + q.error_msg)
    for board in BOARDS:
        pools[board].sort(key=lambda x: x["code"])
        count = len(pools[board])
        if count < MINIMUMS[board]:
            raise RuntimeError(
                f"{board} universe unexpectedly small: {count}; "
                f"minimum accepted is {MINIMUMS[board]}. No files replaced."
            )
    return pools


def stage_csv(target: Path, rows: list[dict[str, str]]) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".universe-", suffix=".tmp", dir=target.parent)
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(rows)
            f.flush()
            os.fsync(f.fileno())
    except Exception:
        tmp.unlink(missing_ok=True)
        raise
    return tmp


def main() -> int:
    now = datetime.now(BJ)
    today = now.date()
    require_today = os.getenv("REQUIRE_TODAY_TRADE_DAY", "false").lower() == "true"
    login = bs.login()
    if login.error_code != "0":
        raise RuntimeError("BaoStock login failed: " + login.error_msg)
    staged: dict[str, Path] = {}
    try:
        as_of = resolve_as_of(today, require_today)
        if as_of is None:
            print(f"SKIPPED: {today.isoformat()} is not a trading day (Beijing time).", flush=True)
            return 0
        pools = fetch_all(as_of)
        root = data_root()
        targets = {b: universe_path(b) for b in BOARDS}
        try:
            for board in BOARDS:
                staged[board] = stage_csv(targets[board], pools[board])
            # Replace only after every board has been fetched, validated and staged.
            for board in BOARDS:
                os.replace(staged[board], targets[board])
            manifest_dir = root / "universe"
            manifest_dir.mkdir(parents=True, exist_ok=True)
            manifest = {
                "dataset": "four_board_current_universe",
                "as_of_date": as_of.isoformat(),
                "collected_at_beijing": datetime.now(BJ).isoformat(),
                "source": "BaoStock query_all_stock",
                "filters": ["eligible board code", "tradeStatus=1", "exclude ST", "exclude 退"],
                "files": {
                    b: {
                        "path": str(targets[b].relative_to(root)),
                        "stock_count": len(pools[b]),
                    } for b in BOARDS
                },
            }
            manifest_target = manifest_dir / "current_manifest.json"
            fd, tmp_name = tempfile.mkstemp(prefix=".universe-manifest-", suffix=".tmp", dir=manifest_dir)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(manifest, f, ensure_ascii=False, indent=2)
                f.write("\n")
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_name, manifest_target)
        finally:
            for tmp in staged.values():
                tmp.unlink(missing_ok=True)
        print(json.dumps({
            "status": "SUCCESS",
            "as_of_date": as_of.isoformat(),
            "data_root": str(root),
            "boards": {b: len(pools[b]) for b in BOARDS},
            "files": {b: str(targets[b]) for b in BOARDS},
        }, ensure_ascii=False, indent=2), flush=True)
        return 0
    finally:
        bs.logout()


if __name__ == "__main__":
    raise SystemExit(main())
