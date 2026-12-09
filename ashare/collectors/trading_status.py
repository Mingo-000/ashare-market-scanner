"""Read-only trading-status resolution for stocks with missing market bars."""
from __future__ import annotations
import os
import threading
import time
from typing import Callable, Iterable
from ashare.providers.baostock_concurrency import login_with_slot, logout_with_slot

def normalize_tradestatus(value) -> str:
    raw = "" if value is None else str(value).strip()
    if raw == "0":
        return "SUSPENDED"
    if raw == "1":
        return "TRADING"
    return "UNKNOWN"

def _code_parts(value: str) -> tuple[str, str]:
    raw = str(value).strip().lower()
    code = raw.split(".")[-1].zfill(6)
    market = raw.split(".", 1)[0] if "." in raw else ("sh" if code.startswith(("5", "6", "9")) else "sz")
    return code, f"{market}.{code}"

def _fetch_trading_statuses_impl(codes: Iterable[str], trade_date: str, *, max_retries: int = 3,
                                 client=None, sleep_fn: Callable[[float], None] | None = None) -> dict[str, dict]:
    """Query BaoStock only for unresolved codes; failures get at most 3 retries.

    A successful query with no row is UNKNOWN, never inferred to mean suspended.
    """
    if max_retries < 0 or max_retries > 3:
        raise ValueError("max_retries must be between 0 and 3")
    if sleep_fn is None:
        sleep_fn = time.sleep
    normalized = {}
    for value in codes:
        code, bs_code = _code_parts(value)
        if code:
            normalized[code] = bs_code
    if not normalized:
        return {}
    if client is None:
        try:
            import baostock as client
        except Exception as exc:
            return {code: {"status": "UNKNOWN", "tradestatus": None, "source": "baostock",
                           "attempts": 0, "error": f"baostock_unavailable:{type(exc).__name__}"}
                    for code in normalized}
    pending = dict(normalized)
    results, last_errors = {}, {}
    delays = (0.5, 1.0, 2.0)
    for attempt in range(1, max_retries + 2):
        connection_slot = None
        try:
            login, connection_slot = login_with_slot(client)
            login_ok = str(getattr(login, "error_code", "1")) == "0"
            login_error = str(getattr(login, "error_msg", "login_failed"))[:200]
        except Exception as exc:
            login_ok, login_error = False, f"{type(exc).__name__}:{exc}"[:200]
        if not login_ok:
            for code in pending:
                last_errors[code] = f"login_failed:{login_error}"
        else:
            try:
                for code, bs_code in list(pending.items()):
                    try:
                        query = client.query_history_k_data_plus(
                            bs_code, "date,code,tradestatus",
                            start_date=trade_date, end_date=trade_date,
                            frequency="d", adjustflag="3")
                        if str(getattr(query, "error_code", "1")) != "0":
                            last_errors[code] = str(getattr(query, "error_msg", "query_failed"))[:200]
                            continue
                        rows = []
                        while query.next():
                            row = query.get_row_data()
                            if row and str(row[0]) == trade_date:
                                rows.append(row)
                        if rows:
                            raw_status = rows[-1][2] if len(rows[-1]) > 2 else None
                            status = normalize_tradestatus(raw_status)
                            results[code] = {"status": status,
                                "tradestatus": None if raw_status is None else str(raw_status),
                                "source": "baostock", "attempts": attempt,
                                "error": None if status != "UNKNOWN" else "unrecognized_tradestatus"}
                        else:
                            results[code] = {"status": "UNKNOWN", "tradestatus": None,
                                "source": "baostock", "attempts": attempt, "error": "no_status_row"}
                        pending.pop(code, None)
                        last_errors.pop(code, None)
                    except Exception as exc:
                        last_errors[code] = f"{type(exc).__name__}:{exc}"[:200]
            finally:
                try:
                    logout_with_slot(client, connection_slot)
                except Exception:
                    pass
        if not pending:
            break
        if attempt <= max_retries:
            sleep_fn(delays[min(attempt - 1, len(delays) - 1)])
    for code in pending:
        results[code] = {"status": "UNKNOWN", "tradestatus": None, "source": "baostock",
            "attempts": max_retries + 1, "error": last_errors.get(code, "status_lookup_failed")}
    return results


def fetch_trading_statuses(
    codes: Iterable[str],
    trade_date: str,
    *,
    max_retries: int = 3,
    client=None,
    sleep_fn: Callable[[float], None] | None = None,
    timeout_seconds: float | None = None,
) -> dict[str, dict]:
    """Bound the optional status lookup so it cannot stall the business task."""
    if max_retries < 0 or max_retries > 3:
        raise ValueError("max_retries must be between 0 and 3")
    code_list = list(codes)
    if not code_list:
        return {}
    if timeout_seconds is None:
        timeout_seconds = float(os.getenv("ASHARE_STATUS_LOOKUP_TIMEOUT_SECONDS", "30"))
    if timeout_seconds <= 0:
        raise ValueError("timeout_seconds must be positive")
    output = {}
    def _worker():
        output.update(_fetch_trading_statuses_impl(
            code_list, trade_date, max_retries=max_retries,
            client=client, sleep_fn=sleep_fn,
        ))
    worker = threading.Thread(target=_worker, name="baostock-status-lookup", daemon=True)
    worker.start()
    worker.join(timeout_seconds)
    if worker.is_alive():
        return {
            _code_parts(code)[0]: {
                "status": "UNKNOWN",
                "tradestatus": None,
                "source": "baostock",
                "attempts": None,
                "error": f"status_lookup_timeout_after_{timeout_seconds:g}s",
            }
            for code in code_list
        }
    return output
