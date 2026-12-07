import csv
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from ashare.collectors.sina_sector_history import (
    SinaSectorHistoryCollector, normalize_sina_kline,
)


class FakeHistoryClient:
    def __init__(self, bars_by_code):
        self.bars_by_code = bars_by_code
        self.http_log = [{"http_status": 200}]
        self.breaker_open = False

    def get_sector_history(self, code, start_date, end_date):
        value = self.bars_by_code.get(code)
        if isinstance(value, Exception):
            raise value
        return value

    def status_counts(self):
        return {"200": len(self.http_log)}


class SinaSectorHistoryTests(unittest.TestCase):
    def setUp(self):
        self.start, self.end = "2026-06-01", "2026-06-03"
        self.bars = [
            {"day": "2026-06-01", "open": "10", "high": "11", "low": "9.5",
             "close": "10.5", "volume": "1000", "amount": "12000"},
            {"day": "2026-06-02", "open": "10.5", "high": "11.5", "low": "10",
             "close": "11", "volume": "1200", "amount": "14000"},
            {"day": "2026-06-03", "open": "11", "high": "11.2", "low": "10.2",
             "close": "10.8", "volume": "900", "amount": "10000"},
        ]
        self.now = datetime(2026, 12, 7, 10, 0, tzinfo=timezone.utc)

    def _prepare_baseline(self, base):
        snapshot = base / "members" / "snapshots" / "2026-06-01_baseline"
        snapshot.mkdir(parents=True)
        (snapshot / "manifest.json").write_text('{"status":"PASS"}', encoding="utf-8")
        (snapshot / "members.csv").write_text("stock_code\n600000\n", encoding="utf-8")
        with (snapshot / "sector_master.csv").open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=[
                "sector_type", "sector_code", "sector_name", "index_available",
            ])
            writer.writeheader()
            writer.writerows([
                {"sector_type": "industry", "sector_code": "new_a",
                 "sector_name": "行业A", "index_available": "True"},
                {"sector_type": "concept", "sector_code": "gn_a",
                 "sector_name": "概念A", "index_available": "True"},
                {"sector_type": "concept", "sector_code": "gn_members_only",
                 "sector_name": "仅成分概念", "index_available": "False"},
            ])

    def test_normalize_sina_daily_kline_and_filter_range(self):
        payload = self.bars + [
            {"day": "2026-06-04", "open": 10, "high": 11, "low": 9,
             "close": 10, "volume": 10}
        ]
        rows = normalize_sina_kline(payload, self.start, self.end)
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0]["date"], self.start)
        self.assertEqual(rows[-1]["close"], 10.8)

    def test_normalize_rejects_duplicate_dates(self):
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            normalize_sina_kline(self.bars + [self.bars[0]], self.start, self.end)

    def test_normalize_rejects_invalid_ohlcv(self):
        with self.assertRaisesRegex(ValueError, "inconsistent high"):
            normalize_sina_kline([dict(self.bars[0], high=8)], self.start, self.end)

    def test_collects_only_index_enabled_boards_and_publishes_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "data"
            self._prepare_baseline(base)
            client = FakeHistoryClient({"new_a": self.bars, "gn_a": self.bars})
            result = SinaSectorHistoryCollector(base, base / "reports", client).collect_range(
                self.start, self.end, now=self.now,
            )
            self.assertEqual(result["status"], "PASS")
            self.assertEqual(result["requested_board_count"], 2)
            self.assertEqual(result["successful_board_count"], 2)
            self.assertEqual(result["coverage"], 1.0)
            output = Path(result["output_dir"])
            self.assertTrue((output / "manifest.json").is_file())
            self.assertTrue((output / "industry_new_a.csv").is_file())
            self.assertTrue((output / "concept_gn_a.csv").is_file())
            self.assertFalse((output / "concept_gn_members_only.csv").exists())
            manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["sector_count"], 2)
            self.assertTrue(manifest["date_coverage_consistent"])

    def test_partial_failure_does_not_publish_any_sector_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "data"
            self._prepare_baseline(base)
            client = FakeHistoryClient({"new_a": self.bars, "gn_a": RuntimeError("HTTP 403")})
            result = SinaSectorHistoryCollector(base, base / "reports", client).collect_range(
                self.start, self.end, now=self.now,
            )
            self.assertEqual(result["status"], "PARTIAL_NOT_PUBLISHED")
            self.assertFalse((base / "history" / "daily" / f"{self.start}_{self.end}").exists())

    def test_existing_range_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "data"
            self._prepare_baseline(base)
            output = base / "history" / "daily" / f"{self.start}_{self.end}"
            output.mkdir(parents=True)
            marker = output / "keep.txt"
            marker.write_text("original", encoding="utf-8")
            result = SinaSectorHistoryCollector(base, base / "reports", FakeHistoryClient({})).collect_range(
                self.start, self.end, now=self.now,
            )
            self.assertEqual(result["status"], "BLOCKED_OUTPUT_EXISTS")
            self.assertEqual(marker.read_text(encoding="utf-8"), "original")


if __name__ == "__main__":
    unittest.main()
