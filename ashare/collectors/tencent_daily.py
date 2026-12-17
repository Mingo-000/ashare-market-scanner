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
CSV_FIELDS = ["date", "code", "name", "open", "high", "low", "close", "volume", "amount", "is_limit_up"]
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


def _limit_up_flag(row: dict, previous_row: dict | None, board: str, *, early_ipo_window: bool = False) -> str:
    """Return a conservative close-at-upper-limit flag; unknown when reference is unavailable."""
    if early_ipo_window:
        return "unknown"
    if previous_row is None:
        return "unknown"
    try:
        previous_close = float(previous_row["close"])
        close = float(row["close"])
        name = str(row.get("name", "")).strip().upper()
        is_st = "ST" in name
        if board in ("chinext", "star"):
            ratio = 0.20
        elif is_st and str(row.get("date", "")) < "2026-07-06":
            ratio = 0.05
        else:
            ratio = 0.10
        limit_price = math.floor(previous_close * (1 + ratio) * 100 + 0.5 + 1e-9) / 100
        if abs(close / previous_close - 1) > ratio + 0.03 or close > limit_price + 0.01:
            return "unknown"
        return "true" if close >= limit_price - 1e-8 else "false"
    except (KeyError, TypeError, ValueError, OverflowError):
        return "unknown"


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
    stock: dict, trade_date: str, *, http_get=None, sessions: int = 7,
    adjusted_fallback: bool = True,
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
    series_names = ("day", "qfqday", "hfqday") if adjusted_fallback else ("day",)
    for series_name in series_names:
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
    """Fetch exactly one target-date row; never relabel the last prior bar as the target."""
    rows = fetch_historical_rows(stock, trade_date, http_get=http_get, sessions=1)
    matches = [row for row in rows if row["date"] == trade_date]
    if len(matches) != 1:
        last_available = rows[-1]["date"] if rows else None
        raise ValueError(
            f"Tencent has no daily bar for {_symbol(stock)} on {trade_date}; "
            f"last_available_date={last_available}"
        )
    return matches[0]


def fetch_stock_history(stock: dict, trade_date: str, *, http_get=None) -> dict:
    """Fetch the target daily bar and six preceding Tencent sessions in one request."""
    if (
        trade_date == datetime.now(BJ).date().isoformat()
        and datetime.now(BJ).strftime("%H%M%S") < "150000"
    ):
        raise ValueError(
            "Tencent same-day daily K-line is not final before 15:00 Beijing time"
        )
    rows = fetch_historical_rows(stock, trade_date, http_get=http_get, sessions=7)
    target_rows = [row for row in rows if row["date"] == trade_date]
    if len(target_rows) != 1:
        raise ValueError(
            f"Tencent history window has {len(target_rows)} target rows for "
            f"{_symbol(stock)} on {trade_date}; suspended symbols must be excluded "
            "by the date-effective staged-universe filter"
        )
    return {"target_row": target_rows[0], "history_rows": rows}


def fetch_stock(stock: dict, trade_date: str, *, http_get=None) -> dict:
    """Compatibility wrapper returning only the target-date Tencent daily bar."""
    return fetch_stock_history(stock, trade_date, http_get=http_get)["target_row"]


def load_universe(board: str, trade_date: str) -> tuple[list[dict], dict]:
    """Load the selected BaoStock universe for a target date, recording its actual as-of date."""
    if board not in BOARDS:
        raise ValueError(f"Unsupported board: {board!r}")
    target_day = datetime.strptime(trade_date, "%Y-%m-%d").date()
    root = universe_data_root()
    current_manifest_path = root / "universe" / "current_manifest.json"
    if not current_manifest_path.is_file():
        raise RuntimeError(
            f"No prepared current universe for {trade_date}; "
            "the BaoStock universe preparation stage must complete before daily-bar collection"
        )
    manifest = json.loads(current_manifest_path.read_text(encoding="utf-8"))
    requested_date = str(manifest.get("requested_trade_date") or manifest.get("as_of_date") or "")
    as_of_date = str(manifest.get("as_of_date") or "")
    if requested_date != trade_date:
        raise RuntimeError(
            f"Prepared universe target date mismatch: requested {trade_date}, "
            f"manifest target {requested_date!r}"
        )
    if not as_of_date or as_of_date > trade_date:
        raise RuntimeError(f"Prepared universe has invalid as-of date {as_of_date!r} for {trade_date}")
    if manifest.get("source") != "BaoStock query_all_stock":
        raise RuntimeError(
            f"15:30 daily collector requires a BaoStock-sourced universe, got "
            f"{manifest.get('source')!r}"
        )
    snapshot_manifest_path = root / "universe" / "daily" / as_of_date / "manifest.json"
    if not snapshot_manifest_path.is_file():
        raise RuntimeError(f"Missing BaoStock source snapshot manifest: {snapshot_manifest_path}")
    source_manifest = json.loads(snapshot_manifest_path.read_text(encoding="utf-8"))
    if source_manifest.get("as_of_date") != as_of_date or source_manifest.get("source") != "BaoStock query_all_stock":
        raise RuntimeError(f"BaoStock source snapshot manifest is invalid: {snapshot_manifest_path}")
    relative_path = (manifest.get("files") or {}).get(board, {}).get("path")
    snapshot_path = root / relative_path if relative_path else root / "boards" / board / "universe.csv"
    if not snapshot_path.is_file():
        raise RuntimeError(f"Missing selected BaoStock {board} universe: {snapshot_path}")
    stocks, seen = [], set()
    with snapshot_path.open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        if not {"code", "name", "board"}.issubset(reader.fieldnames or []):
            raise RuntimeError(f"BaoStock {board} universe schema is invalid: {snapshot_path}")
        for row in reader:
            code = (row.get("code") or "").strip()
            name = (row.get("name") or "").strip()
            row_board = (row.get("board") or "").strip()
            if row_board != board:
                raise RuntimeError(f"Unexpected board value in {board} universe: {row!r}")
            if not code or not name:
                raise RuntimeError(f"Invalid {board} universe row: {row!r}")
            if code in seen:
                raise RuntimeError(f"Duplicate code in {board} universe: {code}")
            seen.add(code)
            _symbol({"code": code})
            stocks.append({"code": code, "name": name, "board": board})
    stocks.sort(key=lambda item: item["code"])
    expected = int((manifest.get("files") or {}).get(board, {}).get("stock_count", -1))
    if len(stocks) != expected or len(stocks) < MINIMUMS[board]:
        raise RuntimeError(
            f"BaoStock {board} universe count mismatch or below minimum: "
            f"actual={len(stocks)}, manifest={expected}, minimum={MINIMUMS[board]}"
        )
    suspension_filter = manifest.get("suspension_filter", {}) or {}
    excluded_suspensions = suspension_filter.get("excluded_by_board", {}).get(board, [])
    age_days = (target_day - datetime.strptime(as_of_date, "%Y-%m-%d").date()).days
    return stocks, {
        "as_of_date": as_of_date,
        "requested_trade_date": trade_date,
        "age_days": age_days,
        "universe_fallback": as_of_date != trade_date,
        "universe_relation": "previous_trading_day_fallback" if as_of_date != trade_date else "dated_snapshot",
        "source_manifest": str(snapshot_manifest_path),
        "snapshot_path": str(snapshot_path),
        "stock_count": len(stocks),
        "source_provenance": source_manifest.get("source"),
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


def _registered_suspension(code: str, trade_date: str) -> dict | None:
    """Return an officially sourced, date-effective suspension record, if known."""
    from ashare.collectors.preparation.suspension_calendar import normalize_code, suspensions_on
    return suspensions_on(trade_date).get(normalize_code(code))


def collect_board(board: str, trade_date: str, *, workers: int | None = None, fetcher=None) -> dict:
    if board not in BOARDS:
        raise ValueError(f"Unsupported board: {board!r}")
    datetime.strptime(trade_date, "%Y-%m-%d")
    started = time.monotonic()
    report_dir = results_root("board-daily-collection")
    report_dir.mkdir(parents=True, exist_ok=True)
    report_path = report_dir / f"{board}_tencent_report.json"
    failure_path = report_dir / f"{board}_failed_codes.csv"
    report = {
        "source": "Tencent Finance newfqkline daily bars with native turnover amount",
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
                        rows_by_code[code] = fetched["target_row"]
                        history_by_code[code] = fetched.get("history_rows") or [fetched["target_row"]]
                    else:
                        rows_by_code[code] = fetched
                        history_by_code[code] = [fetched]
                except Exception as exc:
                    errors[code] = repr(exc)[:240]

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
                            rows_by_code[code] = fetched["target_row"]
                            history_by_code[code] = fetched.get("history_rows") or [fetched["target_row"]]
                        else:
                            rows_by_code[code] = fetched
                            history_by_code[code] = [fetched]
                        errors.pop(code, None)
                    except Exception as exc:
                        errors[code] = repr(exc)[:240]

        # Derive the daily limit flag from the same unadjusted Tencent session series.
        # The first rows of a very short history window may be an IPO/no-limit period;
        # keep those explicitly false/unknown rather than fabricating a prior close.
        for code, history_rows in history_by_code.items():
            ordered_history = sorted(history_rows, key=lambda item: item.get("date", ""))
            short_window = len(ordered_history) < 7
            for index, history_row in enumerate(ordered_history):
                if history_row.get("date") == trade_date:
                    history_row["is_limit_up"] = _limit_up_flag(
                        history_row,
                        ordered_history[index - 1] if index else None,
                        board,
                        early_ipo_window=short_window and index < 5,
                    )
                    rows_by_code[code] = history_row
                else:
                    # The current universe does not prove historical ST/name status.
                    # Historical flags are filled by the point-in-time backfill task.
                    history_row["is_limit_up"] = "unknown"

        expected_codes = {stock["code"] for stock in stocks}
        valid_rows = [
            rows_by_code[code] for code in sorted(expected_codes)
            if code in rows_by_code and _valid_row(rows_by_code[code], trade_date, code)
        ]
        valid_codes = {row["code"] for row in valid_rows}
        failed = []
        suspended_codes = set()
        for stock in stocks:
            code = stock["code"]
            if code in valid_codes:
                continue
            error = errors.get(code, "missing_or_invalid_daily_row_after_two_requests")
            suspension = _registered_suspension(code, trade_date)
            if suspension:
                suspended_codes.add(code)
                failed.append({
                    "trade_date": trade_date, "board": board, "code": code,
                    "name": stock["name"], "status": "SUSPENDED",
                    "classification": "OFFICIAL_SUSPENSION_REGISTRY",
                    "request_count": attempts[code], "error": error,
                    "suspension_reason": suspension.get("reason", ""),
                    "suspension_source": suspension.get("source_title", ""),
                    "suspension_source_url": suspension.get("source_url", ""),
                })
            else:
                failed.append({
                    "trade_date": trade_date, "board": board, "code": code,
                    "name": stock["name"], "status": "UNRESOLVED",
                    "classification": "NO_VERIFIED_SUSPENSION_EVIDENCE",
                    "request_count": attempts[code], "error": error,
                    "suspension_reason": "", "suspension_source": "",
                    "suspension_source_url": "",
                })
        with failure_path.open("w", newline="", encoding="utf-8-sig") as stream:
            writer = csv.DictWriter(
                stream,
                fieldnames=[
                    "trade_date", "board", "code", "name", "status", "classification",
                    "request_count", "error", "suspension_reason", "suspension_source",
                    "suspension_source_url",
                ],
            )
            writer.writeheader()
            writer.writerows(failed)

        active_expected_codes = expected_codes - suspended_codes
        unresolved = [item for item in failed if item["status"] != "SUSPENDED"]
        persistence = None
        history_persistence = {}
        if len(valid_codes) == len(active_expected_codes) and not unresolved and active_expected_codes:
            daily_dir = data_root() / "boards" / board / "daily"
            target = daily_dir / f"{trade_date}.csv"
            persistence = _atomic_publish(target, valid_rows, active_expected_codes, trade_date)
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
                if history_target.is_file():
                    with history_target.open(newline="", encoding="utf-8-sig") as existing_stream:
                        existing_fields = set(csv.DictReader(existing_stream).fieldnames or [])
                    if "is_limit_up" in existing_fields:
                        continue
                history_persistence[history_date] = _atomic_publish(
                    history_target, history_rows, set(date_rows_by_code), history_date
                )
            verdict = "PASS_WITH_VERIFIED_SUSPENSIONS" if suspended_codes else "PASS_100_PERCENT_COVERAGE"
        else:
            verdict = "NEEDS_REVIEW"

        report.update({
            "verdict": verdict,
            "universe": universe_info,
            "universe_count": len(stocks),
            "processed_stocks": len(stocks),
            "successful_stocks": len(valid_codes),
            "suspended_stock_count": len(suspended_codes),
            "unresolved_stock_count": len(unresolved),
            "failed_code_count": len(unresolved),
            "valid_rows": len(valid_rows),
            "invalid_rows": len(unresolved),
            "stock_session_coverage": round(len(valid_codes) / max(len(active_expected_codes), 1), 6),
            "fetch_workers": worker_count,
            "max_observed_requests_per_stock": max(attempts.values(), default=0),
            "request_attempts_total": sum(attempts.values()),
            "retry_count": sum(max(0, value - 1) for value in attempts.values()),
            "failed_codes_csv": str(failure_path),
            "persistence": persistence,
            "historical_sessions_persisted": sorted(history_persistence),
            "historical_rows_persisted": sum(item["persisted_rows"] for item in history_persistence.values()),
            "historical_persistence": history_persistence,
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
    if report["verdict"] not in ("PASS_100_PERCENT_COVERAGE", "PASS_WITH_VERIFIED_SUSPENSIONS"):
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
