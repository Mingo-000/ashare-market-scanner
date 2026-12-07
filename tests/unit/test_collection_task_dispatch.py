"""Tests for the unified runner task dispatch contract."""
from __future__ import annotations
import io
import sys
import types
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch
from ashare.orchestration import collection_task, runner

class UniverseRefreshDispatchTests(unittest.TestCase):
    def test_runner_routes_universe_refresh_to_collection_task(self):
        with patch("ashare.orchestration.collection_task.main", return_value=0) as task_main:
            self.assertEqual(runner.main(["--task", "universe-refresh"]), 0)
        task_main.assert_called_once_with("universe-refresh")

    def test_runner_calls_preparation_universe_module(self):
        fake = types.SimpleNamespace(main=lambda: 0)
        with patch.dict(sys.modules, {"ashare.collectors.preparation.universe": fake}):
            self.assertEqual(runner.main(["--task", "universe-refresh"]), 0)

if __name__ == "__main__":
    unittest.main()
