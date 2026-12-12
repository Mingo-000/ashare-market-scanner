import hashlib
import json
import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from ashare.analysis.data_access.intraday_snapshots import (
    collection_manifest_path, find_latest_intraday_collection_manifest,
    load_intraday_board_snapshot,
)

class IntradaySnapshotAccessTests(unittest.TestCase):
    def _fixture(self, root):
        run_id, trade_date = "test-run-1", "2026-12-07"
        relative = Path("boards/main_sh/intraday_5m") / trade_date / "main_sh.json"
        artifact = root / relative
        artifact.parent.mkdir(parents=True)
        payload = {
            "board": "main_sh", "trade_date": trade_date, "target_time": "14:40",
            "target_interval": "14:35-14:40",
            "universe_count": 1, "valid_target_bars": 1, "raw_rows": 2,
            "parsed_rows": 2, "bad_rows": 0, "request_errors": [],
            "collected_at": "2026-12-07T14:41:00+08:00",
            "stocks": [{"stock": {"code": "600001", "name": "测试股份", "sec_code": "sh.600001", "board": "main_sh"},
                        "bars": [{"dt": "2026-12-07T14:40:00", "open": 10.0, "close": 10.2, "high": 10.3, "low": 9.9, "volume": 12.0}],
                        "parse_stats": {"raw": 2, "parsed": 2, "bad": 0},
                        "session_summary": {"session_open": 10.0, "session_high": 10.3,
                            "session_low": 9.9, "session_volume_raw": 12.0, "session_bar_count": 2}}],
        }
        artifact.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
        manifest = {"schema_version": "ashare_intraday_collection_manifest_v1",
                    "trade_date": trade_date, "run_id": run_id, "target_time": "14:40",
                    "target_interval": "14:35-14:40", "status": "PASS", "boards": [{"board": "main_sh", "status": "PASS",
                    "universe_count": 1, "valid_target_bars": 1, "coverage": 1.0,
                    "collection_file": relative.as_posix(), "sha256": digest,
                    "collected_at_bj": "2026-12-07T14:41:00+08:00"}]}
        path = collection_manifest_path(trade_date, run_id, root)
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(manifest), encoding="utf-8")
        return trade_date, run_id, artifact, path

    def test_finds_latest_matching_collection_for_reuse(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            folder = root / "market_snapshots" / "intraday_1440" / "2026-12-07"
            folder.mkdir(parents=True)
            for run_id, completed in (("older", "2026-12-07T14:42:00+08:00"), ("newer", "2026-12-07T14:45:00+08:00")):
                (folder / f"{run_id}-attempt-1.json").write_text(json.dumps({
                    "schema_version": "ashare_intraday_collection_manifest_v1",
                    "trade_date": "2026-12-07", "run_id": run_id, "target_time": "14:40",
                    "status": "PASS", "selected_boards": ["main_sh", "main_sz"],
                    "completed_at_bj": completed,
                }), encoding="utf-8")
            manifest, path = find_latest_intraday_collection_manifest(
                "2026-12-07", "14:40", ("main_sh",), root=root
            )
        self.assertEqual(manifest["run_id"], "newer")
        self.assertEqual(path.name, "newer-attempt-1.json")

    def test_collection_manifest_path_isolated_by_run_attempt(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with patch.dict(os.environ, {"ASHARE_RUN_ATTEMPT": "1"}, clear=True):
                first = collection_manifest_path("2026-12-07", "same-run", root)
            with patch.dict(os.environ, {"ASHARE_RUN_ATTEMPT": "2"}, clear=True):
                second = collection_manifest_path("2026-12-07", "same-run", root)
            self.assertNotEqual(first, second)
            self.assertIn("attempt-1", first.name)
            self.assertIn("attempt-2", second.name)

    def test_loads_exact_frozen_board_snapshot_and_restores_datetime(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            trade_date, run_id, artifact, manifest = self._fixture(root)
            result = load_intraday_board_snapshot("main_sh", trade_date, run_id, root=root)
            self.assertEqual(result["status"], "PASS")
            self.assertEqual(result["collection_file"], str(artifact))
            self.assertEqual(result["collection_manifest_file"], str(manifest))
            self.assertEqual(result["results"][0][1][0]["dt"], datetime(2026, 12, 7, 14, 40))
            self.assertEqual(result["results"][0][2]["session_summary"]["session_volume_raw"], 12.0)
            self.assertEqual(result["stocks"][0]["code"], "600001")

    def test_snapshot_reader_excludes_stocks_without_exact_target_bar(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            trade_date, run_id, artifact, manifest_path = self._fixture(root)
            payload = json.loads(artifact.read_text(encoding="utf-8"))
            payload["stocks"][0]["bars"][0]["dt"] = "2026-12-07T14:35:00"
            artifact.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest["boards"][0]["sha256"] = digest
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            result = load_intraday_board_snapshot("main_sh", trade_date, run_id, root=root)
        self.assertEqual(result["results"], [])
        self.assertEqual(result["valid_target_bars"], 0)
        self.assertEqual(result["status"], "FAILED")
        self.assertEqual(result["failures"][0]["failure_stage"], "collection")

    def test_unselected_board_is_not_loaded_as_a_failure(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            trade_date, run_id, _, _ = self._fixture(root)
            with self.assertRaisesRegex(ValueError, "was not selected"):
                load_intraday_board_snapshot("star", trade_date, run_id, root=root)

    def test_snapshot_reader_marks_unlisted_collection_members_as_failures(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            trade_date, run_id, artifact, manifest_path = self._fixture(root)
            payload = json.loads(artifact.read_text(encoding="utf-8"))
            payload["universe"] = [payload["stocks"][0]["stock"]]
            payload["stocks"] = []
            artifact.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest["boards"][0]["sha256"] = digest
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            result = load_intraday_board_snapshot("main_sh", trade_date, run_id, root=root)
        self.assertEqual(result["valid_target_bars"], 0)
        self.assertEqual(result["failed_count"], 1)
        self.assertEqual(result["failures"][0]["error"], "stock_missing_from_collection_payload")

    def test_rejects_modified_collection_artifact_by_sha256(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            trade_date, run_id, artifact, _ = self._fixture(root)
            artifact.write_text(artifact.read_text(encoding="utf-8") + " ", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "SHA256 mismatch"):
                load_intraday_board_snapshot("main_sh", trade_date, run_id, root=root)

    def test_rejects_wrong_board_or_missing_run_manifest(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            trade_date, run_id, _, _ = self._fixture(root)
            with self.assertRaisesRegex(ValueError, "Unsupported board"):
                load_intraday_board_snapshot("unknown", trade_date, run_id, root=root)
            with self.assertRaises(FileNotFoundError):
                load_intraday_board_snapshot("main_sh", trade_date, "different-run", root=root)

if __name__ == "__main__":
    unittest.main()
