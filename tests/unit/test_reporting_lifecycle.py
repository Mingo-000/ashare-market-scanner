import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ashare.reporting.lifecycle import _archive_payload, archive_report, validate_report, write_manifest


class ReportingLifecycleTests(unittest.TestCase):
    def test_missing_artifact_fails_quality_gate(self):
        with tempfile.TemporaryDirectory() as temp:
            result = validate_report("daily_1440", {"trade_date": "2026-12-07", "boards": []},
                                     Path(temp), ["report.md"])
        self.assertEqual(result["status"], "FAIL")
        self.assertIn("missing_required_file:report.md", result["errors"])

    def test_manifest_records_versions_and_archive_target(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "report.md").write_text("# test", encoding="utf-8")
            quality = {"status": "PASS", "artifacts": [{"path": "report.md", "sha256": "abc"}]}
            path = write_manifest("daily_1440", {"trade_date": "2026-12-07"}, root, quality,
                                  run_id="run-123", code_sha="deadbeef")
            manifest = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(manifest["run_id"], "run-123")
            self.assertEqual(manifest["code_sha"], "deadbeef")
            self.assertEqual(manifest["archive"]["branch"], "reports")
            self.assertNotIn("SMTP_PASSWORD", json.dumps(manifest))

    def test_passing_test_report_manifest_is_not_marked_formal(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "report.md").write_text("# isolated test", encoding="utf-8")
            quality = {"status": "PASS", "artifacts": [{"path": "report.md", "sha256": "abc"}]}
            path = write_manifest("test", {"trade_date": "2026-12-07"}, root, quality,
                                  run_id="test-run-1", code_sha="deadbeef")
            manifest = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(manifest["status"], "TEST")
        self.assertEqual(manifest["archive"]["branch"], "reports")

    def test_large_json_is_gzipped_for_archive_without_changing_local_file(self):
        import gzip
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path = root / "large_report.json"
            original = b'{"rows":"' + (b"repeated-report-row," * 600000) + b'"}'
            path.write_bytes(original)
            archived_path, payload, metadata = _archive_payload(path, path.name)
            self.assertEqual(archived_path, "large_report.json.gz")
            self.assertEqual(gzip.decompress(payload), original)
            self.assertEqual(metadata["original_size_bytes"], len(original))
            self.assertEqual(metadata["compressed_size_bytes"], len(payload))
            self.assertEqual(path.read_bytes(), original)

    def test_archive_without_write_token_is_explicitly_blocked(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "manifest.json").write_text(json.dumps({
                "quality": {"status": "PASS"}, "archive": {"status": "PENDING"}
            }), encoding="utf-8")
            with patch.dict(os.environ, {}, clear=True):
                result = archive_report("daily_1440", "2026-12-07", "run-1", root)
            manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(result["status"], "BLOCKED_MISSING_WRITE_TOKEN")
        self.assertEqual(manifest["archive"]["status"], "BLOCKED_MISSING_WRITE_TOKEN")


if __name__ == "__main__":
    unittest.main()
