import unittest
import pandas as pd

from ashare.research.replay.r002_volume_ma_strategy import (
    _eligible, _metrics, _exit_signal,
)


class R002VolumeStrategyTests(unittest.TestCase):
    def test_one_word_yesterday_uses_relaxed_volume_cap(self):
        base = {
            "d_volume_vs_yday": 1.4, "d_volume_vs_prev5_max": 0.6,
            "yday_one_word": 1, "open_gap_pct": 2.0,
            "entry_locked_uncertain": False,
        }
        params = {
            "one_word_yday_max": 1.5, "non_one_word_yday_max": 0.9,
            "max5_volume_max": 0.65, "open_gap_max": 3.0,
        }
        self.assertTrue(_eligible(base, params))
        base["yday_one_word"] = 0
        self.assertFalse(_eligible(base, params))

    def test_recent_max_volume_cap_blocks_false_shrink(self):
        row = {
            "d_volume_vs_yday": 0.7, "d_volume_vs_prev5_max": 0.9,
            "yday_one_word": 0, "open_gap_pct": 1.0,
            "entry_locked_uncertain": False,
        }
        params = {
            "one_word_yday_max": 1.5, "non_one_word_yday_max": 0.9,
            "max5_volume_max": 0.8, "open_gap_max": 3.0,
        }
        self.assertFalse(_eligible(row, params))

    def test_exit_signal_uses_next_session_open(self):
        frame = pd.DataFrame({
            "date": [f"2026-01-{i:02d}" for i in range(1, 9)],
            "open": [10, 10, 10, 10, 10, 9, 8.8, 8.7],
            "high": [10.2, 10.2, 10.2, 10.2, 10.2, 9.2, 9.0, 8.9],
            "low": [9.8, 9.8, 9.8, 9.8, 9.8, 8.8, 8.6, 8.5],
            "close": [10, 10, 10, 10, 10, 9, 8.8, 8.7],
        })
        idx, price, kind = _exit_signal(frame, 0, "ma5_close")
        self.assertEqual(idx, 6)
        self.assertEqual(price, 8.8)
        self.assertEqual(kind, "SIGNAL_NEXT_OPEN")

    def test_metrics_report_cost_adjusted_returns(self):
        metrics = _metrics([{"net_return_pct": 1.0, "mae_pct": -2.0, "holding_bars": 3}])
        self.assertEqual(metrics["mean_net_return_pct"], 1.0)
        self.assertEqual(metrics["trade_count"], 1)


if __name__ == "__main__":
    unittest.main()
