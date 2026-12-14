"""Collect, validate and persist the current eligible four-board stock universe."""
from __future__ import annotations

import csv
import json
import os
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import baostock as bs

from ashare.storage.paths import data_root
from ashare.providers.baostock_concurrency import login_with_slot, logout_with_slot
from ashare.universe.rules import BOARDS, FIELDS, MINIMUMS, board_for

BJ = timezone(timedelta(hours=8))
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
    basic = bs.query_stock_basic()
    if basic.error_code != "0":
        raise RuntimeError("BaoStock stock-basic query failed: " + basic.error_msg)
    required_basic = {"code", "code_name", "ipoDate", "outDate", "type", "status"}
    missing_basic = sorted(required_basic.difference(basic.fields))
    if missing_basic:
        raise RuntimeError("BaoStock stock-basic schema missing: " + ",".join(missing_basic))
    basic_by_code = {}
    while basic.next():
        item = dict(zip(basic.fields, basic.get_row_data()))
        code = (item.get("code") or "").strip()
        if code and board_for(code) in BOARDS and item.get("type") == "1":
            if code in basic_by_code:
                raise RuntimeError("Duplicate stock-basic code: " + code)
            basic_by_code[code] = item
    if basic.error_code != "0":
        raise RuntimeError("BaoStock stock-basic read failed: " + basic.error_msg)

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
        if board is None:
            continue
        meta = basic_by_code.get(code)
        if meta is None:
            raise RuntimeError("Stock in current universe lacks stock-basic metadata: " + code)
        ipo_text = (meta.get("ipoDate") or "").strip()
        out_text = (meta.get("outDate") or "").strip()
        try:
            ipo = date.fromisoformat(ipo_text)
            out = date.fromisoformat(out_text) if out_text else None
        except ValueError as exc:
            raise RuntimeError("Invalid listing dates for " + code) from exc
        status = (meta.get("status") or "").strip()
        if status not in {"0", "1"}:
            raise RuntimeError("Unknown BaoStock listing status for " + code)
        if ipo > as_of:
            raise RuntimeError("Unlisted security appeared in current universe: " + code)
        # query_all_stock(day=...) is the date-specific membership source.
        # query_stock_basic.status is the *current* status, so it must not be
        # used to reject a security that was listed on the historical as-of date.
        # BaoStock can also expose a stale outDate for a currently-listed code;
        # status=1 therefore takes precedence over that field.
        if status == "0":
            if out is None:
                raise RuntimeError("Delisted security lacks outDate: " + code)
            if out <= as_of:
                continue
            # Delisted today does not mean the stock was delisted on the
            # historical as-of date. Keep it when its outDate is later.
        if not name:
            raise RuntimeError("Current universe stock name is empty: " + code)
        normalized_name = name.strip().upper()
        if normalized_name.startswith(("ST", "*ST", "S*ST")) or name.strip().startswith("退市"):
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


def _read_verified_snapshot(root: Path, as_of: date) -> tuple[dict[str, list[dict[str, str]]], dict] | None:
    """Load a committed dated snapshot; a manifest is the commit marker."""
    snapshot_dir = root / "universe" / "daily" / as_of.isoformat()
    manifest_path = snapshot_dir / "manifest.json"
    if not manifest_path.is_file():
        return None
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest.get("as_of_date") != as_of.isoformat():
            raise ValueError("snapshot manifest date does not match its directory")
        pools: dict[str, list[dict[str, str]]] = {}
        for board in BOARDS:
            path = snapshot_dir / f"{board}.csv"
            if not path.is_file():
                raise ValueError(f"missing {board} snapshot file")
            with path.open("r", newline="", encoding="utf-8-sig") as stream:
                reader = csv.DictReader(stream)
                if not set(FIELDS).issubset(reader.fieldnames or []):
                    raise ValueError(f"{board} snapshot schema is invalid")
                rows = list(reader)
            seen: set[str] = set()
            for row in rows:
                code = (row.get("code") or "").strip()
                if not code or row.get("board") != board or board_for(code) != board:
                    raise ValueError(f"invalid {board} snapshot row: {row!r}")
                if code in seen:
                    raise ValueError(f"duplicate {board} snapshot code: {code}")
                seen.add(code)
            suspension_counts = (manifest.get("suspension_filter") or {}).get("board_counts_after_filter", {})
            expected_count = suspension_counts.get(
                board, (manifest.get("files") or {}).get(board, {}).get("stock_count")
            )
            if expected_count is not None and int(expected_count) != len(rows):
                raise ValueError(f"{board} snapshot count does not match its manifest")
            if len(rows) < MINIMUMS[board]:
                raise ValueError(f"{board} snapshot is below its minimum accepted size")
            pools[board] = [
                {"code": row["code"], "name": row["name"], "board": board}
                for row in rows
            ]
        return pools, manifest
    except (OSError, ValueError, TypeError, KeyError) as exc:
        raise RuntimeError(
            f"Existing dated universe snapshot is incomplete or invalid: {manifest_path}: {exc}"
        ) from exc


def _write_json_atomic(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.stem}-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp_name, path)
    except Exception:
        Path(tmp_name).unlink(missing_ok=True)
        raise


def _activate_snapshot(root: Path, as_of: date, pools: dict[str, list[dict[str, str]]],
                       snapshot_manifest: dict) -> dict[str, Path]:
    """Publish the selected dated snapshot as the current four-board universe view."""
    targets = {board: root / "boards" / board / "universe.csv" for board in BOARDS}
    staged: dict[str, Path] = {}
    try:
        for board in BOARDS:
            staged[board] = stage_csv(targets[board], pools[board])
        for board in BOARDS:
            os.replace(staged[board], targets[board])
    finally:
        for tmp in staged.values():
            tmp.unlink(missing_ok=True)

    snapshot_manifest_path = root / "universe" / "daily" / as_of.isoformat() / "manifest.json"
    current_manifest = {
        "dataset": "four_board_current_universe",
        "as_of_date": as_of.isoformat(),
        "collected_at_beijing": snapshot_manifest.get("collected_at_beijing", datetime.now(BJ).isoformat()),
        "source": snapshot_manifest.get("source", "BaoStock query_all_stock"),
        "daily_snapshot_manifest": str(snapshot_manifest_path.relative_to(root)),
        "filters": snapshot_manifest.get("filters", ["eligible board code", "exclude ST", "exclude 退"]),
        "files": {
            board: {
                "path": str(targets[board].relative_to(root)),
                "stock_count": len(pools[board]),
            } for board in BOARDS
        },
    }
    if snapshot_manifest.get("suspension_filter"):
        current_manifest["suspension_filter"] = snapshot_manifest["suspension_filter"]
    _write_json_atomic(root / "universe" / "current_manifest.json", current_manifest)
    return targets


def _reuse_snapshot(root: Path, as_of: date) -> dict[str, object] | None:
    existing = _read_verified_snapshot(root, as_of)
    if existing is None:
        return None
    pools, snapshot_manifest = existing
    targets = _activate_snapshot(root, as_of, pools, snapshot_manifest)
    return {
        "status": "ALREADY_EXISTS",
        "as_of_date": as_of.isoformat(),
        "data_root": str(root),
        "boards": {board: len(pools[board]) for board in BOARDS},
        "files": {board: str(targets[board]) for board in BOARDS},
        "daily_snapshot": str(root / "universe" / "daily" / as_of.isoformat()),
        "daily_snapshot_manifest": str(root / "universe" / "daily" / as_of.isoformat() / "manifest.json"),
    }


def refresh(require_today: bool | None = None, as_of_date: date | None = None) -> dict[str, object]:
    now = datetime.now(BJ)
    if require_today is None:
        require_today = os.getenv("REQUIRE_TODAY_TRADE_DAY", "false").lower() == "true"
    requested_date = as_of_date or (
        date.fromisoformat(os.environ["TRADE_DATE"])
        if os.getenv("TRADE_DATE", "").strip() else None
    )
    root = data_root()
    if requested_date is not None:
        reused = _reuse_snapshot(root, requested_date)
        if reused is not None:
            return reused

    login, connection_slot = login_with_slot(bs)
    if login.error_code != "0":
        raise RuntimeError("BaoStock login failed: " + login.error_msg)
    try:
        as_of = (
            resolve_as_of(requested_date, True)
            if requested_date is not None
            else resolve_as_of(now.date(), require_today)
        )
        if as_of is None:
            return {"status": "SKIPPED", "reason": "not a trading day", "date": now.date().isoformat()}

        reused = _reuse_snapshot(root, as_of)
        if reused is not None:
            return reused

        pools = fetch_all(as_of)
        snapshot_dir = root / "universe" / "daily" / as_of.isoformat()
        snapshot_dir.mkdir(parents=True, exist_ok=True)
        snapshot_targets = {board: snapshot_dir / (board + ".csv") for board in BOARDS}
        # A snapshot without a manifest was never committed. Replace any partial
        # files from an interrupted write; a manifested snapshot is immutable.
        for board in BOARDS:
            snapshot_stage = stage_csv(snapshot_targets[board], pools[board])
            try:
                os.replace(snapshot_stage, snapshot_targets[board])
            finally:
                snapshot_stage.unlink(missing_ok=True)

        snapshot_manifest = {
            "dataset": "four_board_daily_universe_snapshot",
            "as_of_date": as_of.isoformat(),
            "collected_at_beijing": datetime.now(BJ).isoformat(),
            "source": "BaoStock query_all_stock",
            "filters": ["eligible board code", "exclude ST", "exclude 退"],
            "files": {
                board: {
                    "path": str(snapshot_targets[board].relative_to(root)),
                    "stock_count": len(pools[board]),
                } for board in BOARDS
            },
        }
        _write_json_atomic(snapshot_dir / "manifest.json", snapshot_manifest)
        targets = _activate_snapshot(root, as_of, pools, snapshot_manifest)
        return {
            "status": "SUCCESS",
            "as_of_date": as_of.isoformat(),
            "data_root": str(root),
            "boards": {board: len(pools[board]) for board in BOARDS},
            "files": {board: str(targets[board]) for board in BOARDS},
            "daily_snapshot": str(snapshot_dir),
            "daily_snapshot_manifest": str(snapshot_dir / "manifest.json"),
        }
    finally:
        logout_with_slot(bs, connection_slot)

def main() -> int:
    raw_trade_date = os.getenv("TRADE_DATE", "").strip()
    requested_date = date.fromisoformat(raw_trade_date.split("..")[-1]) if raw_trade_date else None
    result = refresh(as_of_date=requested_date)
    print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
    return 0 if result["status"] in ("SUCCESS", "ALREADY_EXISTS") else (2 if result["status"] == "SKIPPED" and os.getenv("REQUIRE_TODAY_TRADE_DAY", "false").lower() == "true" else 1)


if __name__ == "__main__":
    raise SystemExit(main())
