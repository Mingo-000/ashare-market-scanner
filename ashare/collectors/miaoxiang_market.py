"""Persistent, quota-aware Eastmoney board market and constituent collection.

This module intentionally archives every raw vendor response. Normalization is
best-effort because Skills table DTO columns can evolve; unknown fields remain
available in the raw snapshot. No individual-stock quote endpoint is used.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

from ashare.providers.miaoxiang import MiaoxiangClient
from ashare.providers.miaoxiang_batch import (
    DEFAULT_DAILY_CALL_LIMIT,
    build_all_board_market_query,
    build_board_market_queries,
    build_constituent_queries,
)

BJ = timezone(timedelta(hours=8))


def _now() -> str:
    return datetime.now(BJ).isoformat(timespec="seconds")


def _safe(value: str) -> str:
    value = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(value).strip())
    if not value or value in {".", ".."}:
        raise ValueError("Invalid path component")
    return value[:120]


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, ensure_ascii=False, indent=2, default=str)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def _read_json(path: Path, default: Any) -> Any:
    if not path.is_file():
        return default
    with path.open("r", encoding="utf-8") as stream:
        return json.load(stream)


def _first(row: Mapping[str, Any], aliases: Sequence[str]) -> Any:
    normalized = {str(key).strip().lower(): value for key, value in row.items()}
    for alias in aliases:
        if alias.lower() in normalized and normalized[alias.lower()] not in (None, ""):
            return normalized[alias.lower()]
    return None


def _table_rows(table_record: Mapping[str, Any]) -> list[dict[str, Any]]:
    table = table_record.get("table")
    if not isinstance(table, Mapping):
        table = table_record
    headers = (
        table.get("headName") or table.get("headers") or table.get("columns")
        or table.get("columnNames") or []
    )
    if isinstance(headers, list):
        header_names = [
            str(item.get("name") or item.get("title") or item.get("field") or item)
            if isinstance(item, Mapping) else str(item)
            for item in headers
        ]
    else:
        header_names = []
    rows = (
        table.get("data") or table.get("rows") or table.get("body")
        or table.get("tableData") or table.get("dataList") or []
    )
    if isinstance(rows, Mapping):
        rows = rows.get("rows") or rows.get("data") or rows.get("list") or []
    result: list[dict[str, Any]] = []
    if not isinstance(rows, list):
        return result
    for item in rows:
        if isinstance(item, Mapping):
            result.append(dict(item))
        elif isinstance(item, (list, tuple)) and header_names:
            result.append(dict(zip(header_names, item)))
    return result


def _board_type(value: Any, title: str = "") -> str | None:
    text = f"{value or ''} {title}".strip().lower()
    if "行业" in text or "industry" in text:
        return "industry"
    if "概念" in text or "concept" in text:
        return "concept"
    return None


def normalize_board_rows(tables: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Normalize board rows from Skills tables while leaving source tables intact."""
    found: dict[tuple[str, str], dict[str, Any]] = {}
    for table in tables:
        title = str(table.get("title") or table.get("tableName") or "")
        for row in _table_rows(table):
            kind = _board_type(_first(row, ("板块类型", "类型", "board_type", "sector_type")), title)
            code = _first(row, ("板块代码", "板块编码", "行业代码", "代码", "board_code", "sector_code"))
            name = _first(row, ("板块名称", "名称", "board_name", "sector_name"))
            if kind and code is not None and name is not None:
                key = (kind, str(code).strip())
                found[key] = {
                    "board_type": kind, "board_code": str(code).strip(),
                    "board_name": str(name).strip(),
                    # Preserve all vendor market columns in normalized snapshots.
                    "source_fields": dict(row),
                }
    return sorted(found.values(), key=lambda item: (item["board_type"], item["board_code"]))


def normalize_constituents(
    tables: Sequence[Mapping[str, Any]],
    requested_boards: Sequence[Mapping[str, Any]],
) -> dict[tuple[str, str], list[dict[str, str]]]:
    """Extract per-board stock membership where the DTO exposes board identity."""
    by_name: dict[str, tuple[str, str]] = {
        str(board["board_name"]).strip(): (str(board["board_type"]), str(board["board_code"]))
        for board in requested_boards
    }
    result: dict[tuple[str, str], dict[str, dict[str, str]]] = {}
    for table in tables:
        title = str(table.get("title") or table.get("tableName") or "").strip()
        board_type = _board_type(_first(table, ("板块类型", "board_type", "sector_type")), title)
        board_code = _first(table, ("板块代码", "board_code", "sector_code"))
        board_name = _first(table, ("板块名称", "board_name", "sector_name"))
        key = None
        if board_type and board_code is not None:
            key = (board_type, str(board_code).strip())
        elif board_name is not None:
            key = by_name.get(str(board_name).strip())
        if key is None:
            for name, candidate in by_name.items():
                if name and name in title:
                    key = candidate
                    break
        for row in _table_rows(table):
            row_type = _board_type(_first(row, ("板块类型", "board_type", "sector_type")), title)
            row_code = _first(row, ("板块代码", "board_code", "sector_code"))
            if row_type and row_code is not None:
                key = (row_type, str(row_code).strip())
            else:
                row_board_name = _first(row, ("板块名称", "board_name", "sector_name"))
                if row_board_name is not None:
                    key = by_name.get(str(row_board_name).strip(), key)
            if key is None:
                continue
            stock_code = _first(row, ("证券代码", "股票代码", "成分股代码", "代码", "stock_code", "security_code"))
            stock_name = _first(row, ("证券简称", "股票简称", "成分股名称", "名称", "stock_name", "security_name"))
            if stock_code is None or stock_name is None:
                continue
            result.setdefault(key, {})[str(stock_code).strip()] = {
                "stock_code": str(stock_code).strip(),
                "stock_name": str(stock_name).strip(),
            }
    return {key: sorted(rows.values(), key=lambda item: item["stock_code"])
            for key, rows in result.items()}


class MiaoxiangMarketStore:
    """Filesystem store separate from the project's canonical stock data."""

    def __init__(self, root: str | Path | None = None):
        configured = root or os.getenv("ASHARE_MIAOXIANG_DATA_ROOT")
        self.root = Path(configured).expanduser() if configured else Path("data/miaoxiang")
        if not self.root.is_absolute():
            self.root = self.root.resolve()

    def boards(self) -> list[dict[str, str]]:
        payload = _read_json(self.root / "catalog" / "boards.json", {"boards": []})
        return list(payload.get("boards") or [])

    def save_boards(self, boards: Sequence[Mapping[str, Any]]) -> None:
        normalized = normalize_board_rows([{"table": {"data": [
            {"板块类型": row["board_type"], "板块代码": row["board_code"],
             "板块名称": row["board_name"]} for row in boards
        ]}}])
        _write_json(self.root / "catalog" / "boards.json", {
            "updated_at": _now(), "board_count": len(normalized), "boards": normalized,
        })

    def market_exists(self, trade_date: str) -> bool:
        snapshot = _read_json(self.root / "market" / f"{trade_date}.json", {})
        return bool(snapshot.get("collection_complete"))

    def has_market_batch(self, trade_date: str, batch_index: int) -> bool:
        snapshot = _read_json(self.root / "market" / f"{trade_date}.json", {})
        return any(int(item.get("batch_index", -1)) == batch_index
                   for item in snapshot.get("raw_batches", []))

    def save_market(self, trade_date: str, payload: Mapping[str, Any],
                    tables: Sequence[Mapping[str, Any]], boards: Sequence[Mapping[str, Any]],
                    *, batch_index: int, expected_batches: int) -> None:
        path = self.root / "market" / f"{trade_date}.json"
        previous = _read_json(path, {"raw_batches": [], "normalized_boards": []})
        merged = {
            (str(row["board_type"]), str(row["board_code"])): dict(row)
            for row in self.boards()
            if row.get("board_type") and row.get("board_code")
        }
        merged.update({
            (str(row["board_type"]), str(row["board_code"])): dict(row)
            for row in previous.get("normalized_boards", [])
            if row.get("board_type") and row.get("board_code")
        })
        for row in boards:
            merged[(str(row["board_type"]), str(row["board_code"]))] = dict(row)
        raw_batches = list(previous.get("raw_batches") or [])
        if not any(int(item.get("batch_index", -1)) == batch_index for item in raw_batches):
            raw_batches.append({"batch_index": batch_index, "expected_batches": expected_batches,
                                "collected_at": _now(), "tables": list(tables),
                                "successful": bool(tables), "raw_payload": payload})
        normalized = sorted(merged.values(), key=lambda row: (row["board_type"], row["board_code"]))
        successful_indices = {
            int(item.get("batch_index", -1)) for item in raw_batches if item.get("successful")
        }
        collection_complete = all(index in successful_indices for index in range(expected_batches))
        _write_json(path, {
            "trade_date": trade_date, "updated_at": _now(),
            "collection_complete": collection_complete,
            "expected_batches": expected_batches,
            "completed_batches": len(successful_indices),
            "board_count": len(normalized), "normalized_boards": normalized,
            "raw_batches": raw_batches,
        })
        if normalized:
            self.save_boards(normalized)

    def membership_current_keys(self) -> set[tuple[str, str]]:
        base = self.root / "membership" / "boards"
        keys = set()
        if not base.is_dir():
            return keys
        for path in base.glob("*.json"):
            try:
                row = _read_json(path, {})
                if row.get("board_type") and row.get("board_code"):
                    keys.add((row["board_type"], row["board_code"]))
            except (OSError, ValueError):
                continue
        return keys

    def save_membership_batch(self, cycle: str, batch_index: int,
                              planned_boards: Sequence[Mapping[str, Any]],
                              payload: Mapping[str, Any],
                              tables: Sequence[Mapping[str, Any]]) -> int:
        batch_path = self.root / "membership" / "raw" / cycle / f"batch-{batch_index:05d}.json"
        _write_json(batch_path, {
            "cycle": cycle, "batch_index": batch_index, "collected_at": _now(),
            "requested_boards": list(planned_boards), "tables": list(tables),
            "raw_payload": payload,
        })
        normalized = normalize_constituents(tables, planned_boards)
        for board in planned_boards:
            key = (str(board["board_type"]), str(board["board_code"]))
            members = normalized.get(key)
            if members is None:
                continue
            path = self.root / "membership" / "boards" / (
                f"{_safe(key[0])}-{_safe(key[1])}.json"
            )
            _write_json(path, {
                "board_type": key[0], "board_code": key[1],
                "board_name": board["board_name"], "as_of_cycle": cycle,
                "collected_at": _now(), "constituent_count": len(members),
                "constituents": members,
            })
        return len(normalized)

    def has_membership_batch(self, cycle: str, batch_index: int) -> bool:
        return (self.root / "membership" / "raw" / cycle
                / f"batch-{batch_index:05d}.json").is_file()

    def call_attempted(self, day: str, key: str) -> bool:
        return any(event.get("key") == key for event in self.ledger(day)["events"])

    def ledger(self, day: str) -> dict[str, Any]:
        return _read_json(self.root / "usage" / f"{day}.json", {
            "date": day, "reserved_calls": 0, "events": [],
        })

    def reserve_call(self, day: str, limit: int, purpose: str, key: str) -> None:
        path = self.root / "usage" / f"{day}.json"
        ledger = self.ledger(day)
        if any(event.get("key") == key for event in ledger["events"]):
            raise RuntimeError(f"Request already attempted today; refusing duplicate: {key}")
        if int(ledger["reserved_calls"]) >= limit:
            raise RuntimeError(f"Daily Miaoxiang request budget exhausted ({limit})")
        ledger["reserved_calls"] = int(ledger["reserved_calls"]) + 1
        ledger["events"].append({
            "key": key, "purpose": purpose, "reserved_at": _now(),
            "state": "reserved",
        })
        _write_json(path, ledger)

    def finish_call(self, day: str, key: str, *, state: str, detail: str = "") -> None:
        path = self.root / "usage" / f"{day}.json"
        ledger = self.ledger(day)
        for event in ledger["events"]:
            if event.get("key") == key:
                event["state"] = state
                event["finished_at"] = _now()
                if detail:
                    event["detail"] = detail[:500]
                break
        _write_json(path, ledger)

    def membership_cursor(self) -> dict[str, Any]:
        return _read_json(self.root / "membership" / "cursor.json", {
            "board_fingerprint": "", "next_batch": 0, "cycle": "",
        })

    def save_membership_cursor(self, cursor: Mapping[str, Any]) -> None:
        _write_json(self.root / "membership" / "cursor.json", dict(cursor))


def _fingerprint(boards: Sequence[Mapping[str, Any]]) -> str:
    value = json.dumps(list(boards), ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(value).hexdigest()


def _call(client: MiaoxiangClient, store: MiaoxiangMarketStore, day: str,
          limit: int, query: str, purpose: str, key: str) -> dict[str, Any]:
    store.reserve_call(day, limit, purpose, key)
    try:
        payload = client.query(query)
    except Exception as exc:
        store.finish_call(day, key, state="failed", detail=exc.__class__.__name__)
        raise
    store.finish_call(day, key, state="succeeded")
    return payload


def run_miaoxiang_market(mode: str = "daily", *, trade_date: str | None = None,
                         daily_call_limit: int = DEFAULT_DAILY_CALL_LIMIT,
                         client: MiaoxiangClient | None = None,
                         store: MiaoxiangMarketStore | None = None) -> dict[str, Any]:
    """Run daily board quotes or a quota-limited weekend membership slice."""
    if mode not in {"daily", "weekend"}:
        raise ValueError("mode must be daily or weekend")
    if isinstance(daily_call_limit, bool) or not isinstance(daily_call_limit, int) or daily_call_limit < 1:
        raise ValueError("daily_call_limit must be a positive integer")
    day = trade_date or datetime.now(BJ).date().isoformat()
    try:
        if date.fromisoformat(day).isoformat() != day:
            raise ValueError
    except (TypeError, ValueError) as exc:
        raise ValueError("trade_date must be an ISO YYYY-MM-DD date") from exc
    store = store or MiaoxiangMarketStore()
    client = client or MiaoxiangClient()
    limit = daily_call_limit
    boards = store.boards()

    if mode == "daily":
        if store.market_exists(day):
            market_status = "already_collected"
            market_calls = 0
        else:
            market_queries = build_board_market_queries(boards) if boards else [build_all_board_market_query()]
            market_calls = sum(1 for index in range(len(market_queries))
                               if not store.has_market_batch(day, index))
            ledger = store.ledger(day)
            if int(ledger["reserved_calls"]) + market_calls > limit:
                raise RuntimeError("Daily board-market requests exceed configured Miaoxiang quota")
            market_status = "collected"
            for index, planned in enumerate(market_queries):
                if store.has_market_batch(day, index):
                    continue
                key = f"market:{day}:{index}"
                payload = _call(client, store, day, limit, planned["query"],
                                "board_market", key)
                tables = client.extract_data_tables(payload)
                extracted = normalize_board_rows(tables)
                store.save_market(day, payload, tables, extracted,
                                  batch_index=index, expected_batches=len(market_queries))
                if not tables:
                    raise RuntimeError("Board-market response contained no dataTableDTOList; raw payload archived")
                boards = store.boards()
            if not store.market_exists(day):
                return {
                    "status": "market_incomplete_membership_deferred",
                    "trade_date": day, "market_calls": market_calls,
                    "reserved_calls_today": store.ledger(day)["reserved_calls"],
                }
        if not boards:
            return {"status": "market_saved_but_board_catalog_empty",
                    "trade_date": day, "market_status": market_status,
                    "market_calls": market_calls, "constituent_calls": 0}

        constituent_queries = build_constituent_queries(boards)
        total_calls = market_calls + len(constituent_queries)
        ledger = store.ledger(day)
        daily_membership = total_calls <= limit and int(ledger["reserved_calls"]) + len(constituent_queries) <= limit
        if not daily_membership:
            return {
                "status": "market_complete_membership_deferred",
                "trade_date": day, "market_status": market_status,
                "board_count": len(boards),
                "market_calls": market_calls, "constituent_calls_planned": len(constituent_queries),
                "membership_schedule": "weekend",
                "reserved_calls_today": store.ledger(day)["reserved_calls"],
            }
        cycle = day
        completed = 0
        skipped_attempts = 0
        for index, planned in enumerate(constituent_queries):
            key = f"membership:{cycle}:{index}"
            if store.has_membership_batch(cycle, index):
                continue
            if store.call_attempted(day, key):
                skipped_attempts += 1
                continue
            payload = _call(client, store, day, limit, planned["query"],
                            "board_constituents", key)
            tables = client.extract_data_tables(payload)
            selected = [board for board in boards
                        if (board["board_type"], board["board_code"]) in planned.get("board_keys", [])]
            store.save_membership_batch(cycle, index, selected, payload, tables)
            completed += 1
        return {"status": "partial" if skipped_attempts else "complete",
                "trade_date": day, "market_status": market_status,
                "board_count": len(boards),
                "market_calls": market_calls, "constituent_calls": completed,
                "previously_attempted_unarchived_batches": skipped_attempts,
                "membership_schedule": "daily"}

    if not boards:
        raise RuntimeError("No persisted board catalog; run the daily board-market collection first")
    cycle = datetime.fromisoformat(day).strftime("%G-W%V")
    fingerprint = _fingerprint(boards)
    planned = build_constituent_queries(boards)
    if 1 + len(planned) <= limit:
        return {"status": "skipped_membership_already_scheduled_daily",
                "board_count": len(boards), "constituent_calls_planned": len(planned)}
    cursor = store.membership_cursor()
    # Carry an unfinished membership refresh across Saturday/Sunday and even
    # across weeks; only start a new cycle after the prior one completed.
    unfinished = int(cursor.get("next_batch", 0)) > 0
    if cursor.get("board_fingerprint") != fingerprint or not unfinished:
        cursor = {"board_fingerprint": fingerprint, "cycle": cycle, "next_batch": 0,
                  "total_batches": len(planned)}
    active_cycle = str(cursor.get("cycle") or cycle) if unfinished else cycle
    start = int(cursor.get("next_batch", 0))
    ledger = store.ledger(day)
    remaining = max(0, limit - int(ledger["reserved_calls"]))
    stop = min(len(planned), start + remaining)
    completed = 0
    for index in range(start, stop):
        item = planned[index]
        key = f"membership:{active_cycle}:{index}"
        # Advance the durable cursor before POST so a crash after vendor
        # acceptance cannot repeat the same quota-consuming request.
        cursor["next_batch"] = index + 1
        store.save_membership_cursor(cursor)
        payload = _call(client, store, day, limit, item["query"],
                        "board_constituents", key)
        tables = client.extract_data_tables(payload)
        selected = [board for board in boards if (board["board_type"], board["board_code"]) in item.get("board_keys", [])]
        store.save_membership_batch(active_cycle, index, selected, payload, tables)
        completed += 1
    if stop >= len(planned):
        cursor["next_batch"] = 0
        cursor["last_completed_cycle"] = active_cycle
        store.save_membership_cursor(cursor)
    return {"status": "complete" if stop >= len(planned) else "partial",
            "cycle": active_cycle, "board_count": len(boards),
            "constituent_calls": completed, "next_batch": 0 if stop >= len(planned) else stop,
            "total_batches": len(planned), "reserved_calls_today": store.ledger(day)["reserved_calls"]}
