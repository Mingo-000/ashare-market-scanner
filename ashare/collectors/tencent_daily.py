"""Tencent daily-bar collector used by the 15:30 close workflow.

The active collector deliberately has no BaoStock imports or fallback. It reads
the immutable board universe snapshot prepared before the run, fetches Tencent
daily K-lines concurrently, and publishes only a complete validated snapshot.
"""
from __future__ import annotations

import concurrent.futures
import csv
import hashlib
import json
import math
import os
import shutil
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

from ashare.providers.tencent import DAILY_KLINE_TIMEOUT, DAILY_KLINE_URL, HEADERS, QUOTE_URL
from ashare.storage.paths import data_root, results_root, universe_data_root

BJ = timezone(timedelta(hours=8))
BOARDS = ("main_sh", "main_sz", "chinext", "star")
MINIMUMS = {"main_sh": 1000, "main_sz": 900, "chinext": 900, "star": 400}
CSV_FIELDS = ["date", "code", "name", "open", "high", "low", "close", "volume", "amount"]
PRICE_FIELDS = ("open", "high", "low", "close")
NUMERIC_FIELDS = PRICE_FIELDS + ("volume", "amount")
MAX_REQUESTS_PER_STOCK = 2
DEFAULT_FETCH_WORKERS = 12
MAX_FETCH_WORKERS = 12


def fetch_workers() -> int:
    raw = os.getenv("DAILY_FETCH_WORKERS", str(DEFAULT_FETCH_WORKERS)).strip()
    try:
        value = int(raw)
    except ValueError as exc:
        raise RuntimeError("DAILY_FETCH_WORKERS must be an integer") from exc
    if not 1 <= value <= MAX_FETCH_WORKERS:
        raise RuntimeError(f"DAILY_FETCH_WORKERS must be between 1 and {MAX_FETCH_WORKERS}")
    return value


def _symbol(stock: dict) -> str:
    code = str(stock["code"]).strip()
    if code.startswith(("sh.", "sz.")):
        prefix, number = code.split(".", 1)
    else:
        number = code
        prefix = "sh" if number.startswith(("60", "68")) else "sz"
    if prefix not in ("sh", "sz") or not number.isdigit() or len(number) != 6:
        raise ValueError(f"Unsupported Tencent security code: {code!r}")
    return prefix + number


def _volume_multiplier(symbol: str) -> int:
    """Tencent reports STAR 688/689 volume in shares; other A-shares in lots."""
    return 1 if symbol.startswith(("sh688", "sh689")) else 100


def _parse_row(row, trade_date: str, stock: dict) -> dict | None:
    """Parse Tencent newfqkline row: date, OHLC, volume, placeholder, turnover, amount."""
    if not isinstance(row, (list, tuple)) or len(row) < 9:
        return None
    if str(row[0]).strip()[:10] != trade_date:
        return None
    symbol = _symbol(stock)
    try:
        volume = float(row[5]) * _volume_multiplier(symbol)
        amount = float(row[8]) * 10000
    except (TypeError, ValueError, IndexError):
        return None
    return {
        "date": trade_date,
        "code": str(stock["code"]).strip(),
        "name": str(stock["name"]).strip(),
        "open": str(row[1]).strip(),
        "close": str(row[2]).strip(),
        "high": str(row[3]).strip(),
        "low": str(row[4]).strip(),
        "volume": str(int(volume)) if volume.is_integer() else str(volume),
        "amount": str(int(amount)) if amount.is_integer() else str(amount),
    }

def _valid_row(row: dict, trade_date: str, code: str) -> bool:
    if row.get("date") != trade_date or row.get("code") != code or not str(row.get("name", "")).strip():
        return False
    try:
        values = {key: float(row.get(key, "")) for key in NUMERIC_FIELDS}
    except (TypeError, ValueError):
        return False
    prices = [values[key] for key in PRICE_FIELDS]
    return (
        all(math.isfinite(value) and value > 0 for value in prices)
        and math.isfinite(values["volume"]) and values["volume"] >= 0
        and math.isfinite(values["amount"]) and values["amount"] >= 0
        and prices[1] >= max(prices[0], prices[3])
        and prices[2] <= min(prices[0], prices[3])
        and prices[1] >= prices[2]
    )


def parse_quote_text(text: str, stock: dict, trade_date: str, *, require_close: bool = True) -> dict:
    """Parse Tencent's same-session quote snapshot, including actual turnover amount."""
    symbol = _symbol(stock)
    line = next((item.strip() for item in text.splitlines() if item.strip().startswith(f"v_{symbol}=")), "")
    if not line or '"' not in line:
        raise ValueError(f"Tencent quote response has no payload for {symbol}")
    fields = line.split('"', 2)[1].split("~")
    if len(fields) < 38 or fields[2].strip() != symbol[2:]:
        raise ValueError(f"Tencent quote payload is incomplete or mismatched for {symbol}")
    timestamp = fields[30].strip()
    try:
        quoted_at = datetime.strptime(timestamp, "%Y%m%d%H%M%S")
    except ValueError as exc:
        raise ValueError(f"Tencent quote timestamp is invalid for {symbol}: {timestamp!r}") from exc
    if quoted_at.strftime("%Y-%m-%d") != trade_date:
        raise ValueError(
            f"Tencent quote date mismatch for {symbol}: requested {trade_date}, got {quoted_at:%Y-%m-%d}"
        )
    if require_close and quoted_at.strftime("%H%M%S") < "150000":
        raise ValueError(f"Tencent quote for {symbol} is not a closing snapshot: {timestamp}")
    try:
        volume_native = float(fields[36] or fields[6])
        amount_10k = float(fields[37])
        volume = volume_native * _volume_multiplier(symbol)
        candidate = {
            "date": trade_date,
            "code": str(stock["code"]).strip(),
            "name": str(stock["name"]).strip(),
            "open": fields[5].strip(),
            "high": fields[33].strip(),
            "low": fields[34].strip(),
            "close": fields[3].strip(),
            "volume": str(int(volume)) if volume.is_integer() else str(volume),
            "amount": (
                str(int(amount_10k * 10000))
                if (amount_10k * 10000).is_integer()
                else str(amount_10k * 10000)
            ),
        }
    except (IndexError, TypeError, ValueError) as exc:
        raise ValueError(f"Tencent quote numeric fields are invalid for {symbol}") from exc
    if not _valid_row(candidate, trade_date, stock["code"]):
        raise ValueError(f"Tencent quote fields failed canonical validation for {symbol}")
    return candidate


def fetch_current_quote(stock: dict, trade_date: str, *, http_get=None, require_close: bool = True) -> dict:
    get = http_get or requests.get
    symbol = _symbol(stock)
    response = get(
        QUOTE_URL + symbol,
        headers=HEADERS,
        timeout=DAILY_KLINE_TIMEOUT,
    )
    response.raise_for_status()
    if hasattr(response, "encoding"):
        response.encoding = "gbk"
    return parse_quote_text(response.text, stock, trade_date, require_close=require_close)


def fetch_historical_rows(
    stock: dict, trade_date: str, *, http_get=None, sessions: int = 7
) -> list[dict]:
    """Fetch a recent Tencent daily-bar window, including native turnover amount."""
    get = http_get or requests.get
    symbol = _symbol(stock)
    year = int(trade_date[:4])
    response = get(
        DAILY_KLINE_URL,
        params={
            "_var": "kline_day",
            "param": f"{symbol},day,,{trade_date},640,",
            "r": "0.8205512681390605",
        },
        headers=HEADERS,
        timeout=DAILY_KLINE_TIMEOUT,
    )
    response.raise_for_status()
    raw = response.text
    marker = raw.find("={")
    if marker >= 0:
        raw = raw[marker + 1:]
    else:
        marker = raw.find("{")
        if marker < 0:
            raise ValueError(f"Tencent newfqkline response is not JSON for {symbol}")
        raw = raw[marker:]
    payload = json.loads(raw.strip().rstrip(";"))
    node = (payload.get("data", {}).get(symbol, {}) or {})
    parsed_rows = []
    fallback_rows = []
    raw_target_rows = {}
    for series_name in ("day", "qfqday", "hfqday"):
        raw_rows = node.get(series_name, []) or []
        raw_target_rows[series_name] = [
            row for row in raw_rows
            if isinstance(row, (list, tuple)) and row
            and str(row[0]).strip()[:10] == trade_date
        ]
        candidate_rows = []
        for raw_row in raw_rows:
            if not isinstance(raw_row, (list, tuple)) or not raw_row:
                continue
            row_date = str(raw_row[0]).strip()[:10]
            if row_date > trade_date:
                continue
            try:
                parsed = _parse_row(raw_row, row_date, stock)
            except (TypeError, ValueError, OverflowError):
                continue
            if parsed is not None and _valid_row(parsed, row_date, stock["code"]):
                candidate_rows.append(parsed)
        candidate_rows.sort(key=lambda row: row["date"])
        if candidate_rows and not fallback_rows:
            fallback_rows = candidate_rows
        if any(row["date"] == trade_date for row in candidate_rows):
            # Prefer unadjusted "day" rows, but fall through to qfq/hfq if they
            # omit or corrupt the requested session for this particular symbol.
            parsed_rows = candidate_rows
            break
    if not parsed_rows:
        parsed_rows = fallback_rows
    if not parsed_rows:
        available_tail = {
            series: [str(row[0]).strip()[:10] for row in (node.get(series, []) or [])[-5:]
                     if isinstance(row, (list, tuple)) and row]
            for series in ("day", "qfqday", "hfqday")
        }
        raise ValueError(
            f"Tencent newfqkline returned no usable history for {symbol} "
            f"through {trade_date}; raw_target_rows={raw_target_rows!r}; "
            f"available_tail={available_tail!r}; node_keys={sorted(node.keys())!r}"
        )
    if sessions < 1:
        raise ValueError("sessions must be positive")
    return parsed_rows[-sessions:]


def fetch_historical_kline(stock: dict, trade_date: str, *, http_get=None) -> dict:
    """Fetch one target-date row from Tencent newfqkline."""
    rows = fetch_historical_rows(stock, trade_date, http_get=http_get, sessions=1)
    return rows[-1]


def load_suspension_override(code: str, trade_date: str) -> dict | None:
    registry_path = Path(__file__).resolve().parents[1] / "data" / "suspension_overrides.json"
    if not registry_path.is_file():
        return None
    entries = json.loads(registry_path.read_text(encoding="utf-8"))
    matches = [
        item for item in entries
        if item.get("code") == code and item.get("trade_date") == trade_date
        and item.get("status") == "SUSPENDED"
    ]
    if len(matches) > 1:
        raise RuntimeError(f"Duplicate suspension override for {code} on {trade_date}")
    return matches[0] if matches else None


def fetch_stock_history(stock: dict, trade_date: str, *, http_get=None) -> dict:
    """Fetch target and six prior Tencent bars, or an audited suspension marker."""
    if (
        trade_date == datetime.now(BJ).date().isoformat()
        and datetime.now(BJ).strftime("%H%M%S") < "150000"
    ):
        raise ValueError(
            "Tencent same-day daily K-line is not final before 15:00 Beijing time"
        )
    rows = fetch_historical_rows(stock, trade_date, http_get=http_get, sessions=7)
    target_rows = [row for row in rows if row["date"] == trade_date]
    if len(target_rows) == 1:
        return {"target_row": target_rows[0], "history_rows": rows}
    override = load_suspension_override(str(stock["code"]).strip(), trade_date)
    if override:
        return {
            "target_row": None,
            "history_rows": rows,
            "suspension": override,
        }
    raise ValueError(
        f"Tencent history window has {len(target_rows)} target rows for "
        f"{_symbol(stock)} on {trade_date}; no verified suspension override"
    )


def fetch_stock(stock: dict, trade_date: str, *, http_get=None) -> dict:
    """Compatibility wrapper returning only the target-date Tencent daily bar."""
    return fetch_stock_history(stock, trade_date, http_get=http_get)["target_row"]


def load_universe(board: str, trade_date: str) -> tuple[list[dict], dict]:
    """Load the latest immutable universe snapshot not newer than the target session."""
    root = universe_data_root()
    daily_root = root / "universe" / "daily"
    target_day = datetime.strptime(trade_date, "%Y-%m-%d").date()
    candidates = []
    for candidate in daily_root.iterdir() if daily_root.is_dir() else []:
        try:
            snapshot_day = datetime.strptime(candidate.name, "%Y-%m-%d").date()
        except ValueError:
            continue
        age_days = (target_day - snapshot_day).days
        if 0 <= age_days <= 7 and (candidate / "manifest.json").is_file():
            candidates.append((snapshot_day, candidate))
    if not candidates:
        raise RuntimeError(
            f"No immutable universe snapshot within 7 days before target session {trade_date}"
        )
    snapshot_day, snapshot_dir = max(candidates, key=lambda item: item[0])
    manifest_path = snapshot_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("as_of_date") != snapshot_day.isoformat():
        raise RuntimeError(
            f"Universe manifest date mismatch: directory {snapshot_day.isoformat()}, "
            f"manifest {manifest.get('as_of_date')!r}"
        )
    snapshot_path = snapshot_dir / f"{board}.csv"
    if not snapshot_path.is_file():
        raise RuntimeError(f"Missing immutable {board} universe snapshot: {snapshot_path}")
    stocks, seen = [], set()
    with snapshot_path.open(newline="", encoding="utf-8-sig") as stream:
        for row in csv.DictReader(stream):
            code = (row.get("code") or "").strip()
            name = (row.get("name") or "").strip()
            row_board = (row.get("board") or "").strip()
            if row_board != board:
                continue
            if not code or not name:
                raise RuntimeError(f"Invalid {board} universe row: {row!r}")
            if code in seen:
                raise RuntimeError(f"Duplicate code in {board} universe: {code}")
            seen.add(code)
            _symbol({"code": code})
            stocks.append({"code": code, "name": name, "board": board})
    stocks.sort(key=lambda item: item["code"])
    if len(stocks) < MINIMUMS[board]:
        raise RuntimeError(
            f"{board} universe unexpectedly small: {len(stocks)} (minimum {MINIMUMS[board]})"
        )
    suspension_filter = manifest.get("suspension_filter", {}) or {}
    excluded_suspensions = suspension_filter.get("excluded_by_board", {}).get(board, [])
    return stocks, {
        "as_of_date": manifest["as_of_date"],
        "age_days": (target_day - snapshot_day).days,
        "source_manifest": str(manifest_path),
        "snapshot_path": str(snapshot_path),
        "stock_count": len(stocks),
        "source_provenance": manifest.get("source"),
        "excluded_suspended_codes": [item.get("code") for item in excluded_suspensions],
        "excluded_suspended_count": len(excluded_suspensions),
        "suspension_registry": suspension_filter.get("registry"),
    }


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _read_rows(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))


def _atomic_publish(target: Path, rows: list[dict], expected_codes: set[str], trade_date: str) -> dict:
    """Stage, verify, back up and atomically publish a complete Tencent snapshot."""
    target.parent.mkdir(parents=True, exist_ok=True)
    ordered = sorted(rows, key=lambda item: item["code"])
    if {row["code"] for row in ordered} != expected_codes or len(ordered) != len(expected_codes):
        raise RuntimeError("Refusing to publish an incomplete or duplicate Tencent daily snapshot")
    if any(not _valid_row(row, trade_date, row["code"]) for row in ordered):
        raise RuntimeError("Refusing to publish invalid Tencent daily rows")

    old_sha = _sha256(target) if target.is_file() else None
    version = datetime.now(BJ).strftime("%Y%m%dT%H%M%S%f%z")
    backup_path = None
    if target.is_file():
        backup_dir = target.parent / ".versions"
        backup_dir.mkdir(parents=True, exist_ok=True)
        backup_path = backup_dir / f"{trade_date}.{version}.csv"
        shutil.copy2(target, backup_path)
        if _sha256(backup_path) != old_sha:
            raise RuntimeError("Existing daily snapshot backup SHA256 verification failed")

    fd, temp_name = tempfile.mkstemp(prefix=f".{trade_date}.", suffix=".tmp", dir=target.parent)
    staged = Path(temp_name)
    try:
        with os.fdopen(fd, "w", newline="", encoding="utf-8-sig") as stream:
            writer = csv.DictWriter(stream, fieldnames=CSV_FIELDS, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(ordered)
            stream.flush()
            os.fsync(stream.fileno())
        staged_rows = _read_rows(staged)
        if len(staged_rows) != len(expected_codes) or any(
            not _valid_row(row, trade_date, row["code"]) for row in staged_rows
        ):
            raise RuntimeError("Staged Tencent snapshot failed read-back validation")
        os.replace(staged, target)
    except Exception:
        staged.unlink(missing_ok=True)
        raise
    return {
        "snapshot_path": str(target),
        "snapshot_sha256": _sha256(target),
        "previous_snapshot_sha256": old_sha,
        "backup_path": str(backup_path) if backup_path else None,
        "backup_sha256": _sha256(backup_path) if backup_path else None,
        "persisted_rows": len(ordered),
    }


def _carry_forward_suspension_history(
    stock: dict,
    actual_rows: list[dict],
    session_calendar: list[str],
    trade_date: str,
    override: dict,
) -> dict | None:
    """Build explicit zero-turnover rows only for a verified exchange/company suspension."""
    last_trade_date = str(override.get("last_trade_date") or "")
    actual_by_date = {row["date"]: row for row in actual_rows if row.get("date")}
    last_traded = actual_by_date.get(last_trade_date)
    if not last_traded or not session_calendar or session_calendar[-1] != trade_date:
        return None
    if last_trade_date not in session_calendar:
        return None

    filled, carried_sessions = [], []
    previous = None
    for session in session_calendar:
        if session in actual_by_date:
            previous = actual_by_date[session]
            filled.append(previous)
            continue
        if previous is None or session <= last_trade_date:
            return None
        close = str(previous["close"])
        row = {
            "date": session,
            "code": str(stock["code"]).strip(),
            "name": str(stock["name"]).strip(),
            "open": close,
            "high": close,
            "low": close,
            "close": close,
            "volume": "0",
            "amount": "0",
        }
        filled.append(row)
        previous = row
        carried_sessions.append(session)

    if not filled or filled[-1]["date"] != trade_date:
        return None
    return {
        "target_row": filled[-1],
        "history_rows": filled,
        "details": {
            "trade_date": trade_date,
            "code": str(stock["code"]).strip(),
            "name": str(stock["name"]).strip(),
            "last_trade_date": last_trade_date,
            "carried_sessions": carried_sessions,
            "source": override.get("source"),
            "source_url": override.get("source_url"),
            "reason": override.get("reason"),
        },
    }


def collect_board(board: str, trade_date: str, *, workers: int | None = None, fetcher=None) -> dict:
    if board not in BOARDS:
        raise ValueError(f"Unsupported board: {board!r}")
    datetime.strptime(trade_date, "%Y-%m-%d")
    started = time.monotonic()
    report_dir = results_root("board-daily-collection")
    report_dir.mkdir(parents=True, exist_ok=True)
    report_path = report_dir / f"{board}_tencent_report.json"
    failure_path = report_dir / f"{board}_failed_codes.csv"
    no_trade_path = report_dir / f"{board}_no_trade_carry_forward.csv"
    report = {
        "source": "Tencent Finance newfqkline daily bars; verified suspensions use audited zero-turnover carry-forward",
        "board": board,
        "trade_date": trade_date,
        "run_id": os.getenv("ASHARE_RUN_ID") or os.getenv("GITHUB_RUN_ID") or "local",
        "tested_at_beijing": datetime.now(BJ).isoformat(),
        "verdict": "FAILED_BEFORE_COMPLETION",
        "max_requests_per_stock": MAX_REQUESTS_PER_STOCK,
    }
    try:
        if (
            trade_date == datetime.now(BJ).date().isoformat()
            and datetime.now(BJ).strftime("%H%M%S") < "150000"
        ):
            raise RuntimeError(
                "Tencent same-day daily K-line is not final before 15:00 Beijing time; start the 15:30 collection after 15:00"
            )
        stocks, universe_info = load_universe(board, trade_date)
        worker_count = workers if workers is not None else fetch_workers()
        if not 1 <= worker_count <= MAX_FETCH_WORKERS:
            raise ValueError(f"workers must be between 1 and {MAX_FETCH_WORKERS}")
        request = fetcher or fetch_stock_history
        rows_by_code, history_by_code, errors, attempts = {}, {}, {}, {stock["code"]: 0 for stock in stocks}
        suspension_by_code, no_trade_details = {}, {}

        def one(stock):
            return request(stock, trade_date)

        # First wave is concurrent across the complete board universe.
        with concurrent.futures.ThreadPoolExecutor(max_workers=worker_count) as pool:
            futures = {pool.submit(one, stock): stock for stock in stocks}
            for future in concurrent.futures.as_completed(futures):
                stock = futures[future]
                code = stock["code"]
                attempts[code] += 1
                try:
                    fetched = future.result()
                    if isinstance(fetched, dict) and "target_row" in fetched:
                        history_by_code[code] = fetched.get("history_rows") or (
                            [fetched["target_row"]] if fetched.get("target_row") else []
                        )
                        if fetched.get("target_row") is not None:
                            rows_by_code[code] = fetched["target_row"]
                        elif fetched.get("suspension"):
                            suspension_by_code[code] = fetched["suspension"]
                    else:
                        rows_by_code[code] = fetched
                        history_by_code[code] = [fetched]
                except Exception as exc:
                    errors[code] = repr(exc)[:240]

        def apply_verified_suspensions():
            calendars = [
                sorted({row["date"] for row in rows if row.get("date")})
                for code, rows in history_by_code.items()
                if code not in suspension_by_code
                and any(row.get("date") == trade_date for row in rows)
            ]
            session_calendar = max(calendars, key=len)[-7:] if calendars else []
            for code, override in list(suspension_by_code.items()):
                stock = next(item for item in stocks if item["code"] == code)
                filled = _carry_forward_suspension_history(
                    stock, history_by_code.get(code, []), session_calendar, trade_date, override
                )
                if filled is None:
                    errors[code] = (
                        "verified suspension could not be reconciled to Tencent's seven-session "
                        "board calendar or last-trade row"
                    )
                    continue
                rows_by_code[code] = filled["target_row"]
                history_by_code[code] = filled["history_rows"]
                no_trade_details[code] = filled["details"]
                errors.pop(code, None)

        apply_verified_suspensions()

        # One selective retry only for failed/missing/invalid target rows.
        retry_stocks = [
            stock for stock in stocks
            if stock["code"] not in rows_by_code
            or not _valid_row(rows_by_code[stock["code"]], trade_date, stock["code"])
        ]
        if retry_stocks:
            time.sleep(0.25)
            with concurrent.futures.ThreadPoolExecutor(max_workers=worker_count) as pool:
                futures = {pool.submit(one, stock): stock for stock in retry_stocks}
                for future in concurrent.futures.as_completed(futures):
                    stock = futures[future]
                    code = stock["code"]
                    attempts[code] += 1
                    try:
                        fetched = future.result()
                        if isinstance(fetched, dict) and "target_row" in fetched:
                            history_by_code[code] = fetched.get("history_rows") or (
                                [fetched["target_row"]] if fetched.get("target_row") else []
                            )
                            if fetched.get("target_row") is not None:
                                rows_by_code[code] = fetched["target_row"]
                            elif fetched.get("suspension"):
                                suspension_by_code[code] = fetched["suspension"]
                        else:
                            rows_by_code[code] = fetched
                            history_by_code[code] = [fetched]
                        errors.pop(code, None)
                    except Exception as exc:
                        errors[code] = repr(exc)[:240]

        apply_verified_suspensions()

        expected_codes = {stock["code"] for stock in stocks}
        valid_rows = [
            rows_by_code[code] for code in sorted(expected_codes)
            if code in rows_by_code and _valid_row(rows_by_code[code], trade_date, code)
        ]
        valid_codes = {row["code"] for row in valid_rows}
        failed = [
            {
                "trade_date": trade_date, "board": board, "code": stock["code"],
                "name": stock["name"], "status": "FAIL",
                "request_count": attempts[stock["code"]],
                "error": errors.get(stock["code"], "missing_or_invalid_daily_row_after_two_requests"),
            }
            for stock in stocks if stock["code"] not in valid_codes
        ]
        with failure_path.open("w", newline="", encoding="utf-8-sig") as stream:
            writer = csv.DictWriter(
                stream,
                fieldnames=["trade_date", "board", "code", "name", "status", "request_count", "error"],
            )
            writer.writeheader()
            writer.writerows(failed)

        with no_trade_path.open("w", newline="", encoding="utf-8-sig") as stream:
            writer = csv.DictWriter(
                stream,
                fieldnames=[
                    "trade_date", "code", "name", "last_trade_date",
                    "carried_sessions", "source", "source_url", "reason",
                ],
            )
            writer.writeheader()
            for detail in no_trade_details.values():
                writer.writerow({
                    **detail,
                    "carried_sessions": ",".join(detail["carried_sessions"]),
                })

        persistence = None
        history_persistence = {}
        if len(valid_codes) == len(expected_codes) and not failed:
            daily_dir = data_root() / "boards" / board / "daily"
            target = daily_dir / f"{trade_date}.csv"
            persistence = _atomic_publish(target, valid_rows, expected_codes, trade_date)
            by_date = {}
            for code in sorted(valid_codes):
                for history_row in history_by_code.get(code, []):
                    row_date = str(history_row.get("date", ""))
                    if row_date <= trade_date and _valid_row(history_row, row_date, code):
                        by_date.setdefault(row_date, {})[code] = history_row
            for history_date, date_rows_by_code in sorted(by_date.items()):
                if history_date == trade_date:
                    continue
                history_rows = list(date_rows_by_code.values())
                history_target = daily_dir / f"{history_date}.csv"
                history_persistence[history_date] = _atomic_publish(
                    history_target, history_rows, set(date_rows_by_code), history_date
                )
            verdict = "PASS_100_PERCENT_COVERAGE"
        else:
            verdict = "NEEDS_REVIEW"

        report.update({
            "verdict": verdict,
            "universe": universe_info,
            "universe_count": len(stocks),
            "processed_stocks": len(stocks),
            "successful_stocks": len(valid_codes),
            "failed_code_count": len(failed),
            "valid_rows": len(valid_rows),
            "invalid_rows": len(stocks) - len(valid_rows),
            "stock_session_coverage": round(len(valid_codes) / max(len(expected_codes), 1), 6),
            "fetch_workers": worker_count,
            "max_observed_requests_per_stock": max(attempts.values(), default=0),
            "request_attempts_total": sum(attempts.values()),
            "retry_count": sum(max(0, value - 1) for value in attempts.values()),
            "failed_codes_csv": str(failure_path),
            "persistence": persistence,
            "historical_sessions_persisted": sorted(history_persistence),
            "historical_rows_persisted": sum(item["persisted_rows"] for item in history_persistence.values()),
            "historical_persistence": history_persistence,
            "no_trade_carry_forward_count": len(no_trade_details),
            "no_trade_carry_forward_row_count": sum(
                len(item["carried_sessions"]) for item in no_trade_details.values()
            ),
            "no_trade_carry_forward": list(no_trade_details.values()),
            "no_trade_carry_forward_csv": str(no_trade_path),
            "errors_sample": [
                {"code": code, "error": error} for code, error in list(errors.items())[:100]
            ],
        })
    except Exception as exc:
        report["fatal_error"] = repr(exc)
        report["verdict"] = "FAILED_BEFORE_COMPLETION"
    report["elapsed_seconds"] = round(time.monotonic() - started, 2)
    report["report_path"] = str(report_path)
    report_dir.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
    if report["verdict"] != "PASS_100_PERCENT_COVERAGE":
        raise SystemExit(f"Tencent {board} daily collection failed: {report['verdict']}")
    return report


def main(board_name: str | None = None, *, as_of_date: str | None = None) -> dict:
    board = (board_name or os.getenv("BOARD", "")).strip()
    trade_date = (as_of_date or os.getenv("TRADE_DATE", "")).strip()
    if not trade_date:
        trade_date = datetime.now(BJ).date().isoformat()
    return collect_board(board, trade_date)


if __name__ == "__main__":
    main()
