"""Refresh the current eligible four-board A-share stock universe."""
from __future__ import annotations

import csv
import json
import os
import re
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import baostock as bs

from ashare.storage.paths import data_root, universe_path

BJ = timezone(timedelta(hours=8))
BOARDS = ("main_sh", "main_sz", "chinext", "star")
MINIMUMS = {"main_sh": 1000, "main_sz": 900, "chinext": 900, "star": 400}
FIELDS = ("code", "name", "board")


def board_for(code: str) -> str | None:
    if re.fullmatch(r"sh\\.60\\d{4}", code):
        return "main_sh"
    if re.fullmatch(r"sh\\.68\\d{4}", code):
        return "star"
    if re.fullmatch(r"sz\\.00\\d{4}", code):
        return "main_sz"
    if re.fullmatch(r"sz\\.30\\d{4}", code):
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
    pools = {board: [] for board in BOARDS}
    seen = {board: set() for board in BOARDS}
    while q.next():
        row = dict(zip(q.fields, q.get_row_data()))
        code = (row.get("code") or "").strip()
        name = (row.get("code_name") or "").strip()
        board = board_for(code)
        if board is None or not name or row.get("tradeStatus") != "1":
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
        pools[board].sort(key=lambda item: item["code"])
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
        with os.fdopen(fd, "w", newline="", encoding="utf-8-sig") as stream:
            writer = csv.DictWriter(stream, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(rows)
            stream.flush()
            os.fsync(stream.fileno())
    except Exception:
        tmp.unlink(missing_ok=True)
        raise
    return tmp


def refresh(require_today: bool | None = None) -> dict[str, object]:
    now = datetime.now(BJ)
    require_today = (
        os.getenv("REQUIRE_TODAY_TRADE_DAY", "false").lower() == "true"
        if require_today is None else require_today
    )
    login = bs.login()
    if login.error_code != "0":
        raise RuntimeError("BaoStock login failed: " + login.error_msg)
    staged: dict[str, Path] = {}
    try:
        as_of = resolve_as_of(now.date(), require_today)
        if as_of is None:
            return {"status": "SKIPPED", "reason": "not a trading day", "date": now.date().isoformat()}
        pools = fetch_all(as_of)
        root = data_root()
        targets = {board: universe_path(board) for board in BOARDS}
        try:
            for board in BOARDS:
                staged[board] = stage_csv(targets[board], pools[board])
            # All four files are staged before any canonical file is replaced.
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
                    board: {
                        "path": str(targets[board].relative_to(root)),
                        "stock_count": len(pools[board]),
                    } for board in BOARDS
                },
            }
            manifest_target = manifest_dir / "current_manifest.json"
            fd, tmp_name = tempfile.mkstemp(prefix=".universe-manifest-", suffix=".tmp", dir=manifest_dir)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as stream:
                    json.dump(manifest, stream, ensure_ascii=False, indent=2)
                    stream.write("\\n")
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(tmp_name, manifest_target)
            except Exception:
                Path(tmp_name).unlink(missing_ok=True)
                raise
        finally:
            for tmp in staged.values():
                tmp.unlink(missing_ok=True)
        return {
            "status": "SUCCESS",
            "as_of_date": as_of.isoformat(),
            "data_root": str(root),
            "boards": {board: len(pools[board]) for board in BOARDS},
            "files": {board: str(targets[board]) for board in BOARDS},
        }
    finally:
        bs.logout()


def main() -> int:
    result = refresh()
    print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
    return 0 if result["status"] in {"SUCCESS", "SKIPPED"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
