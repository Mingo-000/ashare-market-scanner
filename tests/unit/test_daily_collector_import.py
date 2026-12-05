"""Import contract tests for business collectors."""
import importlib
import inspect
import os
import sys
import types
import unittest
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
                self.assertIn("board_name", inspect.signature(module.main).parameters)
                self.assertIn("preclose", module.FIELDS.split(","))
                self.assertIn("preclose", module.PRICE_FIELDS)
                sys.modules.pop("ashare.collectors.daily", None)


if __name__ == "__main__":
    unittest.main()
