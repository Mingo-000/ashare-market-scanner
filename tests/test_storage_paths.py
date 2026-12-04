import importlib
import os
import tempfile
import unittest
from pathlib import Path

import storage_paths


class UniversePathTests(unittest.TestCase):
    def setUp(self):
        self.saved = dict(os.environ)
        for key in ("ASHARE_RUNTIME_MODE", "ASHARE_DATA_ROOT", "RUNNER_ENVIRONMENT", "GITHUB_ACTIONS"):
            os.environ.pop(key, None)
        importlib.reload(storage_paths)

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self.saved)
        importlib.reload(storage_paths)

    def test_local_universe_path(self):
        expected = Path(storage_paths.REPO_ROOT) / "data" / "boards" / "main_sz" / "universe.csv"
        self.assertEqual(storage_paths.universe_path("main_sz"), expected)

    def test_configured_cloud_universe_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            os.environ["ASHARE_RUNTIME_MODE"] = "cloud"
            os.environ["ASHARE_DATA_ROOT"] = str(root)
            importlib.reload(storage_paths)
            self.assertEqual(storage_paths.universe_path("star"), root / "boards" / "star" / "universe.csv")

    def test_rejects_unknown_board(self):
        with self.assertRaises(ValueError):
            storage_paths.universe_path("bse")

    def test_github_hosted_runner_is_not_misclassified_as_cloud(self):
        os.environ["GITHUB_ACTIONS"] = "true"
        os.environ["RUNNER_ENVIRONMENT"] = "github-hosted"
        importlib.reload(storage_paths)
        self.assertFalse(storage_paths.is_cloud_runtime())


if __name__ == "__main__":
    unittest.main()
