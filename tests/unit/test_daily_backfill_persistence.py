import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from ashare.collectors.daily_backfill import (
    _atomic_write_daily_snapshot, backfill_stock_history,
)


STOCKS = [
    ("sh.600001", "沪市样本"),
    ("sz.000001", "深市样本"),
    ("sz.300001", "创业板样本"),
    ("sh.688001", "科创板样本"),
]


class FakeQuery:
    def __init__(self, fields, rows):
        self.fields = fields.split(",") if isinstance(fields, str) else list(fields)
        self.rows = rows
        self.index = -1
        self.error_code = "0"
        self.error_msg = ""

    def next(self):
        self.index += 1
        return self.index < len(self.rows)

    def get_row_data(self):
        return [self.rows[self.index].get(field, "") for field in self.fields]


class FakeBaoStock:
    def __init__(self, missing_codes=(), failing_codes=(), suspended_codes=(),
                 unknown_codes=(), ipo_dates=None, out_dates=None):
        self.missing_codes = set(missing_codes)
        self.failing_codes = set(failing_codes)
        self.suspended_codes = set(suspended_codes)
        self.unknown_codes = set(unknown_codes)
        self.ipo_dates = ipo_dates or {}
        self.out_dates = out_dates or {}
        self.history_calls = {}
        self.logout_count = 0

    def login(self):
        return SimpleNamespace(error_code="0", error_msg="")

    def logout(self):
        self.logout_count += 1

    def query_stock_basic(self):
        rows = [
            {"code": code, "code_name": name, "ipoDate": self.ipo_dates.get(code, "2000-01-01"),
             "outDate": self.out_dates.get(code, ""), "type": "1",
             "status": "0" if self.out_dates.get(code, "") else "1"}
            for code, name in STOCKS
        ]
        return FakeQuery(
            ["code", "code_name", "ipoDate", "outDate", "type", "status"], rows
        )

    def query_all_stock(self, day):
        rows = [
            {"code": code, "code_name": name,
             "tradeStatus": "" if code in self.unknown_codes else ("0" if code in self.suspended_codes else "1")}
            for code, name in STOCKS
        ]
        return FakeQuery(["code", "code_name", "tradeStatus"], rows)

    def query_history_k_data_plus(self, code, fields, start, end, frequency, adjustflag):
        self.history_calls[code] = self.history_calls.get(code, 0) + 1
        if code in self.failing_codes:
            raise RuntimeError("simulated transport failure")
        if code in self.missing_codes:
            rows = []
        else:
            rows = [{
                "date": start, "code": code,
                "open": "10", "high": "11", "low": "9", "close": "10.5",
                "volume": "1000", "amount": "10500", "tradestatus": "1",
            }]
        return FakeQuery(fields, rows)


class DailyBackfillPersistenceTests(unittest.TestCase):
    def test_only_complete_four_board_date_is_persisted(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            api = FakeBaoStock()
            audit = {"stock_daily": {}}
            with patch("ashare.collectors.daily_backfill.data_root", return_value=root):
                result = backfill_stock_history(["2026-12-04"], audit, api=api)

            self.assertEqual(result["status"], "PASS")
            self.assertEqual(result["complete_dates"], 4)
            for board in ("main_sh", "main_sz", "chinext", "star"):
                path = root / "boards" / board / "daily" / "2026-12-04.csv"
                self.assertTrue(path.is_file(), board)
                self.assertIn("2026-12-04", path.read_text(encoding="utf-8-sig"))
            self.assertIn("sh.600001", (root / "boards" / "main_sh" / "daily" / "2026-12-04.csv").read_text(encoding="utf-8-sig"))
            self.assertEqual(api.logout_count, 1)

    def test_suspended_stock_is_not_counted_as_missing_or_given_ohlc(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            api = FakeBaoStock(suspended_codes={"sh.600001"})
            audit = {"stock_daily": {}}
            with patch("ashare.collectors.daily_backfill.data_root", return_value=root):
                result = backfill_stock_history(["2026-12-04"], audit, api=api)

            self.assertEqual(result["status"], "PASS")
            main_sh = result["date_results"][0]
            self.assertEqual(main_sh["status_counts"]["SUSPENDED"], 1)
            self.assertEqual(main_sh["expected"], 0)
            self.assertFalse(api.history_calls.get("sh.600001"))
            suspended_file = root / "boards" / "main_sh" / "daily" / "2026-12-04.csv"
            self.assertTrue(suspended_file.is_file())
            self.assertNotIn("sh.600001", suspended_file.read_text(encoding="utf-8-sig"))
            self.assertEqual(main_sh["coverage_pct"], 100.0)

    def test_unknown_status_blocks_persistence_instead_of_reducing_denominator(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            api = FakeBaoStock(unknown_codes={"sh.600001"})
            audit = {"stock_daily": {}}
            with patch("ashare.collectors.daily_backfill.data_root", return_value=root):
                result = backfill_stock_history(["2026-12-04"], audit, api=api)

            self.assertEqual(result["status"], "PARTIAL")
            self.assertEqual(result["date_results"][0]["unknown_status_count"], 1)
            self.assertFalse((root / "boards" / "main_sh" / "daily" / "2026-12-04.csv").exists())

    def test_delisted_state_is_excluded_by_out_date_not_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            api = FakeBaoStock(out_dates={"sh.600001": "2026-12-03"})
            audit = {"stock_daily": {}}
            with patch("ashare.collectors.daily_backfill.data_root", return_value=root):
                result = backfill_stock_history(["2026-12-04"], audit, api=api)
            self.assertEqual(result["date_results"][0]["status_counts"]["DELISTED"], 1)

    def test_not_listed_state_is_excluded_by_ipo_date_not_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            api = FakeBaoStock(ipo_dates={"sh.600001": "2026-12-05"})
            audit = {"stock_daily": {}}
            with patch("ashare.collectors.daily_backfill.data_root", return_value=root):
                result = backfill_stock_history(["2026-12-04"], audit, api=api)
            self.assertEqual(result["date_results"][0]["status_counts"]["NOT_LISTED"], 1)

    def test_atomic_snapshot_refuses_incomplete_replacement(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "2026-12-04.csv"
            target.write_text(
                "date,code,name,open,high,low,close,volume,amount\n"
                "2026-12-04,sh.600001,样本,10,11,9,10.5,1000,10500\n",
                encoding="utf-8",
            )
            original = target.read_bytes()
            invalid = [{"date": "2026-12-04", "code": "sh.600001", "name": "样本",
                        "open": "", "high": "", "low": "", "close": "",
                        "volume": "", "amount": ""}]
            with self.assertRaises(RuntimeError):
                _atomic_write_daily_snapshot(
                    target, invalid, {"sh.600001"}, "main_sh", "2026-12-04", {}
                )
            self.assertEqual(target.read_bytes(), original)

    def test_each_stock_is_read_at_most_twice_after_failures(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            api = FakeBaoStock(failing_codes={"sh.600001"})
            audit = {"stock_daily": {}}
            with patch("ashare.collectors.daily_backfill.data_root", return_value=root):
                result = backfill_stock_history(["2026-12-04"], audit, api=api)

            self.assertEqual(api.history_calls["sh.600001"], 2)
            self.assertLessEqual(max(api.history_calls.values()), 2)
            self.assertEqual(result["status"], "PARTIAL")
            self.assertEqual(result["fetch_error_count"], 1)

    def test_incomplete_board_is_not_written_and_existing_version_is_backed_up(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            existing = root / "boards" / "main_sh" / "daily" / "2026-12-04.csv"
            existing.parent.mkdir(parents=True)
            existing.write_text("original-data\n", encoding="utf-8")
            api = FakeBaoStock(missing_codes={"sz.300001"})
            audit = {"stock_daily": {}}
            with patch("ashare.collectors.daily_backfill.data_root", return_value=root):
                result = backfill_stock_history(["2026-12-04"], audit, api=api)

            self.assertEqual(result["status"], "PARTIAL")
            self.assertIn("sh.600001", existing.read_text(encoding="utf-8-sig"))
            main_sh_result = next(
                item for item in result["date_results"] if item["board"] == "main_sh"
            )
            backup = Path(main_sh_result["persistence"]["backup_path"])
            self.assertEqual(backup.read_text(encoding="utf-8"), "original-data\n")
            self.assertEqual(
                hashlib.sha256(backup.read_bytes()).hexdigest(),
                main_sh_result["persistence"]["backup_sha256"],
            )
            manifest = json.loads(Path(main_sh_result["persistence"]["manifest_path"]).read_text(encoding="utf-8"))
            self.assertEqual(manifest["source"], "BaoStock query_stock_basic + query_all_stock + query_history_k_data_plus")
            self.assertEqual(manifest["coverage"], 1.0)
            self.assertEqual(manifest["sha256"], main_sh_result["persistence"]["sha256"])
            self.assertTrue((root / "boards" / "main_sz" / "daily" / "2026-12-04.csv").is_file())
            self.assertFalse((root / "boards" / "chinext" / "daily" / "2026-12-04.csv").exists())
            self.assertTrue((root / "boards" / "star" / "daily" / "2026-12-04.csv").is_file())
            self.assertEqual(api.logout_count, 1)


if __name__ == "__main__":
    unittest.main()
