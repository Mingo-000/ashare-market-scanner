"""Host-wide BaoStock connection semaphore shared by both cloud runners.

The lock files live on the runner host's shared /tmp filesystem. flock releases
slots automatically if a process exits or is killed.
"""
from __future__ import annotations

import fcntl
import os
import time
from pathlib import Path

MAX_BAOSTOCK_CONNECTIONS = 5
DEFAULT_WAIT_SECONDS = 900.0
POLL_SECONDS = 0.2


def _lock_dir() -> Path:
    return Path(os.getenv("BAOSTOCK_CONNECTION_LOCK_DIR", "/tmp/ashare-baostock-connection-slots"))


def acquire_connection_slot(timeout_seconds: float | None = None) -> int:
    """Acquire one of five host-wide slots and return its locked file descriptor."""
    if timeout_seconds is None:
        timeout_seconds = float(os.getenv("BAOSTOCK_CONNECTION_WAIT_SECONDS", str(DEFAULT_WAIT_SECONDS)))
    if timeout_seconds < 0:
        raise ValueError("timeout_seconds must be non-negative")

    directory = _lock_dir()
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    deadline = time.monotonic() + timeout_seconds

    while True:
        for index in range(MAX_BAOSTOCK_CONNECTIONS):
            path = directory / f"slot-{index}.lock"
            fd = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return fd
            except BlockingIOError:
                os.close(fd)

        if time.monotonic() >= deadline:
            raise TimeoutError(
                f"BaoStock connection limit reached: all {MAX_BAOSTOCK_CONNECTIONS} "
                f"host-wide slots are occupied; waited {timeout_seconds:g}s"
            )
        time.sleep(POLL_SECONDS)


def release_connection_slot(fd: int | None) -> None:
    """Release a previously acquired slot; safe to call with None."""
    if fd is None:
        return
    try:
        fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)


def login_with_slot(api):
    """Reserve a slot before login; failed logins release it immediately."""
    fd = acquire_connection_slot()
    try:
        result = api.login()
    except Exception:
        release_connection_slot(fd)
        raise
    if str(getattr(result, "error_code", "1")) != "0":
        release_connection_slot(fd)
        return result, None
    return result, fd


def logout_with_slot(api, fd: int | None) -> None:
    """Logout and release the matching slot even when logout raises."""
    try:
        api.logout()
    finally:
        release_connection_slot(fd)
