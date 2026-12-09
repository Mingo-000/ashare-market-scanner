"""Offline tests for the host-wide BaoStock connection limit."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ashare.providers.baostock_concurrency import (
    MAX_BAOSTOCK_CONNECTIONS,
    acquire_connection_slot,
    login_with_slot,
    logout_with_slot,
    release_connection_slot,
)


class FakeBaoStock:
    def __init__(self, error_code="0"):
        self.error_code = error_code
        self.logged_out = False

    def login(self):
        return type("LoginResult", (), {
            "error_code": self.error_code,
            "error_msg": "blocked" if self.error_code != "0" else "",
        })()

    def logout(self):
        self.logged_out = True


class BaoStockConcurrencyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.env = patch.dict(
            "os.environ",
            {"BAOSTOCK_CONNECTION_LOCK_DIR": str(Path(self.temp.name) / "slots")},
        )
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def test_never_allocates_more_than_five_slots(self):
        slots = [acquire_connection_slot(timeout_seconds=0) for _ in range(MAX_BAOSTOCK_CONNECTIONS)]
        try:
            with self.assertRaisesRegex(TimeoutError, "limit reached"):
                acquire_connection_slot(timeout_seconds=0)
            release_connection_slot(slots.pop())
            replacement = acquire_connection_slot(timeout_seconds=0)
            slots.append(replacement)
        finally:
            for fd in slots:
                release_connection_slot(fd)

    def test_slot_limit_is_shared_across_processes(self):
        slots = [acquire_connection_slot(timeout_seconds=0) for _ in range(MAX_BAOSTOCK_CONNECTIONS)]
        env = dict(os.environ)
        env["BAOSTOCK_CONNECTION_LOCK_DIR"] = str(Path(self.temp.name) / "slots")
        code = (
            "from ashare.providers.baostock_concurrency import acquire_connection_slot, release_connection_slot\\n"
            "try:\\n"
            "    fd = acquire_connection_slot(timeout_seconds=0)\\n"
            "except TimeoutError:\\n"
            "    print('BLOCKED')\\n"
            "else:\\n"
            "    release_connection_slot(fd)\\n"
            "    print('ACQUIRED')"
        )
        try:
            blocked = subprocess.run(
                [sys.executable, "-c", code], env=env, text=True,
                capture_output=True, check=True,
            )
            self.assertIn("BLOCKED", blocked.stdout)
            release_connection_slot(slots.pop())
            available = subprocess.run(
                [sys.executable, "-c", code], env=env, text=True,
                capture_output=True, check=True,
            )
            self.assertIn("ACQUIRED", available.stdout)
        finally:
            for fd in slots:
                release_connection_slot(fd)

    def test_failed_login_releases_reserved_slot(self):
        api = FakeBaoStock(error_code="10001011")
        result, slot = login_with_slot(api)
        self.assertEqual(result.error_code, "10001011")
        self.assertIsNone(slot)
        slots = [acquire_connection_slot(timeout_seconds=0) for _ in range(MAX_BAOSTOCK_CONNECTIONS)]
        for fd in slots:
            release_connection_slot(fd)

    def test_logout_releases_reserved_slot(self):
        api = FakeBaoStock()
        result, slot = login_with_slot(api)
        self.assertEqual(result.error_code, "0")
        self.assertIsNotNone(slot)
        logout_with_slot(api, slot)
        self.assertTrue(api.logged_out)
        slots = [acquire_connection_slot(timeout_seconds=0) for _ in range(MAX_BAOSTOCK_CONNECTIONS)]
        for fd in slots:
            release_connection_slot(fd)


# Keep this test module discoverable by the branch-only offline validation.

if __name__ == "__main__":
    unittest.main()
