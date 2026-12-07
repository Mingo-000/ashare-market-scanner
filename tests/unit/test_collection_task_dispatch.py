"""Tests for the unified runner task dispatch contract."""
import sys
import types
import unittest
from unittest.mock import patch

from ashare.orchestration import runner


class UniverseRefreshDispatchTests(unittest.TestCase):
    def test_runner_routes_universe_refresh_to_preparation_collector(self):
        # The collection entry point is imported lazily; a lightweight BaoStock
        # stub keeps this dispatch test offline without invoking login/network IO.
        fake_baostock = types.ModuleType("baostock")
        with patch.dict(sys.modules, {"baostock": fake_baostock}):
            with patch(
                "ashare.collectors.preparation.universe.main", return_value=0
            ) as refresh_main:
                self.assertEqual(runner.main(["--task", "universe-refresh"]), 0)
        refresh_main.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
