import importlib
import os
import tempfile
import unittest
from pathlib import Path

from ashare.storage import paths


class StoragePathsTests(unittest.TestCase):
    def setUp(self):
        self.saved = dict(os.environ)
        for key in (
            "ASHARE_RUNTIME_MODE",
            "ASHARE_DATA_ROOT",
            "ASHARE_RESULTS_ROOT",
            "ASHARE_RESEARCH_ROOT",
            "ASHARE_DIAGNOSTICS_ROOT",
            "ASHARE_TASK",
            "ASHARE_RUN_ID",
            "ASHARE_EXPERIMENT_ID",
            "GITHUB_ACTIONS",
            "RUNNER_ENVIRONMENT",
        ):
            os.environ.pop(key, None)
        importlib.reload(paths)

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self.saved)
        importlib.reload(paths)

    def test_local_data_root_is_repository_data_directory(self):
        self.assertEqual(paths.data_root(), Path(paths.REPO_ROOT) / "data")

    def test_configured_data_root_is_used(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["ASHARE_DATA_ROOT"] = tmp
            importlib.reload(paths)
            self.assertEqual(paths.data_root(), Path(tmp))

    def test_cloud_mode_fails_closed_when_data_root_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "missing-data"
            os.environ["ASHARE_RUNTIME_MODE"] = "cloud"
            os.environ["ASHARE_DATA_ROOT"] = str(missing)
            importlib.reload(paths)
            with self.assertRaises(RuntimeError):
                paths.data_root()

    def test_universe_path_is_board_scoped(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["ASHARE_DATA_ROOT"] = tmp
            importlib.reload(paths)
            self.assertEqual(
                paths.universe_path("main_sh"),
                Path(tmp) / "boards" / "main_sh" / "universe.csv",
            )

    def test_unknown_board_is_rejected(self):
        with self.assertRaises(ValueError):
            paths.universe_path("bse")

    def test_result_paths_are_run_isolated(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["ASHARE_RESULTS_ROOT"] = tmp
            os.environ["ASHARE_TASK"] = "unit-test"
            os.environ["ASHARE_RUN_ID"] = "run-123"
            importlib.reload(paths)
            self.assertEqual(
                paths.results_root(),
                Path(tmp) / "unit-test" / "run-123",
            )

    def test_result_namespace_cannot_escape_root(self):
        with self.assertRaises(ValueError):
            paths.results_root("../outside")


if __name__ == "__main__":
    unittest.main()
