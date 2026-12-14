import hashlib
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
    ("sh.600002", "沪市样本二"),
]
MINIMUMS_FOR_TEST = {"main_sh": 1, "main_sz": 1, "chinext": 1, "star": 1}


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
    def __init__(self, fail_codes=(), date_pools=None, incomplete_codes=()):
        self.fail_codes = set(fail_codes)
        self.date_pools = date_pools or {}
        self.incomplete_codes = set(incomplete_codes)
        self.calls = {}
        self.pool_dates = []
        self.logout_count = 0

    def login(self):
        return SimpleNamespace(error_code="0", error_msg="")

    def logout(self):
        self.logout_count += 1

    def query_all_stock(self, day):
        self.pool_dates.append(day)
        stocks = self.date_pools.get(day, STOCKS)
        return FakeQuery(
            ["code", "code_name"],
            [{"code": code, "code_name": name} for code, name in stocks],
        )

    def query_history_k_data_plus(self, code, fields, start, end, frequency, adjustflag):
        call_key = (code, start)
        self.calls[call_key] = self.calls.get(call_key, 0) + 1
        if code in self.fail_codes:
            raise RuntimeError("simulated transport failure")
        dates = sorted(day for day, stocks in self.date_pools.items()
                       if any(stock_code == code for stock_code, _ in stocks))
        if not dates:
            dates = [start]
        rows = []
        for day in dates:
            if start <= day <= end:
                row = {
                    "date": day, "code": code, "open": "10", "high": "11",
                    "low": "9", "close": "10.5", "volume": "1000", "amount": "10500",
                }
                if code in self.incomplete_codes:
                    row["amount"] = ""
                rows.append(row)
        return FakeQuery(fields, rows)


class DailyBackfillPersistenceTests(unittest.TestCase):
    def test_each_date_uses_its_own_historical_pool(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            first = STOCKS
            second = STOCKS[:-1]
            api = FakeBaoStock(date_pools={"2026-12-07": first, "2026-12-08": second})
            with patch("ashare.collectors.daily_backfill.data_root", return_value=root), \
                 patch.dict("ashare.collectors.daily_backfill.MINIMUMS", MINIMUMS_FOR_TEST):
                result = backfill_stock_history(["2026-12-07", "2026-12-08"], {"stock_daily": {}}, api=api)
            self.assertEqual(api.pool_dates, ["2026-12-07", "2026-12-08"])
            self.assertTrue((root / "boards/main_sh/daily/2026-12-07.csv").is_file())
            self.assertTrue((root / "boards/main_sz/daily/2026-12-08.csv").is_file())
            first_sh = (root / "boards/main_sh/daily/2026-12-07.csv").read_text(encoding="utf-8-sig")
            second_sh = (root / "boards/main_sh/daily/2026-12-08.csv").read_text(encoding="utf-8-sig")
            self.assertIn("sh.600002", first_sh)
            self.assertNotIn("sh.600002", second_sh)
            self.assertEqual(result["max_requests_observed"], 1)

    def test_single_stock_is_requested_at_most_twice(self):
        with tempfile.TemporaryDirectory() as tmp:
            api = FakeBaoStock(fail_codes={"sh.600001"})
            with patch("ashare.collectors.daily_backfill.data_root", return_value=Path(tmp)), \
                 patch.dict("ashare.collectors.daily_backfill.MINIMUMS", MINIMUMS_FOR_TEST):
                result = backfill_stock_history(["2026-12-07"], {"stock_daily": {}}, api=api)
            self.assertEqual(api.calls[("sh.600001", "2026-12-07")], 2)
            self.assertLessEqual(max(api.calls.values()), 2)
            self.assertEqual(result["status"], "PARTIAL")

    def test_snapshot_replaces_when_field_completeness_improves(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "2026-12-07.csv"
            expected = {"sh.600001"}
            old = [{
                "date": "2026-12-07", "code": "sh.600001", "name": "样本",
                "open": "10", "high": "11", "low": "9", "close": "10.5",
                "volume": "1000", "amount": "",
            }]
            target.write_text(
                "date,code,name,open,high,low,close,volume,amount\n"
                "2026-12-07,sh.600001,样本,10,11,9,10.5,1000,\n",
                encoding="utf-8",
            )
            new = [dict(old[0], amount="10500")]
            result = _atomic_write_daily_snapshot(target, new, expected, "main_sh", "2026-12-07")
            self.assertTrue(result["replaced"])
            self.assertGreater(
                result["new_quality"]["field_completeness"],
                result["old_quality"]["field_completeness"],
            )
            backup = Path(result["backup_path"])
            self.assertEqual(hashlib.sha256(backup.read_bytes()).hexdigest(), result["backup_sha256"])
            self.assertIn("10500", target.read_text(encoding="utf-8-sig"))

    def test_same_stock_is_requested_separately_for_each_date(self):
        with tempfile.TemporaryDirectory() as tmp:
            api = FakeBaoStock(date_pools={
                "2026-12-07": STOCKS,
                "2026-12-08": STOCKS,
            })
            with patch("ashare.collectors.daily_backfill.data_root", return_value=Path(tmp)), \
                 patch.dict("ashare.collectors.daily_backfill.MINIMUMS", MINIMUMS_FOR_TEST):
                result = backfill_stock_history(
                    ["2026-12-07", "2026-12-08"], {"stock_daily": {}}, api=api
                )
            self.assertEqual(api.calls[("sh.600001", "2026-12-07")], 1)
            self.assertEqual(api.calls[("sh.600001", "2026-12-08")], 1)
            self.assertEqual(result["max_requests_observed"], 1)
            self.assertEqual(result["status"], "PASS")

    def test_coverage_improvement_alone_allows_replacement(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "2026-12-07.csv"
            target.write_text(
                "date,code,name,open,high,low,close,volume,amount\n"
                "2026-12-07,sh.600001,样本一,10,11,9,10.5,1000,10500\n",
                encoding="utf-8",
            )
            expected = {"sh.600001", "sh.600002"}
            new_rows = [
                {"date": "2026-12-07", "code": "sh.600001", "name": "样本一",
                 "open": "10", "high": "11", "low": "9", "close": "10.5",
                 "volume": "1000", "amount": "10500"},
                {"date": "2026-12-07", "code": "sh.600002", "name": "样本二",
                 "open": "", "high": "", "low": "", "close": "",
                 "volume": "", "amount": ""},
            ]
            result = _atomic_write_daily_snapshot(
                target, new_rows, expected, "main_sh", "2026-12-07"
            )
            self.assertTrue(result["replaced"])
            self.assertGreater(
                result["new_quality"]["coverage"],
                result["old_quality"]["coverage"],
            )

    def test_no_quality_improvement_keeps_existing_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "2026-12-07.csv"
            target.write_text(
                "date,code,name,open,high,low,close,volume,amount\n"
                "2026-12-07,sh.600001,样本,10,11,9,10.5,1000,10500\n",
                encoding="utf-8",
            )
            original = target.read_bytes()
            result = _atomic_write_daily_snapshot(
                target,
                [{"date": "2026-12-07", "code": "sh.600001", "name": "样本",
                  "open": "10", "high": "11", "low": "9", "close": "10.5",
                  "volume": "1000", "amount": "10500"}],
                {"sh.600001"}, "main_sh", "2026-12-07",
            )
            self.assertFalse(result["replaced"])
            self.assertEqual(target.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
