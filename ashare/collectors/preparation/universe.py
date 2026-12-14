"""Collect, validate and persist the current eligible four-board stock universe."""
from __future__ import annotations

import csv
import json
import os
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import baostock as bs

from ashare.storage.paths import data_root, universe_path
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
    snapshot_dir = root / "universe" / "daily" / as_of.isoformat()
    manifest_path = snapshot_dir / "manifest.json"
    if not manifest_path.is_file():
        return None
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("as_of_date") != as_of.isoformat():
        raise RuntimeError(f"BaoStock universe manifest date mismatch: {manifest_path}")
    if manifest.get("source") != "BaoStock query_all_stock":
        raise RuntimeError(
            f"Refusing non-BaoStock universe snapshot for {as_of.isoformat()}: "
            f"{manifest.get('source')!r}"
        )
    pools: dict[str, list[dict[str, str]]] = {}
    for board in BOARDS:
        path = snapshot_dir / f"{board}.csv"
        if not path.is_file():
            raise RuntimeError(f"Existing BaoStock {board} snapshot is missing: {path}")
        with path.open("r", newline="", encoding="utf-8-sig") as stream:
            reader = csv.DictReader(stream)
            if not {"code", "name", "board"}.issubset(reader.fieldnames or []):
                raise RuntimeError(f"Existing BaoStock {board} snapshot schema is invalid: {path}")
            rows = list(reader)
        seen: set[str] = set()
        normalized = []
        for row in rows:
            code = (row.get("code") or "").strip()
            name = (row.get("name") or "").strip()
            if not code or not name or row.get("board") != board or board_for(code) != board:
                raise RuntimeError(f"Invalid BaoStock {board} snapshot row: {row!r}")
            if code in seen:
                raise RuntimeError(f"Duplicate BaoStock {board} snapshot code: {code}")
            seen.add(code)
            normalized.append({"code": code, "name": name, "board": board})
        expected = int((manifest.get("files") or {}).get(board, {}).get("stock_count", -1))
        if expected != len(normalized) or len(normalized) < MINIMUMS[board]:
            raise RuntimeError(
                f"Existing BaoStock {board} snapshot count is invalid: "
                f"actual={len(normalized)}, manifest={expected}, minimum={MINIMUMS[board]}"
            )
        pools[board] = sorted(normalized, key=lambda item: item["code"])
    return pools, manifest


def _activate_snapshot(root: Path, as_of: date, pools: dict[str, list[dict[str, str]]],
                       manifest: dict) -> dict[str, Path]:
    targets = {board: universe_path(board) for board in BOARDS}
    staged = {board: stage_csv(targets[board], pools[board]) for board in BOARDS}
    try:
        for board in BOARDS:
            os.replace(staged[board], targets[board])
    finally:
        for tmp in staged.values():
            tmp.unlink(missing_ok=True)
    current_manifest = {
        "dataset": "four_board_current_universe",
        "as_of_date": as_of.isoformat(),
        "collected_at_beijing": manifest["collected_at_beijing"],
        "source": manifest["source"],
        "daily_snapshot_manifest": str(
            (root / "universe" / "daily" / as_of.isoformat() / "manifest.json").relative_to(root)
        ),
        "filters": manifest.get("filters", ["eligible board code", "exclude ST", "exclude 退"]),
        "files": {
            board: {
                "path": str(targets[board].relative_to(root)),
                "stock_count": len(pools[board]),
            } for board in BOARDS
        },
    }
    if manifest.get("suspension_filter"):
        current_manifest["suspension_filter"] = manifest["suspension_filter"]
    manifest_dir = root / "universe"
    manifest_dir.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".universe-manifest-", suffix=".tmp", dir=manifest_dir)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(current_manifest, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp_name, manifest_dir / "current_manifest.json")
    except Exception:
        Path(tmp_name).unlink(missing_ok=True)
        raise
    return targets


def _reuse_snapshot(root: Path, as_of: date) -> dict[str, object] | None:
    existing = _read_verified_snapshot(root, as_of)
    if existing is None:
        return None
    pools, manifest = existing
    targets = _activate_snapshot(root, as_of, pools, manifest)
    return {
        "status": "ALREADY_EXISTS",
        "source": manifest["source"],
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
    staged: dict[str, Path] = {}
    try:
        as_of = (
            resolve_as_of(requested_date, True)
            if requested_date is not None
            else resolve_as_of(now.date(), require_today)
        )
        if as_of is None:
            return {"status": "SKIPPED", "reason": "not a trading day", "date": now.date().isoformat()}
        root = data_root()
        reused = _reuse_snapshot(root, as_of)
        if reused is not None:
            return reused
        pools = fetch_all(as_of)
        targets = {board: universe_path(board) for board in BOARDS}
        snapshot_dir = root / "universe" / "daily" / as_of.isoformat()
        snapshot_targets = {board: snapshot_dir / (board + ".csv") for board in BOARDS}
        try:
            for board in BOARDS:
                staged[board] = stage_csv(targets[board], pools[board])
            snapshot_dir.mkdir(parents=True, exist_ok=True)
            for board in BOARDS:
                snapshot_stage = stage_csv(snapshot_targets[board], pools[board])
                try:
                    if snapshot_targets[board].exists():
                        if snapshot_targets[board].read_bytes() != snapshot_stage.read_bytes():
                            existing_manifest_path = snapshot_dir / "manifest.json"
                            existing_manifest = (
                                json.loads(existing_manifest_path.read_text(encoding="utf-8"))
                                if existing_manifest_path.is_file() else {}
                            )
                            if not (existing_manifest.get("suspension_filter") or {}).get("excluded_count", 0):
                                raise RuntimeError(
                                    "Immutable daily universe snapshot already exists with different contents: "
                                    + str(snapshot_targets[board])
                                )
                            # Migrate legacy snapshots that were destructively filtered by
                            # earlier workflow versions; replace only after a fresh BaoStock read.
                            os.replace(snapshot_stage, snapshot_targets[board])
                    else:
                        os.replace(snapshot_stage, snapshot_targets[board])
                finally:
                    snapshot_stage.unlink(missing_ok=True)
            manifest_dir = root / "universe"
            manifest_dir.mkdir(parents=True, exist_ok=True)
            snapshot_manifest = {
                "dataset": "four_board_daily_universe_snapshot",
                "as_of_date": as_of.isoformat(),
                "collected_at_beijing": datetime.now(BJ).isoformat(),
                "source": "BaoStock query_all_stock",
                "files": {
                    board: {
                        "path": str(snapshot_targets[board].relative_to(root)),
                        "stock_count": len(pools[board]),
                    } for board in BOARDS
                },
            }
            snapshot_manifest_target = snapshot_dir / "manifest.json"
            fd_snapshot_manifest, snapshot_manifest_tmp_name = tempfile.mkstemp(
                prefix=".universe-snapshot-manifest-", suffix=".tmp", dir=snapshot_dir
            )
            try:
                with os.fdopen(fd_snapshot_manifest, "w", encoding="utf-8") as stream:
                    json.dump(snapshot_manifest, stream, ensure_ascii=False, indent=2)
                    stream.write("\n")
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(snapshot_manifest_tmp_name, snapshot_manifest_target)
            except Exception:
                Path(snapshot_manifest_tmp_name).unlink(missing_ok=True)
                raise
            for board in BOARDS:
                os.replace(staged[board], targets[board])
            manifest = {
                "dataset": "four_board_current_universe",
                "as_of_date": as_of.isoformat(),
                "collected_at_beijing": datetime.now(BJ).isoformat(),
                "source": "BaoStock query_all_stock",
                "daily_snapshot_manifest": str(snapshot_manifest_target.relative_to(root)),
                "filters": ["eligible board code", "exclude ST", "exclude 退"],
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
                    stream.write("\n")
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
            "daily_snapshot": str(snapshot_dir),
            "daily_snapshot_manifest": str(snapshot_manifest_target),
        }
    finally:
        logout_with_slot(bs, connection_slot)


def main() -> int:
    raw_trade_date = os.getenv("TRADE_DATE", "").strip()
    requested_date = date.fromisoformat(raw_trade_date.split("..")[-1]) if raw_trade_date else None
    result = refresh(as_of_date=requested_date)
    print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
    return 0 if result["status"] == "SUCCESS" else (2 if result["status"] == "SKIPPED" and os.getenv("REQUIRE_TODAY_TRADE_DAY", "false").lower() == "true" else 1)


if __name__ == "__main__":
    raise SystemExit(main())
