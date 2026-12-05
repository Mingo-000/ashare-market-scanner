import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from ashare.orchestration.auction_task import run_auction_analysis


class AuctionScannerTests(unittest.TestCase):
    def test_joins_collector_pool_analysis_and_strategy_without_sending(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "data"
            out = Path(temp) / "results"
            auction = root / "auction_daily"
            auction.mkdir(parents=True)
            (root / "boards" / "main_sh" / "daily").mkdir(parents=True)
            pd.DataFrame([{
                "trade_date": "2026-12-03",
                "signal_date": "2026-12-02",
                "board": "main_sh",
                "code": "600001",
                "full_code": "sh.600001",
                "name": "测试股票",
                "previous_close": 10.0,
                "previous_volume_shares": 100000,
            }]).to_csv(auction / "2026-12-03_pool.csv", index=False, encoding="utf-8-sig")
            pd.DataFrame([{
                "trade_date": "2026-12-03",
                "signal_date": "2026-12-02",
                "board": "main_sh",
                "code": "600001",
                "name": "测试股票",
                "row_status": "COMPLETE",
                "record_type": "auction_final_result_source_0926",
                "source_timestamp": "2026-12-03 09:26:00",
                "business_signal_time": "09:25",
                "auction_price": 10.2,
                "auction_change_pct": 2.0,
                "auction_volume_to_prevday_pct": 5.0,
            }]).to_csv(auction / "2026-12-03_final.csv", index=False, encoding="utf-8-sig")
            pd.DataFrame([{
                "date": "2026-12-02", "code": "sh.600001",
                "open": 9.0, "high": 10.0, "low": 8.9,
                "close": 10.0, "volume": 100000,
            }]).to_csv(root / "boards" / "main_sh" / "daily" / "2026-12-02.csv",
                       index=False, encoding="utf-8-sig")
            with patch("ashare.orchestration.auction_task.data_root", return_value=root), patch(
                "ashare.orchestration.auction_task.results_root", return_value=out
            ), patch(
                "ashare.orchestration.auction_task.evaluate_daily_close",
                return_value=({"pattern_A": True, "pattern_B": False}, "candidate"),
            ):
                report = run_auction_analysis("2026-12-03")
            self.assertEqual(report["prior_pool_count"], 1)
            self.assertEqual(report["standardized_result_count"], 1)
            self.assertEqual(report["ab_pattern_candidate_count"], 1)
            self.assertEqual(report["recommendation_count"], 0)
            self.assertEqual(report["notification_status"], "NOT_SENT_TASK1_PAUSED")
            self.assertTrue(Path(report["full_pool_csv"]).is_file())


if __name__ == "__main__":
    unittest.main()
