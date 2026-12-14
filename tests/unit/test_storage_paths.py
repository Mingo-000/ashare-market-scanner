import importlib
import os
import tempfile
import unittest
from pathlib import Path
from ashare.storage import paths


class StoragePathsTests(unittest.TestCase):
    def setUp(self):
        self.saved = dict(os.environ)
        for key in ("ASHARE_RUNTIME_MODE", "ASHARE_DATA_ROOT", "ASHARE_RESULTS_ROOT",
                    "ASHARE_RESEARCH_ROOT", "ASHARE_SIMULATIONS_ROOT", "ASHARE_DIAGNOSTICS_ROOT", "ASHARE_CLOUD_ASSET_ROOT",
                    "ASHARE_STORAGE_BACKEND", "ASHARE_STORAGE_REQUIRE_MOUNT", "ASHARE_TASK",
                    "ASHARE_RUN_ID", "ASHARE_EXPERIMENT_ID", "GITHUB_ACTIONS", "RUNNER_ENVIRONMENT"):
            os.environ.pop(key, None)
        importlib.reload(paths)

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self.saved)
        importlib.reload(paths)

    def test_local_data_root(self):
        self.assertEqual(paths.data_root(), Path(paths.REPO_ROOT) / "data")

    def test_configured_data_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["ASHARE_DATA_ROOT"] = tmp
            importlib.reload(paths)
            self.assertEqual(paths.data_root(), Path(tmp))

    def test_cloud_data_root_fails_closed_when_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["ASHARE_RUNTIME_MODE"] = "cloud"
            os.environ["ASHARE_DATA_ROOT"] = str(Path(tmp) / "missing")
            importlib.reload(paths)
            with self.assertRaises(RuntimeError):
                paths.data_root()

    def test_cloud_asset_root_and_data_root_are_configurable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = root / "current/branch-assets/current/data/data"
            data.mkdir(parents=True)
            os.environ["ASHARE_RUNTIME_MODE"] = "cloud"
            os.environ["ASHARE_CLOUD_ASSET_ROOT"] = str(root)
            importlib.reload(paths)
            self.assertEqual(paths.cloud_asset_root(), root)
            self.assertEqual(paths.data_root(), data)

    def test_required_mount_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["ASHARE_RUNTIME_MODE"] = "cloud"
            os.environ["ASHARE_CLOUD_ASSET_ROOT"] = tmp
            os.environ["ASHARE_STORAGE_REQUIRE_MOUNT"] = "true"
            importlib.reload(paths)
            with self.assertRaises(RuntimeError):
                paths.cloud_asset_root()

    def test_explicit_data_root_does_not_bypass_mount_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["ASHARE_RUNTIME_MODE"] = "cloud"
            os.environ["ASHARE_CLOUD_ASSET_ROOT"] = tmp
            os.environ["ASHARE_STORAGE_REQUIRE_MOUNT"] = "true"
            os.environ["ASHARE_DATA_ROOT"] = tmp
            importlib.reload(paths)
            with self.assertRaises(RuntimeError):
                paths.data_root()

    def test_explicit_results_root_does_not_create_on_unmounted_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            results = Path(tmp) / "results"
            os.environ["ASHARE_RUNTIME_MODE"] = "cloud"
            os.environ["ASHARE_CLOUD_ASSET_ROOT"] = tmp
            os.environ["ASHARE_STORAGE_REQUIRE_MOUNT"] = "true"
            os.environ["ASHARE_RESULTS_ROOT"] = str(results)
            importlib.reload(paths)
            with self.assertRaises(RuntimeError):
                paths.results_root()
            self.assertFalse(results.exists())

    def test_cos_backend_is_reserved_but_not_enabled(self):
        os.environ["ASHARE_STORAGE_BACKEND"] = "cos"
        importlib.reload(paths)
        with self.assertRaises(RuntimeError):
            paths.storage_backend()

    def test_universe_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["ASHARE_DATA_ROOT"] = tmp
            importlib.reload(paths)
            self.assertEqual(paths.universe_path("main_sh"), Path(tmp) / "boards/main_sh/universe.csv")

    def test_unknown_board_rejected(self):
        with self.assertRaises(ValueError):
            paths.universe_path("bse")

    def test_result_path_is_run_isolated(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["ASHARE_RESULTS_ROOT"] = tmp
            os.environ["ASHARE_TASK"] = "unit-test"
            os.environ["ASHARE_RUN_ID"] = "run-123"
            importlib.reload(paths)
            self.assertEqual(paths.results_root(), Path(tmp) / "unit-test/run-123")

    def test_result_namespace_cannot_escape_root(self):
        with self.assertRaises(ValueError):
            paths.results_root("../outside")



    def test_simulation_path_is_experiment_isolated(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["ASHARE_SIMULATIONS_ROOT"] = tmp
            importlib.reload(paths)
            self.assertEqual(paths.simulations_root("experiment-123"), Path(tmp) / "experiment-123")

    def test_simulation_identifier_cannot_escape_root(self):
        with self.assertRaises(ValueError):
            paths.simulations_root("../outside")


if __name__ == "__main__":
    unittest.main()


if __name__ == "__main__":
    unittest.main()
