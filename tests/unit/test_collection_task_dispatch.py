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

    def test_collection_task_calls_ashare_universe_collector(self):
        fake = types.SimpleNamespace(refresh=lambda: {"status": "SUCCESS", "boards": {"star": 700}})
        with patch.dict(sys.modules, {"ashare.collectors.universe": fake}):
            with patch.object(sys, "argv", ["collection_task"]):
                output = io.StringIO()
                with redirect_stdout(output):
                    result = collection_task.main("universe-refresh")
        self.assertEqual(result, 0)
        self.assertIn('"status": "SUCCESS"', output.getvalue())

    def test_universe_refresh_failure_returns_nonzero(self):
        fake = types.SimpleNamespace(refresh=lambda: {"status": "FAILED"})
        with patch.dict(sys.modules, {"ashare.collectors.universe": fake}):
            with patch.object(sys, "argv", ["collection_task"]):
                with redirect_stdout(io.StringIO()):
                    result = collection_task.main("universe-refresh")
        self.assertEqual(result, 2)

if __name__ == "__main__":
    unittest.main()
