"""Tests for the unified runner task dispatch contract."""
import unittest
from unittest.mock import patch

from ashare.orchestration import runner


class UniverseRefreshDispatchTests(unittest.TestCase):
    def test_runner_routes_universe_refresh_to_preparation_collector(self):
        with patch(
            "ashare.collectors.preparation.universe.main", return_value=0
        ) as refresh_main:
            self.assertEqual(runner.main(["--task", "universe-refresh"]), 0)
        refresh_main.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
