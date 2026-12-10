import csv
import json
import os
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from ashare.diagnostics.historical_daily_readonly_audit import (
    audit_csv, audit_receipt, receipt_index, six_months_before,
)


class HistoricalDailyReadonlyAuditTests(unittest.TestCase):
    def test_six_month_window_clamps_month_end(self):
        self.assertEqual(six_months_before(date(2026, 8, 31)), date(2026, 2, 28))

    def test_csv_checks_duplicate_and_bad_price_without_modifying_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "2026-12-09.csv"
            path.write_text(
                "date,code,name,open,high,low,close,volume,amount,tradestatus\n"
                "2026-12-09,600000,AAA,10,11,9,10,100,1000,1\n"
                "2026-12-09,600000,AAA,0,11,9,10,100,1000,1\n",
                encoding="utf-8",
            )
            before = path.read_bytes()
            result = audit_csv(path, "main_sh", date(2026, 12, 9))
            self.assertEqual(result["rows"], 2)
            self.assertEqual(result["duplicate_code_rows"], 1)
            self.assertEqual(result["invalid_price_rows"], 1)
            self.assertEqual(path.read_bytes(), before)

    def test_missing_receipt_is_legacy_not_automatically_invalid(self):
        result = audit_receipt(
            {"path": "/tmp/stock.csv", "sha256": "abc"}, []
        )
        self.assertEqual(result["classification"], "LEGACY_NO_RUN_RECEIPT")

    def test_receipt_requires_same_path_and_sha(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / "2026-12-09.csv"
            data.write_text("data", encoding="utf-8")
            payload = {
                "workflow": "daily_close", "trade_date": "2026-12-09",
                "component": "daily_bars_main_sh", "run_id": "123",
                "run_attempt": "1", "commit_sha": "a" * 40, "status": "PASS",
                "details": {"snapshot_path": str(data), "snapshot_path_sha256": "wrong"},
            }
            receipt = Path(tmp) / "receipt.json"
            receipt.write_text(json.dumps(payload), encoding="utf-8")
            result = audit_receipt(
                {"path": str(data), "sha256": "actual"}, [(receipt, payload)]
            )
            self.assertEqual(result["classification"], "RECEIPT_PRESENT_BUT_NOT_VERIFIED")
            self.assertEqual(result["receipt_problems"][0]["problem"], "SNAPSHOT_SHA256_MISMATCH")


if __name__ == "__main__":
    unittest.main()
