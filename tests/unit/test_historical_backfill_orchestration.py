"""Offline tests for stock-only historical backfill orchestration."""
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from ashare.orchestration.historical_backfill import run_historical_backfill


class HistoricalBackfillOrchestrationTests(unittest.TestCase):
    def test_runs_calendar_then_stock_backfill_and_writes_report(self):
        calls = []

        def calendar(start, end):
            calls.append(("calendar", start, end))
            return ["2026-06-01", "2026-06-02"]

        def stock(dates, audit):
            calls.append(("stock", list(dates)))
            audit["stock_daily"] = {"status": "PASS"}

        with tempfile.TemporaryDirectory() as tmp:
            now = datetime(2026, 6, 3, 10, 0, tzinfo=timezone.utc)
            result = run_historical_backfill(
                "2026-06-01", "2026-06-02",
                calendar_provider=calendar,
                stock_backfill=stock,
                now=now,
                report_dir=Path(tmp),
            )
            self.assertEqual(result["verdict"], "PASS")
            self.assertEqual([item[0] for item in calls], ["calendar", "stock"])
            self.assertTrue(Path(result["report_path"]).exists())
            saved = json.loads(Path(result["report_path"]).read_text(encoding="utf-8"))
            self.assertEqual(saved["period"]["trading_sessions"], 2)
            self.assertEqual(saved["task"], "historical_stock_daily_backfill")
            self.assertNotIn("sector_daily", saved)

    def test_calendar_failure_stops_before_stock_writes(self):
        calls = []

        with tempfile.TemporaryDirectory() as tmp:
            result = run_historical_backfill(
                "2026-06-01", "2026-06-02",
                calendar_provider=lambda *_: [],
                stock_backfill=lambda dates, audit: calls.append("stock"),
                report_dir=Path(tmp),
            )
            self.assertEqual(result["verdict"], "FAILED")
            self.assertIn("No trading dates", result["fatal_error"])
            self.assertEqual(calls, [])

    def test_partial_stock_data_does_not_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = run_historical_backfill(
                "2026-06-01", "2026-06-02",
                calendar_provider=lambda *_: ["2026-06-01"],
                stock_backfill=lambda dates, audit: audit.update(
                    stock_daily={"status": "PARTIAL"}
                ),
                report_dir=Path(tmp),
            )
            self.assertEqual(result["verdict"], "PARTIAL")


if __name__ == "__main__":
    unittest.main()
