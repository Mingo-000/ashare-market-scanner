"""Two independent Sina market-data tasks: weekly constituents and intraday index snapshots."""
from __future__ import annotations

import ast
import csv
import hashlib
import json
import os
import re
import shutil
import tempfile
import time
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import requests

from ashare.storage.paths import data_root, diagnostics_root

BJ = timezone(timedelta(hours=8))
INDUSTRY_URL = "https://vip.stock.finance.sina.com.cn/q/view/newSinaHy.php"
CONCEPT_URL = "https://money.finance.sina.com.cn/q/view/newFLJK.php"
MEMBER_COUNT_URL = (
    "https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/"
    "Market_Center.getHQNodeStockCount"
)
MEMBER_DATA_URL = (
    "https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/"
    "Market_Center.getHQNodeData"
)
BOARD_TREE_URL = (
    "https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/"
    "Market_Center.getHQNodes"
)
VERSIONS = ("0926", "0945", "1030", "1045", "1110", "1420", "1440", "1530")

# User-approved fixed acceptance count for this Sina board. Sina's independent
# count endpoint reports 153, while its paginated membership endpoint and
# aggregate board list consistently expose 155 unique constituents.
ACCEPTED_MEMBER_COUNTS = {
    ("industry", "new_swzz"): 155,
}
MEMBER_FIELDS = [
    "snapshot_date", "source", "sector_type", "sector_code", "sector_name",
    "stock_code", "market", "stock_name", "historical_membership",
    "collected_at", "snapshot_version",
]
MASTER_FIELDS = [
    "source", "sector_type", "sector_code", "sector_name", "taxonomy_path",
    "index_available", "index_source", "first_seen_at", "last_seen_at",
    "member_count_expected", "member_count_actual", "membership_status",
    "snapshot_date", "snapshot_version",
]
INDEX_FIELDS = [
    "trade_date", "source", "sector_type", "sector_code", "sector_name",
    "index_source", "company_count", "average_price", "change_amount", "change_pct",
    "volume", "amount", "turnover_rate", "open", "close", "high", "low",
    "top_stock_code", "top_stock_name", "top_stock_change_pct",
    "top_stock_price", "top_stock_change_amount", "source_timestamp",
    "collected_at", "snapshot_version",
]


class SinaCircuitBreakerOpen(RuntimeError):
    pass


def _number(value):
    try:
        text = str(value).strip().replace(",", "")
        if not text or text.lower() in {"nan", "none", "null", "--"}:
            return None
        result = float(text)
        return result if result == result and abs(result) != float("inf") else None
    except (TypeError, ValueError):
        return None


def _json_payload(text):
    raw = str(text or "").strip()
    if re.fullmatch(r"\d+", raw):
        return int(raw)
    start = min((p for p in (raw.find("{"), raw.find("[")) if p >= 0), default=-1)
    end = max(raw.rfind("}"), raw.rfind("]"))
    if start < 0 or end < start:
        raise ValueError("Sina response contains no JSON object or array")
    body = raw[start:end + 1]
    try:
        return json.loads(body)
    except json.JSONDecodeError:
        # Legacy Sina member endpoints may emit JavaScript literals with
        # unquoted keys and undefined/null/boolean values.
        body = re.sub(r'([{,]\s*)([A-Za-z_$][\w$]*)(\s*:)', r'\1"\2"\3', body)
        body = re.sub(r'\bundefined\b|\bnull\b|\bNaN\b|\bInfinity\b', 'None', body)
        body = re.sub(r'\btrue\b', 'True', body)
        body = re.sub(r'\bfalse\b', 'False', body)
        return ast.literal_eval(body)


def _market(code, symbol=""):
    prefix = str(symbol or "").lower()[:2]
    if prefix:
        return {"sh": "SH", "sz": "SZ", "bj": "BJ"}.get(prefix, "")
    if str(code).startswith(("60", "68", "90")):
        return "SH"
    if str(code).startswith(("00", "30", "20")):
        return "SZ"
    if str(code).startswith(("43", "83", "87", "92")):
        return "BJ"
    return ""


def _stock_identity(item):
    symbol = str(item.get("symbol") or "").strip()
    raw = str(item.get("code") or (symbol[-6:] if symbol else "")).strip()
    if raw.endswith(".0"):
        raw = raw[:-2]
    digits = "".join(ch for ch in raw if ch.isdigit())
    market = _market(digits, symbol)
    if len(digits) != 6 or digits == "000000" or not market:
        raise ValueError(f"Invalid Sina constituent identity: code={raw!r}, symbol={symbol!r}")
    return digits, market


def _walk_sina_nodes(obj, path=()):
    """Extract leaf board nodes from Sina's nested getHQNodes taxonomy tree."""
    found = []
    if isinstance(obj, list):
        if len(obj) >= 3 and isinstance(obj[0], str) and isinstance(obj[2], str) and obj[2]:
            joined = "/".join(path)
            if "行业" in joined or "概念" in joined:
                sector_type = "industry" if "行业" in joined else "concept"
                found.append({
                    "sector_type": sector_type,
                    "sector_code": str(obj[2]).strip(),
                    "sector_name": str(obj[0]).strip(),
                    "taxonomy_path": joined,
                    "index_available": False,
                    "index_source": "",
                })
        next_path = path + ((obj[0],) if obj and isinstance(obj[0], str) else ())
        for item in obj:
            found.extend(_walk_sina_nodes(item, next_path))
    return found


def _write_csv(path, rows, fields):
    with Path(path).open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def is_trading_day(trade_date, calendar_provider=None):
    """Return True only when the exchange calendar marks the date as a session."""
    if calendar_provider is None:
        from ashare.providers.baostock import get_trade_dates
        calendar_provider = get_trade_dates
    sessions = calendar_provider(trade_date, trade_date)
    return trade_date in set(sessions or [])


def _read_csv(path):
    with Path(path).open("r", newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def _sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


class SinaClient:
    """Sina webpage endpoint client with bounded retries and a circuit breaker."""

    def __init__(self, session=None, sleep=time.sleep, max_attempts=3, page_size=100):
        self.session = session or requests.Session()
        self.sleep = sleep
        self.max_attempts = max(1, int(max_attempts))
        self.page_size = max(1, min(100, int(page_size)))
        self.consecutive_failures = 0
        self.breaker_open = False
        self.http_log = []
        self.session.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                "Chrome/131.0 Safari/537.36"
            ),
            "Referer": "https://vip.stock.finance.sina.com.cn/mkt/",
            "Accept": "application/json,text/plain,*/*",
        })

    def request(self, url, params=None):
        if self.breaker_open:
            raise SinaCircuitBreakerOpen("Sina circuit breaker is open")
        last_error = None
        for attempt in range(1, self.max_attempts + 1):
            started = time.monotonic()
            status = None
            try:
                response = self.session.get(url, params=params, timeout=25)
                status = response.status_code
                self.http_log.append({
                    "url": response.url, "http_status": status,
                    "attempt": attempt,
                    "elapsed_seconds": round(time.monotonic() - started, 3),
                })
                if status in (401, 403, 429):
                    self.breaker_open = True
                    raise requests.HTTPError(
                        f"Sina HTTP {status}; circuit breaker opened", response=response
                    )
                response.raise_for_status()
                self.consecutive_failures = 0
                return response
            except Exception as exc:
                last_error = exc
                if not self.http_log or self.http_log[-1].get("attempt") != attempt:
                    response = getattr(exc, "response", None)
                    self.http_log.append({
                        "url": getattr(response, "url", url),
                        "http_status": getattr(response, "status_code", status),
                        "attempt": attempt,
                        "elapsed_seconds": round(time.monotonic() - started, 3),
                        "error": repr(exc)[:500],
                    })
                status = getattr(getattr(exc, "response", None), "status_code", status)
                if status in (401, 403, 429):
                    self.breaker_open = True
                    raise
                if status is not None and 400 <= status < 500:
                    break
                if attempt < self.max_attempts:
                    self.sleep(float(attempt))
        self.consecutive_failures += 1
        if self.consecutive_failures >= 3:
            self.breaker_open = True
        raise RuntimeError(
            f"Sina request failed after {self.max_attempts} attempt(s): {last_error!r}"
        ) from last_error

    def status_counts(self):
        return dict(Counter(str(row.get("http_status")) for row in self.http_log))

    def get_board_tree(self):
        """Return the broad industry/concept membership taxonomy from Sina."""
        response = self.request(BOARD_TREE_URL)
        if not getattr(response, "encoding", None) or response.encoding.lower() in {"iso-8859-1", "ascii"}:
            response.encoding = getattr(response, "apparent_encoding", None) or "gb2312"
        payload = _json_payload(response.text)
        nodes = _walk_sina_nodes(payload)
        unique = {}
        for row in nodes:
            key = (row["sector_type"], row["sector_code"])
            unique.setdefault(key, row)
        if not unique:
            raise ValueError("Sina getHQNodes returned no industry/concept leaf boards")
        return list(unique.values())

    def get_sector_spot(self):
        """Return the union of Sina's published industry and concept spot lists.

        Sina exposes multiple industry taxonomies. We retain both, and record
        the endpoint that supplied each board; the broader getHQNodes tree is
        maintained separately as the membership universe.
        """
        endpoints = (
            ("industry", "newSinaHy", INDUSTRY_URL, {}),
            ("industry", "newFLJK_industry", CONCEPT_URL, {"param": "industry"}),
            ("concept", "newFLJK_concept", CONCEPT_URL, {"param": "class"}),
        )
        spot_map = {}
        self.sector_endpoint_counts = {}
        for sector_type, source_name, url, params in endpoints:
            response = self.request(url, params=params)
            if not getattr(response, "encoding", None) or response.encoding.lower() in {"iso-8859-1", "ascii"}:
                response.encoding = getattr(response, "apparent_encoding", None) or "gb2312"
            payload = _json_payload(response.text)
            if not isinstance(payload, dict) or not payload:
                raise ValueError(f"Sina {source_name} endpoint returned no board rows")
            self.sector_endpoint_counts[source_name] = len(payload)
            seen = set()
            for key, value in payload.items():
                parts = str(value).split(",")
                if len(parts) < 13:
                    raise ValueError(
                        f"Sina {source_name} row {key!r} has {len(parts)} fields; expected 13"
                    )
                code, name = str(key or parts[0]).strip(), str(parts[1]).strip()
                if not code or not name or code in seen:
                    raise ValueError(f"Sina {source_name} has invalid/duplicate board {code!r}")
                seen.add(code)
                spot_map[(sector_type, code)] = {
                    "sector_type": sector_type, "sector_code": code, "sector_name": name,
                    "taxonomy_path": "", "index_available": True, "index_source": source_name,
                    "company_count": _number(parts[2]), "average_price": _number(parts[3]),
                    "change_amount": _number(parts[4]), "change_pct": _number(parts[5]),
                    "volume": _number(parts[6]), "amount": _number(parts[7]),
                    "top_stock_code": str(parts[8]).strip(),
                    "top_stock_change_pct": _number(parts[9]),
                    "top_stock_price": _number(parts[10]),
                    "top_stock_change_amount": _number(parts[11]),
                    "top_stock_name": str(parts[12]).strip(),
                }
        return list(spot_map.values())

    def get_member_count(self, sector_code):
        response = self.request(MEMBER_COUNT_URL, params={"node": sector_code})
        raw = str(response.text or "").strip()
        if raw == "[]":
            return 0
        # This endpoint commonly returns a bare numeric string, sometimes
        # quoted or formatted with a trailing decimal suffix.
        bare_number = re.fullmatch(r"""["']?(\d+)(?:\.0+)?["']?;?""", raw)
        if bare_number:
            count = int(bare_number.group(1))
        else:
            try:
                payload = _json_payload(raw)
            except Exception as exc:
                raise ValueError(
                    f"Invalid Sina member count for {sector_code}; "
                    f"HTTP {response.status_code}; body={raw[:240]!r}"
                ) from exc
            if isinstance(payload, (int, float)):
                count = int(payload)
            elif isinstance(payload, str) and payload.strip().isdigit():
                count = int(payload.strip())
            else:
                match = re.search(r"\d+", str(payload))
                if not match:
                    raise ValueError(
                        f"Invalid Sina member count for {sector_code}; body={raw[:240]!r}"
                    )
                count = int(match.group(0))
        if count < 0:
            raise ValueError(f"Negative Sina member count for {sector_code}")
        return count

    def get_members_page(self, sector_code, page=1):
        response = self.request(
            MEMBER_DATA_URL,
            params={
                "page": str(page), "num": str(self.page_size), "sort": "symbol",
                "asc": "1", "node": sector_code, "symbol": "", "_s_r_a": "page",
            },
        )
        if not getattr(response, "encoding", None) or response.encoding.lower() in {"iso-8859-1", "ascii"}:
            response.encoding = getattr(response, "apparent_encoding", None) or "gb2312"
        payload = _json_payload(response.text)
        if isinstance(payload, dict):
            payload = payload.get("data", payload.get("items", []))
        if not isinstance(payload, list):
            raise ValueError(f"Sina member page for {sector_code} is not a list")
        return [item for item in payload if isinstance(item, dict)]

    def get_members(self, sector_code, expected_count=None):
        # Read every page through the first short page. Production baseline
        # callers supply the independent count; the collector checks the unique
        # normalized member count against it after duplicate rows are removed.
        rows = []
        for page in range(1, 101):
            page_rows = self.get_members_page(sector_code, page)
            if len(page_rows) > self.page_size:
                raise ValueError(
                    f"Sina page {page} exceeded page_size={self.page_size} for {sector_code}"
                )
            rows.extend(page_rows)
            if self.breaker_open:
                raise SinaCircuitBreakerOpen("Sina breaker opened during member pagination")
            if len(page_rows) < self.page_size:
                break
        else:
            raise ValueError(f"Sina member pagination exceeded 100 pages for {sector_code}")

        if not rows:
            # An empty member page is valid only when the independent count
            # endpoint confirms zero. Reuse a caller-supplied count to avoid
            # issuing the same count request twice.
            count = expected_count if expected_count is not None else self.get_member_count(sector_code)
            if count != 0:
                raise ValueError(
                    f"Sina member page is empty but count endpoint reports {count} for {sector_code}"
                )
            return rows
        # The independent count endpoint is not authoritative: live Sina
        # boards can return a different count from the fully paginated member
        # pages. Pagination completion (first short page) is the collection
        # boundary; the caller records count discrepancies for audit.
        return rows


def is_last_trading_day_of_week(trade_date, calendar_provider=None):
    """Use the exchange calendar; do not assume Friday is always a trading day."""
    current = date.fromisoformat(trade_date)
    sunday = current + timedelta(days=6 - current.weekday())
    if calendar_provider is None:
        from ashare.providers.baostock import get_trade_dates
        calendar_provider = get_trade_dates
    sessions = calendar_provider(trade_date, sunday.isoformat())
    return bool(sessions) and sessions[-1] == trade_date


class MarketConstituentsCollector:
    """Publish one immutable full baseline; weekly native-delta refresh is gated."""

    def __init__(self, data_dir=None, report_dir=None, client=None):
        self.data_dir = Path(data_dir) if data_dir is not None else (
            data_root() / "market_context" / "sina_sectors"
        )
        self.report_dir = Path(report_dir) if report_dir is not None else (
            diagnostics_root() / "market-constituents-sina"
        )
        self.client = client or SinaClient()

    @staticmethod
    def latest_snapshot_dir(data_dir):
        root = Path(data_dir) / "members" / "snapshots"
        if not root.is_dir():
            return None
        candidates = [
            path for path in root.iterdir()
            if path.is_dir() and (path / "manifest.json").is_file()
            and (path / "sector_master.csv").is_file()
            and (path / "members.csv").is_file()
        ]
        return sorted(candidates, key=lambda path: path.name)[-1] if candidates else None

    def _save_audit(self, audit):
        self.report_dir.mkdir(parents=True, exist_ok=True)
        run_id = os.getenv("ASHARE_RUN_ID") or os.getenv("GITHUB_RUN_ID") or "local"
        path = self.report_dir / f"{audit['snapshot_date']}_{audit['mode']}_{run_id}.json"
        path.write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")
        audit["report_path"] = str(path)
        return audit

    def collect_members_snapshot(
        self, trade_date=None, now=None, mode="baseline",
        is_last_trading_day=None, calendar_provider=None, sector_type=None,
    ):
        if sector_type not in (None, "industry", "concept"):
            raise ValueError("sector_type must be industry, concept, or None")
        now = now or datetime.now(BJ)
        trade_date = trade_date or now.date().isoformat()
        mode = str(mode).lower()
        if mode not in {"baseline", "weekly"}:
            raise ValueError("mode must be baseline or weekly")
        audit = {
            "created_at": now.isoformat(), "snapshot_date": trade_date,
            "mode": mode, "sector_type": sector_type, "source": "sina", "status": "IN_PROGRESS",
            "collection_method": "one_time_full_baseline" if mode == "baseline" else "weekly_full_snapshot",
            "source_native_incremental": False,
            "sectors_total": 0, "sectors_fetched": 0, "members_total": 0,
            "errors": [], "warnings": [],
        }
        if mode == "weekly":
            try:
                if is_last_trading_day is None:
                    is_last_trading_day = is_last_trading_day_of_week(
                        trade_date, calendar_provider=calendar_provider
                    )
            except Exception as exc:
                audit.update({
                    "status": "CALENDAR_CHECK_FAILED",
                    "message": "Unable to determine the final trading session of the week",
                    "calendar_error": repr(exc),
                    "collection_method": "not_started",
                })
                return self._save_audit(audit)
            if not is_last_trading_day:
                audit.update({
                    "status": "SKIPPED_NOT_LAST_TRADING_DAY",
                    "message": "Weekly full snapshot runs only on the final trading session of each week",
                    "collection_method": "not_started",
                })
                return self._save_audit(audit)
        previous_dir = self.latest_snapshot_dir(self.data_dir)
        if mode == "weekly":
            snapshot_root = self.data_dir / "members" / "snapshots"
            baseline_dirs = []
            if snapshot_root.is_dir():
                for candidate in snapshot_root.iterdir():
                    manifest_path = candidate / "manifest.json"
                    if candidate.is_dir() and manifest_path.is_file():
                        try:
                            manifest_data = json.loads(manifest_path.read_text(encoding="utf-8"))
                        except Exception:
                            continue
                        if manifest_data.get("mode") == "baseline" and manifest_data.get("status") == "PASS":
                            baseline_dirs.append(candidate)
            if not baseline_dirs:
                audit.update({
                    "status": "BLOCKED_BASELINE_NOT_INITIALIZED",
                    "message": "The first complete Sina industry/concept constituent baseline must be published before weekly refresh",
                    "collection_method": "not_started",
                })
                return self._save_audit(audit)
        final_dir = self.data_dir / "members" / "snapshots" / f"{trade_date}_{mode}"
        if final_dir.is_dir():
            manifest = json.loads((final_dir / "manifest.json").read_text(encoding="utf-8"))
            audit.update({
                "status": "SKIPPED_ALREADY_COLLECTED", "snapshot_dir": str(final_dir),
                "members_total": manifest.get("members_total", 0),
                "sectors_total": manifest.get("sectors_total", 0),
            })
            return self._save_audit(audit)
        if mode == "baseline" and previous_dir is not None:
            audit.update({"status": "ALREADY_INITIALIZED", "existing_snapshot_dir": str(previous_dir)})
            return self._save_audit(audit)
        try:
            spot_rows = self.client.get_sector_spot()
            tree_rows = (
                self.client.get_board_tree()
                if hasattr(self.client, "get_board_tree") else list(spot_rows)
            )
            tree_keys = {
                (row["sector_type"], row["sector_code"]) for row in tree_rows
            }
            spot_keys = {
                (row["sector_type"], row["sector_code"]) for row in spot_rows
            }
            audit["source_spot_board_counts"] = {
                kind: sum(row["sector_type"] == kind for row in spot_rows)
                for kind in ("industry", "concept")
            }
            audit["universe_comparison"] = {
                "tree_total": len(tree_keys),
                "spot_total": len(spot_keys),
                "tree_and_spot_overlap": len(tree_keys & spot_keys),
                "tree_only_membership_boards": len(tree_keys - spot_keys),
                "spot_only_boards": len(spot_keys - tree_keys),
            }
            sector_map = {}
            for node in tree_rows:
                key = (node["sector_type"], node["sector_code"])
                sector_map.setdefault(key, {
                    "sector_type": node["sector_type"],
                    "sector_code": node["sector_code"],
                    "sector_name": node["sector_name"],
                    "taxonomy_path": node.get("taxonomy_path", ""),
                    "index_available": False,
                    "index_source": "",
                })
            for spot in spot_rows:
                key = (spot["sector_type"], spot["sector_code"])
                sector_map.setdefault(key, {
                    "sector_type": spot["sector_type"],
                    "sector_code": spot["sector_code"],
                    "sector_name": spot["sector_name"],
                    "taxonomy_path": "",
                    "index_available": True,
                    "index_source": spot.get("index_source", ""),
                })
                sector_map[key].update({
                    "sector_name": spot["sector_name"],
                    "index_available": True,
                    "index_source": spot.get("index_source", ""),
                })
            sectors = list(sector_map.values())
            if sector_type is not None:
                sectors = [row for row in sectors if row["sector_type"] == sector_type]
                if not sectors:
                    raise RuntimeError(f"Sina returned no {sector_type} board rows")
        except Exception as exc:
            audit.update({
                "status": "FAILED", "fatal_error": repr(exc),
                "http_status_counts": self.client.status_counts(),
                "circuit_breaker_open": self.client.breaker_open,
            })
            return self._save_audit(audit)

        audit["sector_tree_total"] = len(tree_rows)
        audit["tree_type_counts"] = {
            kind: sum(row["sector_type"] == kind for row in tree_rows)
            for kind in ("industry", "concept")
        }
        audit["spot_endpoint_counts"] = getattr(
            self.client, "sector_endpoint_counts", {}
        )
        audit["sector_type_counts"] = {
            kind: sum(row["sector_type"] == kind for row in sectors)
            for kind in ("industry", "concept")
        }
        audit["index_available_sectors"] = sum(
            bool(row.get("index_available")) for row in sectors
        )
        audit["sectors_total"] = len(sectors)
        rows, master_rows, errors = [], [], []
        for index, sector in enumerate(sectors, 1):
            key = (sector["sector_type"], sector["sector_code"])
            try:
                reported_count = self.client.get_member_count(sector["sector_code"])
                expected = ACCEPTED_MEMBER_COUNTS.get(key, reported_count)
                if expected != reported_count:
                    audit.setdefault("accepted_count_overrides", []).append({
                        "sector_type": sector["sector_type"],
                        "sector_code": sector["sector_code"],
                        "source_count_reported": reported_count,
                        "accepted_count": expected,
                        "reason": "user_approved_155_unique_constituents",
                    })
                source_members = self.client.get_members(
                    sector["sector_code"], expected_count=expected
                )
                normalized, seen = [], {}
                duplicate_codes = []
                invalid_placeholder_rows = 0
                for item in source_members:
                    try:
                        code, market = _stock_identity(item)
                    except ValueError:
                        # Some zero-member legacy taxonomy nodes return one
                        # non-stock placeholder row. Ignore it only when the
                        # independent endpoint also reports zero; otherwise
                        # fail closed rather than discarding a possible member.
                        if expected == 0:
                            invalid_placeholder_rows += 1
                            continue
                        raise
                    stock_name = str(item.get("name") or "").strip()
                    if code in seen:
                        previous = seen[code]
                        if previous["market"] != market:
                            raise ValueError(f"conflicting duplicate constituent market for {code}")
                        if previous["stock_name"] and stock_name and previous["stock_name"] != stock_name:
                            raise ValueError(f"conflicting duplicate constituent name for {code}")
                        if not previous["stock_name"] and stock_name:
                            previous["stock_name"] = stock_name
                        duplicate_codes.append(code)
                        continue
                    row = {
                        "snapshot_date": trade_date, "source": "sina",
                        "sector_type": sector["sector_type"], "sector_code": sector["sector_code"],
                        "sector_name": sector["sector_name"], "stock_code": code,
                        "market": market, "stock_name": stock_name,
                        "historical_membership": False, "collected_at": now.isoformat(),
                        "snapshot_version": mode.upper(),
                    }
                    seen[code] = row
                    normalized.append(row)
                if expected > 0 and not normalized:
                    raise ValueError(
                        f"Sina member pages returned no valid constituents while "
                        f"count endpoint reports {expected} for {sector['sector_code']}"
                    )
                if len(normalized) != expected or invalid_placeholder_rows:
                    audit.setdefault("count_endpoint_discrepancies", []).append({
                        "sector_type": sector["sector_type"],
                        "sector_code": sector["sector_code"],
                        "sector_name": sector["sector_name"],
                        "count_endpoint": expected,
                        "unique_members_from_pages": len(normalized),
                        "invalid_placeholder_rows_ignored": invalid_placeholder_rows,
                        "resolution": "use_fully_paginated_valid_unique_members",
                    })
                if duplicate_codes:
                    audit.setdefault("warnings", []).append({
                        "sector_type": sector["sector_type"],
                        "sector_code": sector["sector_code"],
                        "warning": "duplicate_constituents_deduplicated",
                        "duplicate_count": len(duplicate_codes),
                        "duplicate_stock_codes": sorted(set(duplicate_codes)),
                    })
                master_rows.append({
                    "source": "sina", "sector_type": sector["sector_type"],
                    "sector_code": sector["sector_code"], "sector_name": sector["sector_name"],
                    "taxonomy_path": sector.get("taxonomy_path", ""),
                    "index_available": bool(sector.get("index_available")),
                    "index_source": sector.get("index_source", ""),
                    "first_seen_at": trade_date,
                    "last_seen_at": trade_date, "member_count_expected": expected,
                    "member_count_actual": len(normalized),
                    "membership_status": (
                        "EMPTY_VALID" if len(normalized) == 0
                        else "COMPLETE" if len(normalized) == expected
                        else "COMPLETE_COUNT_DISCREPANCY"
                    ),
                    "snapshot_date": trade_date, "snapshot_version": mode.upper(),
                })
                rows.extend(normalized)
                audit["sectors_fetched"] += 1
            except Exception as exc:
                errors.append({
                    "sector_type": sector["sector_type"], "sector_code": sector["sector_code"],
                    "sector_name": sector["sector_name"], "error": repr(exc),
                    "circuit_breaker_open": self.client.breaker_open,
                })
                if self.client.breaker_open:
                    audit["circuit_breaker_open"] = True
                    break
            if index % 25 == 0:
                print(f"Sina constituents progress {index}/{len(sectors)}", flush=True)

        audit["sectors_attempted"] = min(len(sectors), audit["sectors_fetched"] + len(errors))
        audit["sectors_unattempted"] = len(sectors) - audit["sectors_attempted"]
        audit["sectors_missing"] = [
            f"{row['sector_type']}:{row['sector_code']}" for row in errors
        ]
        audit["errors"] = errors
        audit["members_total"] = len(rows)
        audit["http_request_count"] = len(self.client.http_log)
        audit["http_status_counts"] = self.client.status_counts()
        audit["failed_requests"] = [
            row for row in self.client.http_log
            if row.get("error") or row.get("http_status") not in (200, 201)
        ][:100]
        audit["circuit_breaker_open"] = self.client.breaker_open
        expected_keys = {(row["sector_type"], row["sector_code"]) for row in sectors}
        actual_keys = {(row["sector_type"], row["sector_code"]) for row in master_rows}
        if errors or expected_keys != actual_keys or self.client.breaker_open:
            audit.update({
                "status": "PARTIAL",
                "coverage": round(len(actual_keys) / max(len(expected_keys), 1), 6),
                "previous_snapshot_preserved": str(previous_dir) if previous_dir else None,
            })
            return self._save_audit(audit)

        root = self.data_dir / "members" / "snapshots"
        root.mkdir(parents=True, exist_ok=True)
        stage = Path(tempfile.mkdtemp(prefix=".sina-staging-", dir=root))
        try:
            _write_csv(stage / "sector_master.csv", master_rows, MASTER_FIELDS)
            _write_csv(stage / "members.csv", rows, MEMBER_FIELDS)
            manifest = {
                "snapshot_id": f"{trade_date}_{mode}", "snapshot_date": trade_date,
                "mode": mode, "source": "sina", "status": "PASS",
                "collection_method": "one_time_full_baseline" if mode == "baseline" else "weekly_full_snapshot",
                "source_native_incremental": False,
                "previous_snapshot_dir": str(previous_dir) if mode == "weekly" and previous_dir else None,
                "sectors_total": len(master_rows), "members_total": len(rows),
                "index_available_sectors": sum(bool(row["index_available"]) for row in master_rows),
                "membership_only_sectors": sum(not bool(row["index_available"]) for row in master_rows),
                "sector_tree_total": audit.get("sector_tree_total", 0),
                "tree_type_counts": audit.get("tree_type_counts", {}),
                "sector_type_counts": {
                    kind: sum(row["sector_type"] == kind for row in master_rows)
                    for kind in ("industry", "concept")
                },
                "spot_endpoint_counts": audit.get("spot_endpoint_counts", {}),
                "source_spot_board_counts": audit.get("source_spot_board_counts", {}),
                "universe_comparison": audit.get("universe_comparison", {}),
                "accepted_count_overrides": audit.get("accepted_count_overrides", []),
                "sectors_with_members": sum(row["membership_status"] == "COMPLETE" for row in master_rows),
                "sectors_valid_empty": sum(row["membership_status"] == "EMPTY_VALID" for row in master_rows),
                "http_request_count": len(self.client.http_log),
                "http_status_counts": self.client.status_counts(),
                "files_sha256": {
                    name: _sha256(stage / name) for name in ("sector_master.csv", "members.csv")
                },
            }
            (stage / "manifest.json").write_text(
                json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            if final_dir.exists():
                raise FileExistsError(f"Refusing to overwrite existing snapshot: {final_dir}")
            stage.rename(final_dir)
        except Exception:
            shutil.rmtree(stage, ignore_errors=True)
            raise
        audit.update({
            "status": "PASS", "coverage": 1.0, "snapshot_dir": str(final_dir),
            "manifest": manifest,
        })
        return self._save_audit(audit)


class MarketIndexCollector:
    """Fetch only the current Sina industry/concept aggregates for one timepoint."""

    def __init__(self, data_dir=None, report_dir=None, client=None):
        self.data_dir = Path(data_dir) if data_dir is not None else (
            data_root() / "market_context" / "sina_sectors"
        )
        self.report_dir = Path(report_dir) if report_dir is not None else (
            diagnostics_root() / "market-indices-sina"
        )
        self.client = client or SinaClient(max_attempts=2)

    @staticmethod
    def _validate_existing_snapshot(output, trade_date, snapshot_version):
        """Validate a same-session Sina file before issuing a current-run reuse receipt."""
        with Path(output).open("r", newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            missing_fields = set(INDEX_FIELDS) - set(reader.fieldnames or [])
            if missing_fields:
                raise ValueError("Existing Sina snapshot is missing columns: " + ", ".join(sorted(missing_fields)))
            rows = list(reader)
        if not rows:
            raise ValueError("Existing Sina snapshot is empty")

        is_live = bool(re.fullmatch(r"live_\\d{12}", str(snapshot_version)))
        cutoff = None if is_live else datetime.combine(
            date.fromisoformat(trade_date),
            datetime.strptime(snapshot_version, "%H%M").time(),
        ).replace(tzinfo=BJ)
        latest_collected_at = None
        seen = set()
        required_values = ("company_count", "average_price", "change_amount", "change_pct", "volume", "amount")
        for row in rows:
            if row.get("trade_date") != trade_date:
                raise ValueError("Existing Sina snapshot trade_date mismatch")
            if row.get("snapshot_version") != snapshot_version:
                raise ValueError("Existing Sina snapshot version mismatch")
            if row.get("source") != "sina":
                raise ValueError("Existing Sina snapshot source mismatch")
            sector_type = str(row.get("sector_type") or "")
            sector_code = str(row.get("sector_code") or "").strip()
            if sector_type not in {"industry", "concept"} or not sector_code:
                raise ValueError("Existing Sina snapshot has an invalid sector identity")
            key = (sector_type, sector_code)
            if key in seen:
                raise ValueError(f"Existing Sina snapshot contains duplicate sector {key!r}")
            seen.add(key)
            if any(row.get(field) in (None, "") for field in required_values):
                raise ValueError(f"Existing Sina snapshot has incomplete values for {key!r}")
            try:
                collected_at = datetime.fromisoformat(str(row.get("collected_at") or ""))
            except ValueError as exc:
                raise ValueError("Existing Sina snapshot has an invalid collected_at timestamp") from exc
            if collected_at.tzinfo is None:
                raise ValueError("Existing Sina snapshot collected_at must include a timezone")
            collected_at = collected_at.astimezone(BJ)
            if collected_at.date().isoformat() != trade_date:
                raise ValueError("Existing Sina snapshot was not collected on its trade date")
            if is_live and collected_at.strftime("%H%M%S%f") != snapshot_version[5:]:
                raise ValueError("Existing live Sina snapshot timestamp does not match its version")
            if snapshot_version == "1440" and not cutoff <= collected_at <= cutoff + timedelta(minutes=5):
                raise ValueError("Existing 14:40 Sina snapshot was collected outside the 14:40-14:45 window")
            if latest_collected_at is None or collected_at > latest_collected_at:
                latest_collected_at = collected_at
        return {"rows_total": len(rows), "collected_at_bj": latest_collected_at.isoformat(timespec="microseconds")}

    def _save_audit(self, audit):
        self.report_dir.mkdir(parents=True, exist_ok=True)
        run_id = os.getenv("ASHARE_RUN_ID") or os.getenv("GITHUB_RUN_ID") or "local"
        path = self.report_dir / f"{audit['trade_date']}_{audit['snapshot_version']}_{run_id}.json"
        path.write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")
        audit["report_path"] = str(path)
        return audit

    def collect_snapshot(
        self, snapshot_version, trade_date=None, now=None,
        trading_day=None, calendar_provider=None,
    ):
        is_live = bool(re.fullmatch(r"live_\\d{12}", str(snapshot_version)))
        if snapshot_version not in VERSIONS and not is_live:
            raise ValueError(f"snapshot_version must be one of {VERSIONS} or live_HHMMSSffffff")
        now = now or datetime.now(BJ)
        trade_date = trade_date or now.date().isoformat()
        output = self.data_dir / "daily" / f"{trade_date}_{snapshot_version}.csv"
        audit = {
            "created_at": now.isoformat(), "trade_date": trade_date,
            "snapshot_version": snapshot_version, "source": "sina", "status": "IN_PROGRESS",
            "snapshot_mode": "live_request_time" if is_live else "scheduled_version",
            "market_snapshot_time_bj": now.isoformat(timespec="microseconds"),
        }
        if output.is_file():
            try:
                reuse = self._validate_existing_snapshot(output, trade_date, snapshot_version)
            except Exception as exc:
                audit.update({
                    "status": "FAILED",
                    "fatal_error": "existing_snapshot_invalid: " + repr(exc),
                    "http_request_count": 0,
                    "http_status_counts": {},
                    "sector_daily": {
                        "status": "FAILED", "file": str(output),
                        "reuse_verified": False, "error": repr(exc),
                    },
                })
            else:
                audit.update({
                    "status": "SKIPPED_ALREADY_COLLECTED",
                    "http_request_count": 0,
                    "http_status_counts": {},
                    "sector_daily": {
                        "status": "ALREADY_COLLECTED", "file": str(output),
                        "reuse_verified": True, **reuse,
                    },
                })
            return self._save_audit(audit)
        if is_live:
            now_bj = now.astimezone(BJ) if now.tzinfo else now.replace(tzinfo=BJ)
            if trade_date != now_bj.date().isoformat():
                audit.update({
                    "status": "MISSING",
                    "fatal_error": "live_market_snapshot_requires_current_trade_date; refusing to attach today's quote to a historical trade date",
                    "http_request_count": 0,
                    "http_status_counts": {},
                    "sector_daily": {
                        "status": "MISSING",
                        "error": "Live Sina market data is only valid for the current Beijing trading date",
                        "snapshot_mode": "live_request_time",
                        "snapshot_version": snapshot_version,
                    },
                })
                return self._save_audit(audit)
        if snapshot_version == "1440":
            now_bj = now.astimezone(BJ) if now.tzinfo else now.replace(tzinfo=BJ)
            cutoff = datetime.combine(
                date.fromisoformat(trade_date), datetime.strptime("1440", "%H%M").time()
            ).replace(tzinfo=BJ)
            if trade_date != now_bj.date().isoformat() or not cutoff <= now_bj <= cutoff + timedelta(minutes=5):
                audit.update({
                    "status": "MISSING",
                    "fatal_error": "historical_or_late_1440_snapshot_not_available; refusing live Sina request",
                    "http_request_count": 0,
                    "http_status_counts": {},
                    "sector_daily": {
                        "status": "MISSING",
                        "error": "No verified historical 14:40 Sina snapshot exists; live requests are blocked outside the 14:40-14:45 collection window",
                    },
                })
                return self._save_audit(audit)
        if trading_day is None:
            try:
                trading_day = is_trading_day(trade_date, calendar_provider=calendar_provider)
            except Exception as exc:
                audit.update({
                    "status": "CALENDAR_CHECK_FAILED",
                    "sector_daily": {"status": "CALENDAR_CHECK_FAILED", "error": repr(exc)},
                })
                return self._save_audit(audit)
        if not trading_day:
            audit.update({
                "status": "SKIPPED_NOT_TRADING_DAY",
                "sector_daily": {"status": "SKIPPED_NOT_TRADING_DAY"},
            })
            return self._save_audit(audit)
        snapshot_dir = MarketConstituentsCollector.latest_snapshot_dir(self.data_dir)
        if snapshot_dir is None:
            audit.update({
                "status": "BASELINE_REQUIRED",
                "sector_daily": {"status": "BASELINE_REQUIRED", "message": "Sina membership baseline is required."},
            })
            return self._save_audit(audit)
        master = _read_csv(snapshot_dir / "sector_master.csv")
        expected = {
            (row["sector_type"], row["sector_code"]): row
            for row in master
            if str(row.get("index_available", "")).strip().lower() in {"true", "1", "yes"}
        }
        audit["membership_snapshot_id"] = snapshot_dir.name
        audit["expected_sectors"] = len(expected)
        try:
            spot_rows = self.client.get_sector_spot()
            audit["spot_endpoint_counts"] = getattr(
                self.client, "sector_endpoint_counts", {}
            )
            audit["source_spot_board_counts"] = {
                kind: sum(row["sector_type"] == kind for row in spot_rows)
                for kind in ("industry", "concept")
            }
        except Exception as exc:
            audit.update({
                "status": "FAILED", "fatal_error": repr(exc),
                "http_status_counts": self.client.status_counts(),
                "circuit_breaker_open": self.client.breaker_open,
                "sector_daily": {"status": "FAILED", "error": repr(exc)},
            })
            return self._save_audit(audit)
        spot_map, duplicates = {}, []
        for row in spot_rows:
            key = (row["sector_type"], row["sector_code"])
            if key in spot_map:
                duplicates.append(f"{key[0]}:{key[1]}")
            spot_map[key] = row
        missing = sorted(f"{kind}:{code}" for kind, code in set(expected) - set(spot_map))
        extra = sorted(f"{kind}:{code}" for kind, code in set(spot_map) - set(expected))
        rows, invalid = [], []
        required = ("company_count", "average_price", "change_amount", "change_pct", "volume", "amount")
        for key, master_row in expected.items():
            spot = spot_map.get(key)
            if spot is None:
                continue
            absent = [field for field in required if spot.get(field) is None]
            if absent:
                invalid.append({"sector_type": key[0], "sector_code": key[1], "missing_fields": absent})
                continue
            rows.append({
                "trade_date": trade_date, "source": "sina",
                "sector_type": key[0], "sector_code": key[1],
                "sector_name": master_row.get("sector_name") or spot["sector_name"],
                "index_source": spot.get("index_source", ""),
                "company_count": spot["company_count"], "average_price": spot["average_price"],
                "change_amount": spot["change_amount"], "change_pct": spot["change_pct"],
                "volume": spot["volume"], "amount": spot["amount"],
                "turnover_rate": None, "open": None, "close": None, "high": None, "low": None,
                "top_stock_code": spot.get("top_stock_code", ""),
                "top_stock_name": spot.get("top_stock_name", ""),
                "top_stock_change_pct": spot.get("top_stock_change_pct"),
                "top_stock_price": spot.get("top_stock_price"),
                "top_stock_change_amount": spot.get("top_stock_change_amount"),
                "source_timestamp": "", "collected_at": now.isoformat(),
                "snapshot_version": snapshot_version,
            })
        coverage = len(rows) / max(len(expected), 1)
        status = (
            "PASS" if expected and coverage == 1.0 and not missing
            and not extra and not duplicates and not invalid else "PARTIAL"
        )
        audit["sector_daily"] = {
            "status": status, "rows_total": len(rows), "expected_sectors": len(expected),
            "coverage": round(coverage, 6), "missing_sectors": missing,
            "extra_source_sectors": extra, "duplicate_sectors": duplicates, "invalid_rows": invalid,
            "snapshot_mode": "live_request_time" if is_live else "scheduled_version",
            "snapshot_version": snapshot_version,
            "collected_at_bj": now.isoformat(timespec="microseconds"),
        }
        audit.update({
            "status": status, "http_request_count": len(self.client.http_log),
            "http_status_counts": self.client.status_counts(),
            "failed_requests": [
                row for row in self.client.http_log
                if row.get("error") or row.get("http_status") not in (200, 201)
            ][:100],
            "circuit_breaker_open": self.client.breaker_open,
        })
        if status != "PASS":
            audit["previous_snapshot_preserved"] = True
            return self._save_audit(audit)
        output.parent.mkdir(parents=True, exist_ok=True)
        fd, temp_name = tempfile.mkstemp(
            prefix=f".{trade_date}_{snapshot_version}.", suffix=".tmp", dir=output.parent
        )
        os.close(fd)
        temp_path = Path(temp_name)
        try:
            _write_csv(temp_path, rows, INDEX_FIELDS)
            try:
                os.link(temp_path, output)
            except FileExistsError:
                audit["status"] = "SKIPPED_ALREADY_COLLECTED"
                audit["sector_daily"]["status"] = "ALREADY_COLLECTED"
                audit["sector_daily"]["file"] = str(output)
                return self._save_audit(audit)
        finally:
            temp_path.unlink(missing_ok=True)
        audit["sector_daily"]["file"] = str(output)
        audit["sector_daily"]["source"] = "Sina Finance industry/concept spot endpoints"
        return self._save_audit(audit)

    def collect_live_snapshot(self, trade_date=None, now=None, trading_day=None, calendar_provider=None):
        """Capture one current Sina industry/concept quote snapshot for this run."""
        now = now or datetime.now(BJ)
        now_bj = now.astimezone(BJ) if now.tzinfo else now.replace(tzinfo=BJ)
        version = "live_" + now_bj.strftime("%H%M%S%f")
        result = self.collect_snapshot(
            version,
            trade_date=trade_date or now_bj.date().isoformat(),
            now=now_bj,
            trading_day=trading_day,
            calendar_provider=calendar_provider,
        )
        result["snapshot_version"] = version
        result["snapshot_mode"] = "live_request_time"
        result["market_snapshot_time_bj"] = now_bj.isoformat(timespec="microseconds")
        return result


class MarketContextCollector:
    """Compatibility facade; each public method still executes only one task."""

    def __init__(self, data_dir=None, report_dir=None, client=None):
        self.members = MarketConstituentsCollector(data_dir, report_dir, client)
        self.indices = MarketIndexCollector(data_dir, report_dir, client)

    def collect_members_snapshot(self, *args, **kwargs):
        return self.members.collect_members_snapshot(*args, **kwargs)

    def collect_snapshot(self, snapshot_version, *args, **kwargs):
        return self.indices.collect_snapshot(snapshot_version, *args, **kwargs)


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Collect one Sina sector-index snapshot.")
    parser.add_argument("--snapshot-version", required=True, choices=VERSIONS)
    parser.add_argument("--trade-date", default=None)
    args = parser.parse_args()
    result = MarketIndexCollector().collect_snapshot(args.snapshot_version, args.trade_date)
    print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
    return 0 if result.get("sector_daily", {}).get("status") in {"PASS", "ALREADY_COLLECTED"} else 2


if __name__ == "__main__":
    raise SystemExit(main())
