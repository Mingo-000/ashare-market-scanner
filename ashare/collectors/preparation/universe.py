"""Build and persist the exact-date four-board universe from Tencent Finance quotes.

Tencent's public quote endpoint accepts batches of explicit symbols rather than
providing a documented full-market stock-list endpoint. This module enumerates
the supported A-share stock-code ranges, resolves valid securities and names
through Tencent quotes, and commits a dated snapshot only after coverage checks.
It intentionally has no BaoStock dependency or fallback.
"""
from __future__ import annotations

import csv
import json
import os
import re
import shutil
import tempfile
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable

import requests

from ashare.providers.tencent import HEADERS, QUOTE_URL, TIMEOUT
from ashare.storage.paths import data_root
from ashare.universe.rules import BOARDS, FIELDS, MINIMUMS, board_for

BJ = timezone(timedelta(hours=8))
QUOTE_BATCH_SIZE = 300
QUOTE_REQUEST_INTERVAL_SECONDS = 0.12
QUOTE_REQUEST_TIMEOUT = TIMEOUT

# Four target boards only. These are code-number ranges, not a third-party list.
CODE_RANGES = (
    ("sh", 600000, 609999),  # Shanghai main board
    ("sh", 688000, 689999),  # STAR Market
    ("sz", 0, 9999),         # Shenzhen main board: 000xxx-009xxx
    ("sz", 300000, 309999),  # ChiNext
)
FRESH_QUOTE_MINIMUM_RATIO = 0.50


def _candidate_symbols() -> Iterable[tuple[str, str]]:
    for market, first, last in CODE_RANGES:
        for number in range(first, last + 1):
            digits = f"{number:06d}"
            code = f"{market}.{digits}"
            if board_for(code) in BOARDS:
                yield market + digits, code


def _parse_quote_batch(raw: str, trade_date: str) -> tuple[dict[str, list[dict[str, str]]], dict]:
    pools: dict[str, dict[str, dict[str, str]]] = {board: {} for board in BOARDS}
    fresh_counts = {board: 0 for board in BOARDS}
    quote_count = 0
    fresh_quote_count = 0
    seen_symbols: set[str] = set()

    for match in re.finditer('v_(sh|sz)([0-9]{6})="([^"]*)";?', raw):
        market, digits, payload = match.groups()
        symbol = market + digits
        if symbol in seen_symbols:
            raise RuntimeError(f"Duplicate Tencent quote symbol: {symbol}")
        seen_symbols.add(symbol)
        fields = payload.split("~")
        if len(fields) < 3 or fields[2].strip() != digits:
            raise RuntimeError(f"Malformed or mismatched Tencent quote payload for {symbol}")
        name = fields[1].strip()
        if not name:
            continue
        normalized_name = name.upper().replace(" ", "")
        if normalized_name.startswith(("ST", "*ST", "S*ST")) or "退" in name:
            continue
        code = f"{market}.{digits}"
        board = board_for(code)
        if board not in BOARDS:
            continue
        pools[board][code] = {"code": code, "name": name, "board": board}
        quote_count += 1

        timestamp = fields[30].strip() if len(fields) > 30 else ""
        if len(timestamp) >= 8 and timestamp[:8] == trade_date.replace("-", ""):
            fresh_counts[board] += 1
            fresh_quote_count += 1

    ordered = {
        board: sorted(rows.values(), key=lambda row: row["code"])
        for board, rows in pools.items()
    }
    diagnostics = {
        "candidate_count": len(seen_symbols),
        "valid_quote_count": quote_count,
        "fresh_quote_count": fresh_quote_count,
        "fresh_quote_counts_by_board": fresh_counts,
        "stock_counts_by_board": {board: len(ordered[board]) for board in BOARDS},
    }
    return ordered, diagnostics


def _fetch_tencent_universe(as_of: date, *, http_get=None) -> tuple[dict[str, list[dict[str, str]]], dict]:
    get = http_get or requests.get
    candidates = list(_candidate_symbols())
    pools: dict[str, dict[str, dict[str, str]]] = {board: {} for board in BOARDS}
    fresh_counts = {board: 0 for board in BOARDS}
    queried = 0
    valid_quotes = 0
    fresh_quotes = 0
    last_request_at = 0.0

    for offset in range(0, len(candidates), QUOTE_BATCH_SIZE):
        batch = candidates[offset:offset + QUOTE_BATCH_SIZE]
        now = time.monotonic()
        wait = QUOTE_REQUEST_INTERVAL_SECONDS - (now - last_request_at)
        if last_request_at and wait > 0:
            time.sleep(wait)
        symbols = ",".join(item[0] for item in batch)
        response = get(
            QUOTE_URL + symbols,
            headers=HEADERS,
            timeout=QUOTE_REQUEST_TIMEOUT,
        )
        response.raise_for_status()
        if hasattr(response, "encoding"):
            response.encoding = "gbk"
        raw = response.text or ""
        batch_pools, diagnostics = _parse_quote_batch(raw, as_of.isoformat())
        for board in BOARDS:
            for row in batch_pools[board]:
                code = row["code"]
                if code in pools[board]:
                    raise RuntimeError(f"Duplicate Tencent universe code across batches: {code}")
                pools[board][code] = row
            fresh_counts[board] += diagnostics["fresh_quote_counts_by_board"][board]
        queried += len(batch)
        valid_quotes += diagnostics["valid_quote_count"]
        fresh_quotes += diagnostics["fresh_quote_count"]
        last_request_at = time.monotonic()

    ordered = {
        board: sorted(rows.values(), key=lambda row: row["code"])
        for board, rows in pools.items()
    }
    counts = {board: len(ordered[board]) for board in BOARDS}
    for board in BOARDS:
        minimum = MINIMUMS[board]
        if counts[board] < minimum:
            raise RuntimeError(
                f"Tencent {board} universe is incomplete: {counts[board]} valid symbols; "
                f"minimum accepted is {minimum}. No snapshot published."
            )
        fresh_minimum = max(1, int(minimum * FRESH_QUOTE_MINIMUM_RATIO))
        if fresh_counts[board] < fresh_minimum:
            raise RuntimeError(
                f"Tencent {board} quote session does not match {as_of.isoformat()}: "
                f"{fresh_counts[board]} same-day quotes; minimum required {fresh_minimum}. "
                "The requested date may not be an A-share trading day or Tencent data is stale."
            )

    diagnostics = {
        "candidate_count": queried,
        "valid_quote_count": valid_quotes,
        "fresh_quote_count": fresh_quotes,
        "fresh_quote_counts_by_board": fresh_counts,
        "stock_counts_by_board": counts,
    }
    return ordered, diagnostics


def _stage_csv(target: Path, rows: list[dict[str, str]]) -> Path:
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


def _read_verified_snapshot(root: Path, as_of: date) -> tuple[dict[str, list[dict[str, str]]], dict] | None:
    snapshot_dir = root / "universe" / "daily" / as_of.isoformat()
    manifest_path = snapshot_dir / "manifest.json"
    if not manifest_path.is_file():
        return None
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("as_of_date") != as_of.isoformat():
        raise RuntimeError(f"Tencent universe manifest date mismatch: {manifest_path}")
    if manifest.get("source") != "Tencent Finance qt.gtimg.cn batch quotes":
        raise RuntimeError(
            f"Refusing non-Tencent universe snapshot for {as_of.isoformat()}: "
            f"{manifest.get('source')!r}"
        )
    pools: dict[str, list[dict[str, str]]] = {}
    for board in BOARDS:
        path = snapshot_dir / f"{board}.csv"
        if not path.is_file():
            raise RuntimeError(f"Existing Tencent {board} snapshot is missing: {path}")
        with path.open("r", newline="", encoding="utf-8-sig") as stream:
            reader = csv.DictReader(stream)
            if not set(FIELDS).issubset(reader.fieldnames or []):
                raise RuntimeError(f"Existing Tencent {board} snapshot schema is invalid: {path}")
            rows = list(reader)
        seen: set[str] = set()
        for row in rows:
            code = (row.get("code") or "").strip()
            if not code or row.get("board") != board or board_for(code) != board:
                raise RuntimeError(f"Invalid Tencent {board} snapshot row: {row!r}")
            if code in seen:
                raise RuntimeError(f"Duplicate Tencent {board} snapshot code: {code}")
            seen.add(code)
        expected = int((manifest.get("files") or {}).get(board, {}).get("stock_count", -1))
        if expected != len(rows) or len(rows) < MINIMUMS[board]:
            raise RuntimeError(f"Existing Tencent {board} snapshot count is invalid: {path}")
        pools[board] = [
            {"code": row["code"], "name": row["name"], "board": board}
            for row in rows
        ]
    return pools, manifest


def _activate_snapshot(root: Path, as_of: date, pools: dict[str, list[dict[str, str]]],
                       manifest: dict) -> dict[str, Path]:
    targets = {board: root / "boards" / board / "universe.csv" for board in BOARDS}
    staged = {board: _stage_csv(targets[board], pools[board]) for board in BOARDS}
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
        "filters": manifest.get("filters", ["Tencent-listed four-board securities", "exclude ST", "exclude 退"]),
        "files": {
            board: {
                "path": str(targets[board].relative_to(root)),
                "stock_count": len(pools[board]),
            } for board in BOARDS
        },
    }
    if manifest.get("suspension_filter"):
        current_manifest["suspension_filter"] = manifest["suspension_filter"]
    _write_json_atomic(root / "universe" / "current_manifest.json", current_manifest)
    return targets


def _archive_non_tencent_snapshot(root: Path, as_of: date) -> None:
    """Preserve, but never consume, a same-date snapshot created by another provider."""
    snapshot_dir = root / "universe" / "daily" / as_of.isoformat()
    manifest_path = snapshot_dir / "manifest.json"
    if not manifest_path.is_file():
        return
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("source") == "Tencent Finance qt.gtimg.cn batch quotes":
        return
    source_name = str(manifest.get("source") or "unknown").lower()
    safe_source = re.sub(r"[^a-z0-9]+", "-", source_name).strip("-") or "unknown"
    archive_dir = root / "universe" / "legacy" / safe_source / as_of.isoformat()
    if archive_dir.exists():
        raise RuntimeError(
            f"Refusing to overwrite archived non-Tencent universe snapshot: {archive_dir}"
        )
    archive_dir.parent.mkdir(parents=True, exist_ok=True)
    os.replace(snapshot_dir, archive_dir)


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
        require_today = os.getenv("REQUIRE_TODAY_TRADE_DAY", "true").lower() == "true"
    raw_date = os.getenv("TRADE_DATE", "").strip()
    requested_date = as_of_date or (date.fromisoformat(raw_date) if raw_date else now.date())
    root = data_root()

    _archive_non_tencent_snapshot(root, requested_date)
    reused = _reuse_snapshot(root, requested_date)
    if reused is not None:
        return reused

    if requested_date != now.date():
        raise RuntimeError(
            "Tencent public quote API only provides current quote snapshots for universe discovery; "
            f"cannot construct a point-in-time stock universe for historical date {requested_date}. "
            "A valid Tencent snapshot for that exact date is required."
        )

    pools, diagnostics = _fetch_tencent_universe(requested_date)
    snapshot_dir = root / "universe" / "daily" / requested_date.isoformat()
    snapshot_dir.mkdir(parents=True, exist_ok=True)
    snapshot_targets = {board: snapshot_dir / f"{board}.csv" for board in BOARDS}
    for board in BOARDS:
        staged = _stage_csv(snapshot_targets[board], pools[board])
        try:
            os.replace(staged, snapshot_targets[board])
        finally:
            staged.unlink(missing_ok=True)

    manifest = {
        "dataset": "four_board_daily_universe_snapshot",
        "as_of_date": requested_date.isoformat(),
        "collected_at_beijing": datetime.now(BJ).isoformat(),
        "source": "Tencent Finance qt.gtimg.cn batch quotes",
        "source_endpoint": QUOTE_URL,
        "filters": ["four supported board code ranges", "valid Tencent quote payload", "exclude ST", "exclude 退"],
        "discovery_method": "enumerate exchange code ranges and resolve each candidate via Tencent batch quote",
        "diagnostics": diagnostics,
        "files": {
            board: {
                "path": str(snapshot_targets[board].relative_to(root)),
                "stock_count": len(pools[board]),
            } for board in BOARDS
        },
    }
    _write_json_atomic(snapshot_dir / "manifest.json", manifest)
    targets = _activate_snapshot(root, requested_date, pools, manifest)
    return {
        "status": "SUCCESS",
        "source": manifest["source"],
        "as_of_date": requested_date.isoformat(),
        "data_root": str(root),
        "boards": {board: len(pools[board]) for board in BOARDS},
        "files": {board: str(targets[board]) for board in BOARDS},
        "daily_snapshot": str(snapshot_dir),
        "daily_snapshot_manifest": str(snapshot_dir / "manifest.json"),
        "diagnostics": diagnostics,
    }


def main() -> int:
    raw_trade_date = os.getenv("TRADE_DATE", "").strip()
    requested_date = date.fromisoformat(raw_trade_date.split("..")[-1]) if raw_trade_date else None
    result = refresh(as_of_date=requested_date)
    print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
    return 0 if result["status"] in ("SUCCESS", "ALREADY_EXISTS") else 1


if __name__ == "__main__":
    raise SystemExit(main())
