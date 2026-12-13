"""Import contract tests for business collectors."""
import importlib
import inspect
import os
import sys
import types
import unittest
from datetime import datetime, timedelta

from ashare.orchestration.collection_task import BJ, normalize_trade_date
from unittest.mock import patch


class DailyCollectorImportTests(unittest.TestCase):
    def test_module_import_does_not_require_board_runtime_setting(self):
        fake_baostock = types.ModuleType("baostock")
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("BOARD", None)
            with patch.dict(sys.modules, {"baostock": fake_baostock}):
                sys.modules.pop("ashare.collectors.daily", None)
                module = importlib.import_module("ashare.collectors.daily")
                self.assertEqual(module.BOARD, "")
                self.assertTrue(callable(module.main))
                self.assertIn("tradestatus", module.FIELDS.split(","))
                self.assertEqual(module.MAX_REQUEST_ATTEMPTS, 2)
                self.assertIn("board_name", inspect.signature(module.main).parameters)
                self.assertEqual(module.daily_fetch_workers(), 1)
                with patch.dict(os.environ, {"DAILY_FETCH_WORKERS": "1"}):
                    self.assertEqual(module.daily_fetch_workers(), 1)
                for invalid_workers in ("2", "5"):
                    with patch.dict(os.environ, {"DAILY_FETCH_WORKERS": invalid_workers}):
                        with self.assertRaises(RuntimeError):
                            module.daily_fetch_workers()
                sys.modules.pop("ashare.collectors.daily", None)


class CollectionTradeDateTests(unittest.TestCase):
    def test_short_month_day_is_normalized_to_iso(self):
        self.assertEqual(normalize_trade_date("12/7"), f"{datetime.now(BJ).year}-12-07")
        self.assertEqual(normalize_trade_date("12-7"), f"{datetime.now(BJ).year}-12-07")

    def test_iso_date_is_preserved(self):
        self.assertEqual(normalize_trade_date("2026-12-07"), "2026-12-07")

    def test_invalid_and_future_dates_are_rejected(self):
        with self.assertRaises(SystemExit):
            normalize_trade_date("not-a-date")
        future = (datetime.now(BJ).date() + timedelta(days=1)).isoformat()
        with self.assertRaises(SystemExit):
            normalize_trade_date(future)

if __name__ == "__main__":
    unittest.main()
