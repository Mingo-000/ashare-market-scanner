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
    MIAOXIANG_MAX_DAILY_CALL_LIMIT,
    build_all_board_constituent_query,
    build_all_board_market_query,
    build_board_market_queries,
    build_constituent_queries,
)

BJ = timezone(timedelta(hours=8))
MIAOXIANG_QUERY_PLAN_VERSION = 3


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


def _response_diagnostics(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Expose whether Skills resolved entities/tasks before returning empty tables."""
    outer = payload.get("data") if isinstance(payload, Mapping) else None
    inner = outer.get("data") if isinstance(outer, Mapping) else None
    search = inner.get("searchDataResultDTO") if isinstance(inner, Mapping) else None
    conditions = search.get("condition") if isinstance(search, Mapping) else None
    entities = search.get("entityTagDTOList") if isinstance(search, Mapping) else None
    tables = search.get("dataTableDTOList") if isinstance(search, Mapping) else None
    return {
        "vendor_status": payload.get("status") if isinstance(payload, Mapping) else None,
        "vendor_message": payload.get("message") if isinstance(payload, Mapping) else None,
        "protocol_type": inner.get("protocolType") if isinstance(inner, Mapping) else None,
        "resolved_task_count": len(conditions) if isinstance(conditions, Mapping) else 0,
        "resolved_entity_count": len(entities) if isinstance(entities, list) else 0,
        "returned_table_count": len(tables) if isinstance(tables, list) else 0,
    }


def _catalog_response_is_complete(
    tables: Sequence[Mapping[str, Any]],
    boards: Sequence[Mapping[str, Any]],
) -> bool:
    """Require both market-wide board types when Skills returns directory DTOs."""
    explicit_directory = False
    for table in tables:
        field = table.get("field") if isinstance(table.get("field"), Mapping) else {}
        return_code = str(field.get("returnCode") or "").upper()
        return_name = str(field.get("returnName") or "")
        input_title = str(table.get("inputTitle") or "")
        if (
            return_code in {"RPT_CONCEPT_INDEX", "RPT_INDUSTRY_INDEX"}
            and "所属" not in return_name
            and "所属" not in input_title
        ):
            explicit_directory = True
            break
    if not explicit_directory:
        # Keep compatibility with existing mocked table fixtures that predate
        # the vendor's directory metadata envelope.
        return True
    return {"industry", "concept"}.issubset({
        str(board.get("board_type") or "").lower() for board in boards
    })


def _table_rows(table_record: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Decode both ordinary DTO rows and Skills' numeric-key/nameMap layout."""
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
        or table.get("tableData") or table.get("dataList")
    )
    result: list[dict[str, Any]] = []
    if isinstance(rows, Mapping):
        nested = rows.get("rows") or rows.get("data") or rows.get("list")
        if nested is not None:
            rows = nested
        else:
            rows = [rows[key] for key in sorted(
                (key for key in rows if str(key).isdigit()), key=lambda key: int(key)
            )]
    if isinstance(rows, list):
        for item in rows:
            if isinstance(item, Mapping):
                result.append(dict(item))
            elif isinstance(item, (list, tuple)) and header_names:
                result.append(dict(zip(header_names, item)))

    # 妙想真实 DTO 将每一行放在 table["0"], table["1"]...，
    # nameMap 同索引保存板块代码或证券代码。
    if not result:
        numeric_keys = sorted(
            (key for key in table if str(key).isdigit()), key=lambda key: int(key)
        )
        name_map = table_record.get("nameMap")
        if not isinstance(name_map, Mapping):
            name_map = {}
        for key in numeric_keys:
            values = table[key]
            if isinstance(values, Mapping):
                row = dict(values)
            elif isinstance(values, (list, tuple)) and header_names:
                row = dict(zip(header_names, values))
            else:
                continue
            mapped_code = name_map.get(str(key), name_map.get(key))
            return_code = str(
                (table_record.get("field") or {}).get("returnCode") or ""
            ).upper()
            entity_name = str(table_record.get("entityName") or "")
            if mapped_code not in (None, ""):
                if return_code == "RPT_INDEX_BS_COMPONENT" or entity_name == "证券代码":
                    row.setdefault("证券代码", mapped_code)
                elif return_code in {"RPT_CONCEPT_INDEX", "RPT_INDUSTRY_INDEX"} or entity_name == "板块代码":
                    row.setdefault("板块代码", mapped_code)
            result.append(row)
    return result

def _board_type(value: Any, title: str = "") -> str | None:
    text = f"{value or ''} {title}".strip().lower()
    if "行业" in text or "industry" in text:
        return "industry"
    if "概念" in text or "concept" in text:
        return "concept"
    return None


def normalize_board_rows(tables: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Normalize directory and market tables, including actual Skills DTOs."""
    found: dict[tuple[str, str], dict[str, Any]] = {}
    for table in tables:
        title = str(table.get("title") or table.get("tableName") or "")
        field = table.get("field") if isinstance(table.get("field"), Mapping) else {}
        return_code = str(field.get("returnCode") or "").upper()
        return_name = str(field.get("returnName") or "")
        input_title = str(table.get("inputTitle") or "")
        # "所属概念板块" is the queried security's affiliations, not the
        # full-market concept directory. Do not promote it to a board catalog.
        if "所属" in return_name or "所属" in input_title:
            continue
        directory_kind = None
        if return_code == "RPT_CONCEPT_INDEX":
            directory_kind = "concept"
        elif "INDUSTRY" in return_code or ("行业" in return_name and "板块" in return_name):
            directory_kind = "industry"

        for row in _table_rows(table):
            kind = directory_kind or _board_type(
                _first(row, ("板块类型", "类型", "board_type", "sector_type")), title
            )
            if kind is None:
                kind = _board_type(return_name, input_title)
            code = _first(row, ("板块代码", "板块编码", "行业代码", "代码", "board_code", "sector_code"))
            name = _first(row, ("板块名称", "名称", "board_name", "sector_name"))
            if kind and code is not None and name is not None:
                key = (kind, str(code).strip())
                found[key] = {
                    "board_type": kind, "board_code": str(code).strip(),
                    "board_name": str(name).strip(),
                    "source_fields": dict(row),
                }
    return sorted(found.values(), key=lambda item: (item["board_type"], item["board_code"]))

def normalize_constituents(
    tables: Sequence[Mapping[str, Any]],
    requested_boards: Sequence[Mapping[str, Any]],
) -> dict[tuple[str, str], list[dict[str, str]]]:
    """Extract membership using table.code + numeric row/nameMap alignment."""
    by_name: dict[str, tuple[str, str]] = {
        str(board["board_name"]).strip(): (str(board["board_type"]), str(board["board_code"]))
        for board in requested_boards
    }
    by_code: dict[str, tuple[str, str]] = {
        str(board["board_code"]).strip(): (str(board["board_type"]), str(board["board_code"]))
        for board in requested_boards
    }
    result: dict[tuple[str, str], dict[str, dict[str, str]]] = {}
    for table in tables:
        title = str(table.get("title") or table.get("tableName") or
                    table.get("inputTitle") or "").strip()
        field = table.get("field") if isinstance(table.get("field"), Mapping) else {}
        return_code = str(field.get("returnCode") or "").upper()
        table_code = table.get("code")
        key = by_code.get(str(table_code).strip()) if table_code is not None else None
        board_type = _board_type(
            _first(table, ("板块类型", "board_type", "sector_type")),
            title + " " + str(table.get("inputTitle") or ""),
        )
        board_code = _first(table, ("板块代码", "board_code", "sector_code"))
        board_name = _first(table, ("板块名称", "board_name", "sector_name"))
        if board_type and board_code is not None:
            key = (board_type, str(board_code).strip())
        elif board_name is not None:
            key = by_name.get(str(board_name).strip(), key)
        if key is None:
            for name, candidate in by_name.items():
                if name and name in title:
                    key = candidate
                    break
        if key is None and return_code == "RPT_INDEX_BS_COMPONENT":
            # Unknown board identity must not be attributed to another board.
            continue

        for row in _table_rows(table):
            row_type = _board_type(_first(row, ("板块类型", "board_type", "sector_type")), title)
            row_code = _first(row, ("板块代码", "board_code", "sector_code"))
            row_key = (row_type, str(row_code).strip()) if row_type and row_code is not None else key
            if row_key is None:
                continue
            stock_code = _first(row, ("证券代码", "股票代码", "成分股代码", "代码", "stock_code", "security_code"))
            stock_name = _first(row, ("证券简称", "股票简称", "成分股名称", "名称", "stock_name", "security_name"))
            if stock_code is None or stock_name is None:
                continue
            result.setdefault(row_key, {})[str(stock_code).strip()] = {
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
        # Catalogs written before explicit scope validation are untrusted. In
        # particular, the old 33-row concept-only file was a stock's affiliations.
        if payload.get("catalog_complete") is not True:
            return []
        return list(payload.get("boards") or [])

    def save_boards(self, boards: Sequence[Mapping[str, Any]]) -> None:
        normalized = normalize_board_rows([{"table": {"data": [
            {"板块类型": row["board_type"], "板块代码": row["board_code"],
             "板块名称": row["board_name"]} for row in boards
        ]}}])
        _write_json(self.root / "catalog" / "boards.json", {
            "updated_at": _now(), "catalog_complete": True,
            "board_count": len(normalized), "boards": normalized,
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
                    *, batch_index: int, expected_batches: int,
                    replace_batch: bool = False,
                    successful: bool | None = None) -> None:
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
        existing_batch = any(
            int(item.get("batch_index", -1)) == batch_index for item in raw_batches
        )
        if not existing_batch or replace_batch:
            raw_batches.append({"batch_index": batch_index, "expected_batches": expected_batches,
                                "collected_at": _now(), "tables": list(tables),
                                "successful": bool(tables) if successful is None else successful,
                                "raw_payload": payload})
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


def run_miaoxiang_market(mode: str = "daily", *, stage: str = "all",
                         trade_date: str | None = None,
                         daily_call_limit: int = DEFAULT_DAILY_CALL_LIMIT,
                         client: MiaoxiangClient | None = None,
                         store: MiaoxiangMarketStore | None = None) -> dict[str, Any]:
    """Collect constituents or board-market batches as independently resumable stages.

    The first-ever request asks for the complete board universe and its
    constituents together, minimizing bootstrap calls. No individual-stock
    quote endpoint is used. Every request is reserved before POST and never
    automatically retried.
    """
    if mode not in {"daily", "weekend"}:
        raise ValueError("mode must be daily or weekend")
    if stage not in {"all", "constituents", "market"}:
        raise ValueError("stage must be all, constituents, or market")
    if (isinstance(daily_call_limit, bool) or not isinstance(daily_call_limit, int)
            or not 1 <= daily_call_limit <= MIAOXIANG_MAX_DAILY_CALL_LIMIT):
        raise ValueError(
            f"daily_call_limit must be between 1 and {MIAOXIANG_MAX_DAILY_CALL_LIMIT}"
        )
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
    bootstrap_membership_keys: set[tuple[str, str]] = set()
    bootstrap_calls = 0

    if stage != "market":
        # Bootstrap catalog and memberships together: one broad query, not a
        # separate catalog request followed by a second full membership request.
        if not boards:
            # First replay an archived bootstrap response. This is essential when
            # the vendor call succeeded but a parser bug prevented catalog writes:
            # the request is already billed and must never be repeated.
            archive = (store.root / "membership" / "raw" / f"{day}-bootstrap"
                       / "batch-00000.json")
            archived = _read_json(archive, {})
            tables = archived.get("tables") if isinstance(archived, Mapping) else None
            payload = archived.get("raw_payload", {}) if isinstance(archived, Mapping) else {}
            discovered = normalize_board_rows(tables or []) if isinstance(tables, list) else []
            if discovered and _catalog_response_is_complete(tables or [], discovered):
                store.save_boards(discovered)
                boards = store.boards()
                bootstrap_membership_keys = set(normalize_constituents(tables, boards))
                store.save_membership_batch(
                    f"{day}-bootstrap", 0, boards, payload, tables
                )
            else:
                key = f"membership-bootstrap:{day}"
                if store.call_attempted(day, key):
                    return {
                        "status": "bootstrap_previously_attempted_without_catalog",
                        "trade_date": day,
                        "reserved_calls_today": store.ledger(day)["reserved_calls"],
                    }
                payload = _call(
                    client, store, day, limit,
                    build_all_board_constituent_query()["query"],
                    "board_catalog_and_constituents", key,
                )
                bootstrap_calls = 1
                tables = client.extract_data_tables(payload)
                discovered = normalize_board_rows(tables)
                if discovered and _catalog_response_is_complete(tables, discovered):
                    store.save_boards(discovered)
                    boards = store.boards()
                    bootstrap_membership_keys = set(normalize_constituents(tables, boards))
                    store.save_membership_batch(
                        f"{day}-bootstrap", 0, boards, payload, tables
                    )
                else:
                    _write_json(archive, {
                        "cycle": f"{day}-bootstrap", "batch_index": 0,
                        "collected_at": _now(), "requested_boards": [],
                        "tables": tables, "raw_payload": payload,
                    })
                    discovered_types = sorted({
                        str(board.get("board_type") or "") for board in discovered
                    })
                    return {
                        "status": "bootstrap_catalog_incomplete" if discovered else "bootstrap_catalog_empty",
                        "trade_date": day, "bootstrap_calls": bootstrap_calls,
                        "table_count": len(tables),
                        "discovered_board_types": discovered_types,
                        "response_diagnostics": _response_diagnostics(payload),
                        "reserved_calls_today": store.ledger(day)["reserved_calls"],
                    }
    
        if not boards:
            return {
                "status": "catalog_empty", "trade_date": day,
                "reserved_calls_today": store.ledger(day)["reserved_calls"],
            }
    
        fingerprint = _fingerprint(boards)
        cursor = store.membership_cursor()
        same_fingerprint = cursor.get("board_fingerprint") == fingerprint
        previous_cycle = str(cursor.get("cycle") or "")
        if same_fingerprint and cursor.get("query_plan_version") != MIAOXIANG_QUERY_PLAN_VERSION:
            # The prior natural-language plan failed entity resolution. Move to a
            # versioned cycle so today's failed batch key is never retried in place.
            cursor = {
                "board_fingerprint": fingerprint,
                "cycle": f"{day}-v{MIAOXIANG_QUERY_PLAN_VERSION}",
                "next_batch": 0, "total_batches": 0,
                "query_plan_version": MIAOXIANG_QUERY_PLAN_VERSION,
                "bootstrap_day": "", "bootstrap_membership_keys": [],
            }
            store.save_membership_cursor(cursor)
            previous_cycle = str(cursor["cycle"])
        pending_index = cursor.get("pending_batch")
        pending_archived = (
            pending_index is not None
            and store.has_membership_batch(previous_cycle, int(pending_index))
        )
        incomplete_batches = cursor.get("incomplete_batches") or []
        resumable_partial = (
            same_fingerprint
            and (
                int(cursor.get("next_batch", 0)) > 0
                or int(cursor.get("total_batches", 0)) > 0
            )
            and not cursor.get("last_completed_day")
            and not cursor.get("last_completed_cycle")
            and not incomplete_batches
            and (pending_index is None or pending_archived)
        )
        if same_fingerprint and (
            cursor.get("bootstrap_day") == day or resumable_partial
        ):
            bootstrap_membership_keys = {
                (str(item[0]), str(item[1]))
                for item in cursor.get("bootstrap_membership_keys", [])
                if isinstance(item, (list, tuple)) and len(item) == 2
            }
        membership_complete = (
            cursor.get("last_completed_fingerprint") == fingerprint
            and cursor.get("last_completed_day") == day
        )
        force_market_refresh = not membership_complete
        if not membership_complete:
            # Bootstrap response may already contain some/all constituent rows.
            planned = build_constituent_queries(
                boards, known_membership_keys=bootstrap_membership_keys
            )
            if not same_fingerprint or (
                previous_cycle not in {day, f"{day}-v{MIAOXIANG_QUERY_PLAN_VERSION}"}
                and not resumable_partial
            ):
                cursor = {
                    "board_fingerprint": fingerprint, "cycle": day,
                    "next_batch": 0, "total_batches": len(planned),
                    "query_plan_version": MIAOXIANG_QUERY_PLAN_VERSION,
                    "bootstrap_day": day if (bootstrap_calls or bootstrap_membership_keys) else "",
                    "bootstrap_membership_keys": [list(key) for key in sorted(bootstrap_membership_keys)],
                }
            cycle = str(cursor.get("cycle") or day)
            incomplete_batches = cursor.get("incomplete_batches") or []
            if incomplete_batches:
                return {
                    "status": "membership_batch_incomplete",
                    "trade_date": day, "cycle": cycle,
                    "incomplete_batches": incomplete_batches,
                    "board_count": len(boards),
                    "reserved_calls_today": store.ledger(day)["reserved_calls"],
                }
            pending_batch = cursor.get("pending_batch")
            if pending_batch is not None:
                pending_index = int(pending_batch)
                if not store.has_membership_batch(cycle, pending_index):
                    return {
                        "status": "membership_batch_unavailable_no_retry",
                        "trade_date": day, "cycle": cycle,
                        "missing_batch": pending_index, "board_count": len(boards),
                        "bootstrap_calls": bootstrap_calls,
                        "reserved_calls_today": store.ledger(day)["reserved_calls"],
                    }
                cursor["next_batch"] = max(int(cursor.get("next_batch", 0)), pending_index + 1)
                cursor.pop("pending_batch", None)
                store.save_membership_cursor(cursor)
            next_batch = int(cursor.get("next_batch", 0))
            cursor["total_batches"] = len(planned)
            cursor["bootstrap_membership_keys"] = [list(key) for key in sorted(bootstrap_membership_keys)]
            store.save_membership_cursor(cursor)
            remaining = max(0, limit - int(store.ledger(day)["reserved_calls"]))
            stop = min(len(planned), next_batch + remaining)
            completed_this_run = 0
    
            for index in range(next_batch, stop):
                item = planned[index]
                batch_key = f"membership:{cycle}:{index}"
                if store.has_membership_batch(cycle, index):
                    cursor["next_batch"] = index + 1
                    continue
                if store.call_attempted(day, batch_key):
                    # The request was reserved on an earlier attempt but its raw
                    # batch is absent. Never repeat a potentially billed request.
                    cursor["next_batch"] = index + 1
                    store.save_membership_cursor(cursor)
                    return {
                        "status": "membership_batch_unavailable_no_retry",
                        "trade_date": day, "cycle": cycle,
                        "missing_batch": index, "board_count": len(boards),
                        "bootstrap_calls": bootstrap_calls,
                        "reserved_calls_today": store.ledger(day)["reserved_calls"],
                    }
                # Advance before POST to prevent accidental duplicate billing if
                # the runner dies after the vendor accepted the request.
                cursor["next_batch"] = index + 1
                cursor["pending_batch"] = index
                store.save_membership_cursor(cursor)
                payload = _call(
                    client, store, day, limit, item["query"],
                    "board_constituents", batch_key,
                )
                tables = client.extract_data_tables(payload)
                selected = [
                    board for board in boards
                    if (board["board_type"], board["board_code"])
                    in item.get("board_keys", [])
                ]
                normalized_all = normalize_constituents(tables, selected)
                selected_keys = {
                    (str(board["board_type"]), str(board["board_code"]))
                    for board in selected
                }
                normalized_memberships = {
                    key: value for key, value in normalized_all.items()
                    if key in selected_keys
                }
                store.save_membership_batch(cycle, index, selected, payload, tables)
                cursor.pop("pending_batch", None)
                if len(normalized_memberships) != len(selected):
                    cursor["incomplete_batches"] = [{
                        "batch_index": index,
                        "requested_boards": len(selected),
                        "matched_boards": len(normalized_memberships),
                    }]
                    store.save_membership_cursor(cursor)
                    return {
                        "status": "membership_batch_incomplete",
                        "trade_date": day, "cycle": cycle,
                        "batch_index": index,
                        "requested_boards": len(selected),
                        "matched_boards": len(normalized_memberships),
                        "table_count": len(tables),
                        "response_diagnostics": _response_diagnostics(payload),
                        "reserved_calls_today": store.ledger(day)["reserved_calls"],
                    }
                store.save_membership_cursor(cursor)
                completed_this_run += 1
    
            if stop < len(planned):
                return {
                    "status": "membership_partial_market_deferred",
                    "trade_date": day, "cycle": cycle,
                    "board_count": len(boards),
                    "bootstrap_calls": bootstrap_calls,
                    "constituent_calls": completed_this_run,
                    "next_membership_batch": stop,
                    "total_membership_batches": len(planned),
                    "reserved_calls_today": store.ledger(day)["reserved_calls"],
                }
    
            cursor["next_batch"] = 0
            cursor["last_completed_fingerprint"] = fingerprint
            cursor["last_completed_day"] = day
            cursor["last_completed_cycle"] = cycle
            cursor["market_refresh_pending"] = True
            cursor["market_refreshed_indices"] = []
            store.save_membership_cursor(cursor)
    
        if stage == "constituents" or mode == "weekend":
            return {
                "status": "constituents_complete_market_skipped",
                "trade_date": day, "board_count": len(boards),
                "bootstrap_calls": bootstrap_calls,
                "constituents_status": "complete",
                "reserved_calls_today": store.ledger(day)["reserved_calls"],
                "daily_call_limit": limit,
            }
    
    
    else:
        if not boards:
            return {
                "status": "catalog_empty", "trade_date": day,
                "reserved_calls_today": store.ledger(day)["reserved_calls"],
            }
        fingerprint = _fingerprint(boards)
        cursor = store.membership_cursor()
        if (cursor.get("last_completed_fingerprint") != fingerprint
                or cursor.get("last_completed_day") != day):
            return {
                "status": "membership_not_complete_market_skipped",
                "trade_date": day, "board_count": len(boards),
                "reserved_calls_today": store.ledger(day)["reserved_calls"],
            }
        bootstrap_calls = 0
        if date.fromisoformat(day).weekday() >= 5:
            return {
                "status": "market_skipped_weekend",
                "trade_date": day, "board_count": len(boards),
                "reserved_calls_today": store.ledger(day)["reserved_calls"],
            }

    # Market stage can run only after today's constituent stage is complete.
    cursor = store.membership_cursor()
    force_market_refresh = bool(cursor.get("market_refresh_pending"))
    refreshed_indices = {
        int(index) for index in cursor.get("market_refreshed_indices", [])
    }
    market_queries = build_board_market_queries(boards)
    market_calls = 0
    market_path_complete = store.market_exists(day) and not force_market_refresh
    if not market_path_complete:
        remaining = max(0, limit - int(store.ledger(day)["reserved_calls"]))
        pending = [
            (index, item) for index, item in enumerate(market_queries)
            if (index not in refreshed_indices if force_market_refresh
                else not store.has_market_batch(day, index))
        ]
        if not pending:
            market_path_complete = (
                len(refreshed_indices) >= len(market_queries) and store.market_exists(day)
                if force_market_refresh else store.market_exists(day)
            )
            if not market_path_complete:
                return {
                    "status": "market_batches_incomplete_no_retry",
                    "trade_date": day, "board_count": len(boards),
                    "reserved_calls_today": store.ledger(day)["reserved_calls"],
                }
        elif remaining == 0:
            return {
                "status": "memberships_complete_market_deferred",
                "trade_date": day, "board_count": len(boards),
                "bootstrap_calls": bootstrap_calls,
                "reserved_calls_today": store.ledger(day)["reserved_calls"],
                "market_batches_pending": len(pending),
            }
        for index, item in pending[:remaining]:
            batch_key = f"market:{day}:{index}"
            if store.call_attempted(day, batch_key):
                return {
                    "status": "market_batch_unavailable_no_retry",
                    "trade_date": day, "missing_market_batch": index,
                    "board_count": len(boards),
                    "reserved_calls_today": store.ledger(day)["reserved_calls"],
                }
            payload = _call(
                client, store, day, limit, item["query"],
                "board_market", batch_key,
            )
            tables = client.extract_data_tables(payload)
            extracted = normalize_board_rows(tables)
            expected_keys = set(item.get("board_keys") or [])
            matched_keys = {
                (str(row["board_type"]), str(row["board_code"]))
                for row in extracted
            }
            coverage_complete = bool(tables) and expected_keys.issubset(matched_keys)
            store.save_market(
                day, payload, tables, extracted,
                batch_index=index, expected_batches=len(market_queries),
                replace_batch=force_market_refresh,
                successful=coverage_complete,
            )
            market_calls += 1
            if not coverage_complete:
                return {
                    "status": "market_batch_incomplete",
                    "trade_date": day, "batch_index": index,
                    "requested_boards": len(expected_keys),
                    "matched_boards": len(expected_keys & matched_keys),
                    "board_count": len(boards),
                    "bootstrap_calls": bootstrap_calls,
                    "market_calls": market_calls,
                    "reserved_calls_today": store.ledger(day)["reserved_calls"],
                }
            if force_market_refresh:
                refreshed_indices.add(index)
                cursor["market_refreshed_indices"] = sorted(refreshed_indices)
                store.save_membership_cursor(cursor)
        market_path_complete = (
            len(refreshed_indices) >= len(market_queries) and store.market_exists(day)
            if force_market_refresh else store.market_exists(day)
        )
        if market_path_complete and force_market_refresh:
            cursor["market_refresh_pending"] = False
            cursor["market_refreshed_indices"] = []
            store.save_membership_cursor(cursor)

    return {
        "status": "complete" if market_path_complete else "market_partial",
        "trade_date": day, "board_count": len(boards),
        "bootstrap_calls": bootstrap_calls,
        "constituents_status": "complete",
        "market_calls": market_calls,
        "market_batches_total": len(market_queries),
        "reserved_calls_today": store.ledger(day)["reserved_calls"],
        "daily_call_limit": limit,
    }
