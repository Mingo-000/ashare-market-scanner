"""Offline tests for STAR five-minute orchestration."""
import csv
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from ashare.orchestration.star_five_minute import load_baostock_rows, run_star_five_minute


class StarFiveMinuteOrchestrationTests(unittest.TestCase):
    def test_load_baostock_rows_groups_by_stock(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bars.csv"
            with path.open("w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=["code", "date", "time", "close"])
                writer.writeheader()
                writer.writerows([
                    {"code": "sh.688001", "date": "2026-12-04", "time": "20261204093000", "close": "10"},
                    {"code": "sh.688001", "date": "2026-12-04", "time": "20261204093500", "close": "11"},
                ])
            rows = load_baostock_rows(path)
            self.assertEqual(len(rows["sh.688001"]), 2)
            self.assertEqual(load_baostock_rows(None), {})

    def test_orchestrator_combines_collector_and_comparison_without_network(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data_path = root / "bars.csv"
            with data_path.open("w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=["code", "time", "close"])
                writer.writeheader()
                writer.writerow({"code": "sh.688001", "time": "20261204093500", "close": "10.1"})

            stocks = [{"code": "sh.688001", "name": "样本股"}]
            calls = []
            def collector(**kwargs):
                calls.append(("collector", kwargs["stocks"]))
                return {
                    "trade_date_collected": "2026-12-04",
                    "collection_verdict": "BAOSTOCK_FULL_UNIVERSE_COLLECTED",
                    "baostock_data_csv": str(data_path),
                    "baostock_errors_by_code": {},
                }
            def tencent_fetcher(items, trade_date):
                calls.append(("tencent", trade_date))
                return {
                    "sh.688001": {
                        "http_ok": True, "raw_row_count": 1,
                        "rows": [{
                            "raw_time": "202612040930",
                            "plus5_dt": datetime(2026, 12, 4, 9, 35),
                            "close": 10.1,
                        }],
                    }
                }

            result = run_star_five_minute(
                collector=collector,
                universe_loader=lambda: stocks,
                tencent_fetcher=tencent_fetcher,
                now=datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc),
                report_dir=root / "reports",
            )
            self.assertEqual(result["collection_verdict"], "BAOSTOCK_FULL_UNIVERSE_COLLECTED")
            self.assertEqual(result["timestamp_match_count_using_tencent_label_plus_5min"], 1)
            self.assertEqual([item[0] for item in calls], ["collector", "tencent"])
            self.assertTrue(Path(result["source_comparison_report_path"]).exists())


if __name__ == "__main__":
    unittest.main()
