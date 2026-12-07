import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from ashare.reporting.lifecycle import validate_report, write_manifest, archive_report

class ReportingLifecycleTests(unittest.TestCase):
    def test_missing_artifact_fails_quality_gate(self):
        with tempfile.TemporaryDirectory() as temp:
            result = validate_report("daily_1440", {"trade_date": "2026-12-07", "boards": []}, Path(temp), ["report.md"])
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

if __name__ == "__main__":
    unittest.main()
