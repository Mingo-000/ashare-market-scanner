import tempfile
import unittest
from pathlib import Path
from ashare.storage.runner_audit import directory_usage


class RunnerAuditTests(unittest.TestCase):
    def test_directory_usage_counts_regular_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.txt").write_text("abc", encoding="utf-8")
            (root / "sub").mkdir()
            (root / "sub" / "b.txt").write_text("12345", encoding="utf-8")
            result = directory_usage(root)
            self.assertEqual(result["files"], 2)
            self.assertEqual(result["bytes"], 8)

    def test_missing_directory_is_not_created(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "missing"
            result = directory_usage(missing)
            self.assertFalse(result["exists"])
            self.assertFalse(missing.exists())


if __name__ == "__main__":
    unittest.main()
