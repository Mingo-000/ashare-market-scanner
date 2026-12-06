"""Offline tests for historical backfill task orchestration."""
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from ashare.orchestration.historical_backfill import run_historical_backfill


class FakeMarketCollector:
    def __init__(self, calls):
        self.calls = calls

    def collect(self, start_date, end_date, trade_dates, now=None):
        self.calls.append(("market", start_date, end_date, list(trade_dates)))
        return {
            "warnings": [],
            "sector_universe": {"total_sectors": 2},
            "sector_master": {"persisted": True},
            "sector_daily": {"status": "PASS", "rows_total": 4},
            "sector_capital_flow": {"status": "PASS", "rows_total": 4},
            "sector_membership": {
                "current_snapshot_rows": 2,
                "current_snapshot_errors": [],
                "historical_membership_backfill": "NOT_AVAILABLE",
            },
            "report_path": "/isolated/market-context.json",
        }


class HistoricalBackfillOrchestrationTests(unittest.TestCase):
    def test_runs_calendar_stock_then_market_context_and_writes_report(self):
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
                market_collector=FakeMarketCollector(calls),
                now=now,
                report_dir=Path(tmp),
            )
            self.assertEqual(result["verdict"], "PASS")
            self.assertEqual([x[0] for x in calls], ["calendar", "stock", "market"])
            self.assertTrue(Path(result["report_path"]).exists())
            saved = json.loads(Path(result["report_path"]).read_text(encoding="utf-8"))
            self.assertEqual(saved["period"]["trading_sessions"], 2)
            self.assertEqual(saved["sector_universe"]["total_sectors"], 2)

    def test_calendar_failure_stops_before_writes_and_returns_failed(self):
        calls = []
        def empty_calendar(start, end):
            return []
        def stock(dates, audit):
            calls.append("stock")
        with tempfile.TemporaryDirectory() as tmp:
            result = run_historical_backfill(
                "2026-06-01", "2026-06-02",
                calendar_provider=empty_calendar,
                stock_backfill=stock,
                market_collector=FakeMarketCollector(calls),
                report_dir=Path(tmp),
            )
            self.assertEqual(result["verdict"], "FAILED")
            self.assertIn("No trading dates", result["fatal_error"])
            self.assertEqual(calls, [])

    def test_partial_stock_or_sector_data_does_not_pass(self):
        class PartialMarket:
            def collect(self, *args, **kwargs):
                return {
                    "warnings": [], "sector_universe": {},
                    "sector_master": {}, "sector_daily": {"status": "PARTIAL"},
                    "sector_capital_flow": {"status": "PASS"},
                    "sector_membership": {},
                }
        with tempfile.TemporaryDirectory() as tmp:
            result = run_historical_backfill(
                "2026-06-01", "2026-06-02",
                calendar_provider=lambda *_: ["2026-06-01"],
                stock_backfill=lambda dates, audit: audit.update(stock_daily={"status": "PASS"}),
                market_collector=PartialMarket(),
                report_dir=Path(tmp),
            )
            self.assertEqual(result["verdict"], "PARTIAL")


if __name__ == "__main__":
    unittest.main()
