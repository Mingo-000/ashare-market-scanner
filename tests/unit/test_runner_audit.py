import os
import tempfile
import unittest
from pathlib import Path

from ashare.storage.runner_audit import (
    _active_process_references,
    _candidate_metadata_files,
    _locate_inode_links,
    _stat_record,
    directory_usage,
)


class RunnerAuditTests(unittest.TestCase):
    def test_directory_usage_counts_regular_files_and_allocated_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.txt").write_text("abc", encoding="utf-8")
            (root / "sub").mkdir()
            (root / "sub" / "b.txt").write_text("12345", encoding="utf-8")
            result = directory_usage(root)
            self.assertEqual(result["files"], 2)
            self.assertEqual(result["bytes"], 8)
            self.assertGreaterEqual(result["allocated_bytes"], 0)

    def test_missing_directory_is_not_created(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "missing"
            result = directory_usage(missing)
            self.assertFalse(result["exists"])
            self.assertFalse(missing.exists())

    def test_stat_record_exposes_device_inode_and_link_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            item = Path(tmp) / "file"
            item.write_text("snapshot", encoding="utf-8")
            result = _stat_record(item)
            self.assertIn("st_dev", result)
            self.assertIn("st_ino", result)
            self.assertIn("st_nlink", result)
            self.assertEqual(result["st_nlink"], 1)

    def test_candidate_inode_scan_detects_hardlinks_across_snapshot_dirs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            one = root / ("a" * 40)
            two = root / ("b" * 40)
            (one / ".git" / "objects").mkdir(parents=True)
            (two / ".git" / "objects").mkdir(parents=True)
            source = one / ".git" / "objects" / "pack"
            source.write_bytes(b"shared-pack")
            target = two / ".git" / "objects" / "pack"
            os.link(source, target)
            rows = [
                {"name": one.name, "path": str(one),
                 "verified_root_git_metadata_candidate_bytes": 11},
                {"name": two.name, "path": str(two),
                 "verified_root_git_metadata_candidate_bytes": 11},
            ]
            inode_records, by_candidate = _candidate_metadata_files(rows)
            self.assertEqual(len(inode_records), 1)
            self.assertEqual(len(inode_records[next(iter(inode_records))]["candidate_paths"]), 2)
            self.assertEqual(len(by_candidate[one.name]), 1)
            self.assertEqual(len(by_candidate[two.name]), 1)
            _locate_inode_links(root, inode_records)
            record = next(iter(inode_records.values()))
            self.assertEqual(record["st_nlink"], 2)
            self.assertEqual(record["observed_asset_root_link_count"], 2)

    def test_process_reference_scanner_returns_all_requested_roots(self):
        result = _active_process_references(["/path/that/does/not/exist"])
        self.assertIn("/path/that/does/not/exist", result)
        self.assertEqual(result["/path/that/does/not/exist"], [])


if __name__ == "__main__":
    unittest.main()
