import unittest
from ashare.storage.lifecycle import classify_asset_path


class AssetLifecyclePolicyTests(unittest.TestCase):
    def test_current_assets_are_permanent(self):
        result = classify_asset_path("current/branch-assets/current/data/boards/star.csv")
        self.assertEqual(result["policy"], "protected_permanent")
        self.assertFalse(result["automatic_delete"])

    def test_formal_runtime_paths_are_permanent(self):
        for path in ("runtime/results/task/run/report.json", "runtime/research/e1/out.csv",
                     "runtime/diagnostics/r1/check.json", "runtime/simulations/r2/out.json"):
            with self.subTest(path=path):
                self.assertEqual(classify_asset_path(path)["policy"], "protected_permanent")

    def test_code_snapshots_require_manual_review(self):
        result = classify_asset_path("runtime/code/abc123/ashare/runner.py")
        self.assertEqual(result["policy"], "rebuildable_manual_review")
        self.assertFalse(result["automatic_delete"])

    def test_tmp_is_not_auto_deleted(self):
        result = classify_asset_path("runtime/tmp/run-123/stage.json")
        self.assertEqual(result["policy"], "run_scoped_manual_review")
        self.assertFalse(result["automatic_delete"])

    def test_unknown_archive_is_protected(self):
        self.assertEqual(classify_asset_path("ashare-cloud-assets.tar.gz")["policy"], "unknown_protected")

    def test_path_escape_and_absolute_paths_are_rejected(self):
        for path in ("../outside/file", "/var/lib/asset"):
            with self.subTest(path=path):
                with self.assertRaises(ValueError):
                    classify_asset_path(path)


if __name__ == "__main__":
    unittest.main()
