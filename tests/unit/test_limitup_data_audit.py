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


if __name__ == "__main__":
    unittest.main()
