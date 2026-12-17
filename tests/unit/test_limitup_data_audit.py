import csv
import tempfile
import unittest
from pathlib import Path

from scripts.research.audit_limitup_data import audit_daily_board, run_audit


class LimitupDataAuditTests(unittest.TestCase):
    def _write_daily(self, root: Path, board: str, filename: str, rows):
        folder = root / "boards" / board / "daily"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / filename
        fields = ["date", "code", "open", "high", "low", "close", "volume", "amount"]
        with path.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
        return path

    def test_daily_inventory_counts_codes_dates_and_duplicates_read_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rows = [
                {"date": "2026-01-02", "code": "sh.600000", "open": 10, "high": 11, "low": 9, "close": 10.5, "volume": 100, "amount": 1000},
                {"date": "2026-01-02", "code": "sh.600000", "open": 10, "high": 11, "low": 9, "close": 10.5, "volume": 100, "amount": 1000},
            ]
            path = self._write_daily(root, "main_sh", "2026-01-02.csv", rows)
            before = path.read_bytes()
            report = audit_daily_board(root, "main_sh")
            self.assertEqual(report["row_count"], 2)
            self.assertEqual(report["unique_codes"], 1)
            self.assertEqual(report["unique_dates"], 1)
            self.assertEqual(report["quality"]["duplicate_code_date_within_file"], 1)
            self.assertEqual(path.read_bytes(), before)
            self.assertFalse(report["missing_required_columns"])

    def test_missing_main_board_blocks_daily_readiness(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._write_daily(root, "main_sh", "2026-01-02.csv", [
                {"date": "2026-01-02", "code": "sh.600000", "open": 10, "high": 11, "low": 9, "close": 10.5, "volume": 100, "amount": 1000}
            ])
            result = run_audit(root)
            self.assertTrue(result["daily_bars"]["main_sh"]["file_count"])
            self.assertEqual(result["daily_bars"]["main_sz"]["file_count"], 0)
            self.assertFalse(result["readiness"]["daily_bars_present_for_both_main_boards"])
            self.assertFalse(result["source_mutated"])

    def test_auxiliary_asset_discovery_reports_minute_and_state_candidates(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            minute = root / "boards" / "main_sh" / "5min"
            minute.mkdir(parents=True)
            (minute / "2026-01-02.csv").write_text("time,code,open\n", encoding="utf-8")
            (root / "metadata").mkdir()
            (root / "metadata" / "historical_universe.csv").write_text("code,date\n", encoding="utf-8")
            result = run_audit(root)
            self.assertTrue(result["auxiliary_assets"]["minute_data_candidate_directories"])
            self.assertTrue(result["auxiliary_assets"]["historical_state_candidate_files"])


    def test_intraday_snapshot_metadata_is_read_without_mutating_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            intraday = root / "boards" / "main_sh" / "intraday_5m" / "2026-01-02" / "snapshot.json"
            intraday.parent.mkdir(parents=True)
            payload = {
                "board": "main_sh", "trade_date": "2026-01-02", "target_time": "14:40",
                "target_interval": "14:35-14:40", "source": "fixture",
                "universe_count": 1, "valid_target_bars": 1, "status": "PASS",
                "stocks": [{"bars": [{"dt": "2026-01-02T14:35:00"}, {"dt": "2026-01-02T14:40:00"}]}],
            }
            intraday.write_text(__import__("json").dumps(payload), encoding="utf-8")
            manifest = root / "market_snapshots" / "intraday_1440" / "2026-01-02" / "run-attempt-1.json"
            manifest.parent.mkdir(parents=True)
            manifest.write_text(__import__("json").dumps({
                "trade_date": "2026-01-02", "target_time": "14:40",
                "target_interval": "14:35-14:40", "run_id": "run",
                "boards": [{"board": "main_sh", "status": "PASS", "valid_target_bars": 1}],
            }), encoding="utf-8")
            before = intraday.read_bytes()
            result = run_audit(root)
            self.assertEqual(result["intraday_inspection"]["intraday_1440_manifest_dates"], ["2026-01-02"])
            self.assertEqual(result["intraday_inspection"]["intraday_1440_manifest_target_times"], ["14:40"])
            self.assertEqual(intraday.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
