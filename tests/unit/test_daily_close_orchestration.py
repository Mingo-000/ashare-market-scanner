import unittest
from unittest.mock import patch

import pandas as pd

from ashare.orchestration.daily_close_task import load_board


class DailyCloseOrchestrationTests(unittest.TestCase):
    def test_stale_board_history_is_returned_for_per_stock_fail_isolation(self):
        universe = pd.DataFrame([{
            "board": "main_sh", "code": "600001", "name": "测试股票"
        }])
        stale = pd.DataFrame([{
            "date": pd.Timestamp("2026-12-07"), "code": "600001",
            "open": 10.0, "high": 10.2, "low": 9.8, "close": 10.1,
            "volume": 1000,
        }])
        with patch(
            "ashare.orchestration.daily_close_task.load_board_universe",
            return_value=universe,
        ), patch(
            "ashare.orchestration.daily_close_task.load_board_daily_bars",
            return_value=stale,
        ) as load_bars:
            loaded_universe, histories = load_board("main_sh", "2026-12-08")
        load_bars.assert_called_once_with("main_sh", end_date="2026-12-08")
        self.assertEqual(len(loaded_universe), 1)
        self.assertIn("600001", histories)
        self.assertEqual(histories["600001"].iloc[-1]["date"].strftime("%Y-%m-%d"), "2026-12-07")

    def test_missing_symbol_does_not_abort_board_history_loading(self):
        universe = pd.DataFrame([
            {"board": "main_sh", "code": "600001", "name": "正常股票"},
            {"board": "main_sh", "code": "600002", "name": "缺失股票"},
        ])
        bars = pd.DataFrame([{
            "date": pd.Timestamp("2026-12-08"), "code": "600001",
            "open": 10.0, "high": 10.2, "low": 9.8, "close": 10.1,
            "volume": 1000,
        }])
        with patch(
            "ashare.orchestration.daily_close_task.load_board_universe",
            return_value=universe,
        ), patch(
            "ashare.orchestration.daily_close_task.load_board_daily_bars",
            return_value=bars,
        ):
            loaded_universe, histories = load_board("main_sh", "2026-12-08")
        self.assertEqual(len(loaded_universe), 2)
        self.assertIn("600001", histories)
        self.assertNotIn("600002", histories)

    def test_accepts_exact_trade_date_and_returns_history_for_charting(self):
        universe = pd.DataFrame([{
            "board": "main_sh", "code": "600001", "name": "测试股票"
        }])
        current = pd.DataFrame([{
            "date": pd.Timestamp("2026-12-08"), "code": "600001",
            "open": 10.0, "high": 10.2, "low": 9.8, "close": 10.1,
            "volume": 1000,
        }])
        with patch(
            "ashare.orchestration.daily_close_task.load_board_universe",
            return_value=universe,
        ), patch(
            "ashare.orchestration.daily_close_task.load_board_daily_bars",
            return_value=current,
        ):
            loaded_universe, histories = load_board("main_sh", "2026-12-08")
        self.assertEqual(len(loaded_universe), 1)
        self.assertIn("600001", histories)
        self.assertEqual(
            histories["600001"].iloc[-1]["date"].strftime("%Y-%m-%d"),
            "2026-12-08",
        )


if __name__ == "__main__":
    unittest.main()
