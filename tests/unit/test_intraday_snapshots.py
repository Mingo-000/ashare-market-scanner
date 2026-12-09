import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from ashare.analysis.data_access.intraday_snapshots import load_intraday_board_snapshot

class IntradaySnapshotStatusTests(unittest.TestCase):
    def test_legacy_missing_bar_is_resolved_as_suspended(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            artifact = root / "boards/main_sh/intraday_5m/2026-12-08/legacy.json"
            artifact.parent.mkdir(parents=True)
            payload = {
                "trade_date": "2026-12-08", "target_time": "14:40", "board": "main_sh",
                "universe_count": 1,
                "universe": [{"code": "603778", "name": "国晟科技", "board": "main_sh"}],
                "stocks": [],
                "failures": [{"code": "603778", "name": "国晟科技", "board": "main_sh",
                    "failure_stage": "collection", "request_count": 2,
                    "error": "target_bar_missing_after_two_requests"}],
                "raw_rows": 0, "parsed_rows": 0, "bad_rows": 0,
            }
            artifact.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            manifest = {
                "schema_version": "ashare_intraday_collection_manifest_v1",
                "trade_date": "2026-12-08", "run_id": "legacy",
                "target_time": "14:40", "target_interval": "14:35-14:40",
                "snapshot_version": "1440", "selected_boards": ["main_sh"],
                "boards": [{"board": "main_sh", "collection_file": artifact.relative_to(root).as_posix(),
                    "sha256": hashlib.sha256(artifact.read_bytes()).hexdigest(),
                    "universe_count": 1, "valid_target_bars": 0, "failed_count": 1}],
            }
            manifest_path = root / "market_snapshots/intraday_1440/2026-12-08/legacy.json"
            manifest_path.parent.mkdir(parents=True)
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            with patch("ashare.analysis.data_access.intraday_snapshots.data_root", return_value=root), patch(
                "ashare.analysis.data_access.intraday_snapshots.fetch_trading_statuses",
                return_value={"603778": {"status": "SUSPENDED", "tradestatus": "0", "source": "baostock", "attempts": 1}},
            ):
                result = load_intraday_board_snapshot("main_sh", "2026-12-08", "legacy")
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["suspended_count"], 1)
        self.assertEqual(result["suspended_codes"], ["603778"])
        self.assertEqual(result["accounted_coverage"], 1.0)
        self.assertIsNone(result["tradable_coverage"])
