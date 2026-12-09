import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ashare.collectors import historical_opening_data as target


class HistoricalOpeningDataTests(unittest.TestCase):
    def test_load_frozen_pool_requires_exact_previous_session_file(self):
        with tempfile.TemporaryDirectory() as root:
            from pathlib import Path
            with patch.object(target, "data_root", return_value=Path(root)):
                with patch.object(target, "latest_prior_main_board_daily_dates",
                                  return_value={"main_sh": "2026-12-08", "main_sz": "2026-12-08"}):
                    with self.assertRaises(FileNotFoundError):
                        target.load_frozen_pool("2026-12-09")

    def test_selects_three_expected_close_timestamps_and_maps_intervals(self):
        bars = [
            {"close_time": "09:35", "open": 10.0},
            {"close_time": "09:40", "open": 10.2},
            {"close_time": "09:45", "open": 10.1},
        ]
        selected, missing = target.select_first_three_bars(bars)
        self.assertEqual(missing, [])
        self.assertEqual([x["bar_start"] for x in selected], ["09:30", "09:35", "09:40"])
        self.assertEqual([x["bar_end"] for x in selected], ["09:35", "09:40", "09:45"])

    def test_missing_or_duplicate_timestamp_is_not_accepted(self):
        selected, missing = target.select_first_three_bars([
            {"close_time": "09:35"}, {"close_time": "09:35"}, {"close_time": "09:45"}
        ])
        self.assertEqual(len(selected), 1)
        self.assertEqual(missing, ["09:35(duplicate:2)", "09:40"])

    @patch.object(target, "fetch_bars")
    @patch.object(target, "latest_prior_main_board_daily_dates", return_value={"main_sh": "2026-12-07", "main_sz": "2026-12-07"})
    @patch.object(target, "data_root")
    def test_backfill_retries_once_and_keeps_failed_stock_isolated(self, data_root_mock, prior_dates_mock, fetch_mock):
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            pool_dir = root / "auction_daily"
            pool_dir.mkdir()
            (pool_dir / "2026-12-07_pool.csv").write_text(
                "trade_date,signal_date,board,code,name\n"
                "2026-12-07,2026-12-07,main_sh,600001,样本一\n"
                "2026-12-07,2026-12-07,main_sz,000001,样本二\n",
                encoding="utf-8-sig",
            )
            data_root_mock.return_value = root
            good = [
                {"timestamp": "2026-12-08 09:35:00", "close_time": "09:35", "open": 10.0, "high": 10.2, "low": 9.9, "close": 10.1, "volume": 100},
                {"timestamp": "2026-12-08 09:40:00", "close_time": "09:40", "open": 10.1, "high": 10.3, "low": 10.0, "close": 10.2, "volume": 120},
                {"timestamp": "2026-12-08 09:45:00", "close_time": "09:45", "open": 10.2, "high": 10.4, "low": 10.1, "close": 10.3, "volume": 130},
            ]
            def fetch(stock, trade_date):
                if stock["code"] == "600001":
                    return good
                return []
            fetch_mock.side_effect = fetch
            with patch.object(target.time, "sleep"):
                result = target.run_backfill("2026-12-08", "unit-test")
            self.assertEqual(result["pool_count"], 2)
            self.assertEqual(result["complete_stock_count"], 1)
            self.assertEqual(result["failed_stock_count"], 1)
            self.assertEqual(result["saved_bar_count"], 3)
            self.assertEqual(fetch_mock.call_count, 3)
            self.assertTrue(Path(result["files"]["opening_bars"]).is_file())
            self.assertTrue(Path(result["files"]["failed_codes"]).is_file())


if __name__ == "__main__":
    unittest.main()
