"""BaoStock adapter extracted from the legacy daily collector.

Importing this module does not import or connect to BaoStock. Network calls only
occur when an explicit provider method is invoked.
"""

from __future__ import annotations

import socket
import time
from typing import Callable, Iterable


class BaoStockDailyProvider:
    def __init__(
        self,
        client=None,
        max_attempts: int = 3,
        sleep: Callable[[float], None] = time.sleep,
        socket_timeout: int = 30,
    ) -> None:
        if max_attempts < 1:
            raise ValueError("max_attempts must be at least 1")
        self._client = client
        self.max_attempts = max_attempts
        self._sleep = sleep
        if socket_timeout <= 0:
            raise ValueError("socket_timeout must be positive")
        self.socket_timeout = socket_timeout

    @property
    def client(self):
        if self._client is None:
            try:
                import baostock
            except ImportError as exc:
                raise RuntimeError("BaoStock dependency is not installed") from exc
            self._client = baostock
        return self._client

    def login(self) -> None:
        result = self.client.login()
        if result.error_code != "0":
            raise RuntimeError("BaoStock login failed: " + result.error_msg)

    def logout(self) -> None:
        self.client.logout()

    def fetch_daily_rows(
        self,
        code: str,
        start_date: str,
        end_date: str,
        fields: str = "date,code,open,high,low,close,volume,amount,tradestatus,isST",
        adjustflag: str = "3",
    ) -> tuple[list[dict[str, str]] | None, str | None, int]:
        """Return (rows, error, retries_used), preserving bounded retry semantics."""
        last_error = None
        for attempt in range(1, self.max_attempts + 1):
            socket.setdefaulttimeout(self.socket_timeout)
            try:
                query = self.client.query_history_k_data_plus(
                    code, fields, start_date, end_date,
                    frequency="d", adjustflag=adjustflag,
                )
                if query.error_code != "0":
                    raise RuntimeError("query error: " + query.error_msg)
                rows = []
                while query.next():
                    rows.append(dict(zip(query.fields, query.get_row_data())))
                if query.error_code != "0":
                    raise RuntimeError("read error: " + query.error_msg)
                return rows, None, attempt - 1
            except Exception as exc:
                last_error = repr(exc)
                if attempt >= self.max_attempts:
                    break
                try:
                    self.client.logout()
                except Exception:
                    pass
                try:
                    login = self.client.login()
                    if login.error_code != "0":
                        last_error += "; reconnect failed: " + login.error_msg
                except Exception as reconnect_exc:
                    last_error += "; reconnect exception: " + repr(reconnect_exc)
                self._sleep(min(attempt * 2, 10))
        return None, last_error, self.max_attempts - 1
