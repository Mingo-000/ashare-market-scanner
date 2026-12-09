import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ashare.orchestration.opening_0945_task import run_opening_0945


class Opening0945CollectionTaskTests(unittest.TestCase):
    def test_collection_task_does_not_create_report_send_email_or_archive(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp)
            manifest = {
                "trade_date": "2026-12-09", "signal_date": "2026-12-08",
                "pool_count": 1, "complete_stock_count": 1,
                "failed_stock_count": 0, "saved_bar_count": 3,
            }
            (output / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            collected = {
                "output_dir": str(output), "signal_date": "2026-12-08",
                "pool_count": 1, "complete_stock_count": 1,
                "failed_stock_count": 0, "saved_bar_count": 3,
            }
            with patch.dict(os.environ, {"COLLECT_MARKET": "false", "ASHARE_RUN_ID": "test-run", "ASHARE_RUN_ATTEMPT": "1", "ASHARE_GITHUB_SHA": "a" * 40}, clear=True), \
                 patch("ashare.orchestration.opening_0945_task.run_backfill", return_value=collected), \
                 patch("ashare.orchestration.opening_0945_task.MarketIndexCollector") as market, \
                 patch("ashare.orchestration.run_receipts.results_root", return_value=output / "receipts"):
                result = run_opening_0945("2026-12-09")

            market.assert_not_called()
            self.assertEqual(result["notification"], "NOT_SENT_COLLECTION_ONLY")
            self.assertEqual(result["archive"], "NOT_HANDLED_BY_COLLECTOR")
            self.assertEqual(result["analysis"], "PENDING_SEPARATE_TASK")
            self.assertFalse((output / "opening_collection_report.json").exists())
            updated = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
            self.assertFalse(updated["collection_selection"]["collect_market"])


if __name__ == "__main__":
    unittest.main()
