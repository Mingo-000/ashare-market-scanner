import unittest

from ashare.research.optimization.daily_v3 import (
    BOARDS, build_events, select_common_sessions, split_signal_dates,
)
from ashare.research.replay.daily_v2 import select_common_dates


class OptimizerABIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.dates = [f"2026-11-{day:02d}" for day in range(1, 8)]
        self.prior_rows = [
            {"date": self.dates[i], "open": op, "high": hi, "low": lo,
             "close": close, "volume": volume}
            for i, (op, hi, lo, close, volume) in enumerate([
                (10.0, 10.2, 9.8, 10.0, 100.0),
                (9.8, 10.0, 9.6, 9.8, 100.0),
                (9.7, 9.9, 9.5, 9.7, 100.0),
                (9.6, 9.8, 9.4, 9.6, 80.0),
                (9.5, 9.7, 9.3, 9.5, 80.0),
            ])
        ]
        self.signal = {
            "date": self.dates[5], "name": "测试股份",
            "open": 9.6, "high": 10.0, "low": 9.2,
            "close": 9.8, "volume": 100.0,
        }
        self.nextday = {
            "date": self.dates[6], "name": "ST测试股份",
            "open": 9.9, "high": 10.1, "low": 9.8,
            "close": 10.0, "volume": 110.0,
        }
        self.board_data = {board: {} for board in BOARDS}
        self.board_data["main_sh"] = {
            "sh.600001": {
                row["date"]: row for row in self.prior_rows + [self.signal, self.nextday]
            }
        }
        board_context = {
            "breadth": 50.0, "median_return": 0.2, "mean_return": 0.3,
            "volume_ratio": 1.1, "amount_change": 2.0, "trend5": 0.1,
        }
        daily_context = {
            "boards": {board: dict(board_context) for board in BOARDS},
            "market_breadth": 50.0, "market_median_return": 0.2,
            "market_mean_return": 0.3, "market_volume_ratio": 1.1,
        }
        self.contexts = {
            self.dates[5]: daily_context,
            self.dates[6]: daily_context,
        }

    def test_build_events_uses_shared_ab_rules_and_preserves_event_contract(self):
        events = build_events(self.board_data, self.dates, self.contexts)
        self.assertEqual(len(events), 1)
        event = events[0]
        self.assertIsNotNone(event["_strategy_features"])
        self.assertTrue(event["pattern_A"])
        self.assertTrue(event["pattern_B"])
        self.assertAlmostEqual(event["prior5_range_pct"], 0.9 / 9.72 * 100)
        self.assertAlmostEqual(event["volume_ratio"], 1.25)
        self.assertAlmostEqual(event["prev_volume_shrink"], 80.0 / (280.0 / 3.0))
        self.assertAlmostEqual(event["ma5_deviation_pct"], (9.8 / 9.68 - 1.0) * 100.0)
        self.assertAlmostEqual(event["upper_shadow"], 0.25)
        self.assertAlmostEqual(event["close_position"], 0.75)
        self.assertAlmostEqual(event["day_return_pct"], (9.8 / 9.5 - 1.0) * 100.0)
        self.assertEqual(event["path"], "same_day_close")
        self.assertEqual(event["entry_price"], 9.8)
        self.assertFalse(event["limit_up_close"])
        self.assertIn("net_1d_pct", event)
        self.assertIn("next_buy_eligible", event)

    def test_build_events_preserves_zero_volume_prior_three_fallback(self):
        # The prior-three window includes a zero, but its average remains positive.
        # The shared helper rejects zero; the caller must retain legacy arithmetic.
        self.prior_rows[1]["volume"] = 0.0
        events = build_events(self.board_data, self.dates, self.contexts)
        self.assertEqual(len(events), 1)
        self.assertAlmostEqual(
            events[0]["prev_volume_shrink"],
            80.0 / ((0.0 + 100.0 + 80.0) / 3.0),
        )

    def test_build_events_keeps_non_pattern_events_for_later_config_filtering(self):
        # No volume contraction: neither A nor B, but event construction still
        # records the eligible non-limit-up signal for selected_by_day to filter.
        for row in self.prior_rows[-2:]:
            row["volume"] = 100.0
        events = build_events(self.board_data, self.dates, self.contexts)
        self.assertEqual(len(events), 1)
        self.assertFalse(events[0]["pattern_A"])
        self.assertFalse(events[0]["pattern_B"])


# Included in the canonical cloud validation command via this research integration module.
from tests.unit.test_research_foundation import ResearchFoundationTests


class ResearchWalkForwardOrderTests(unittest.TestCase):
    def test_walk_forward_rejects_unsorted_dates(self):
        from ashare.research.evaluation.robustness import walk_forward_windows
        with self.assertRaises(ValueError):
            walk_forward_windows(["d02","d01","d03"],train_size=1,validation_size=1,test_size=1)


class OptimizerWindowTests(unittest.TestCase):
    def test_daily_v2_replay_window_uses_latest_120_dates(self):
        dates = [f"session-{i:03d}" for i in range(130)]
        selected = select_common_dates(dates)
        self.assertEqual(len(selected), 120)
        self.assertEqual(selected[0], "session-010")
        self.assertEqual(selected[-1], "session-129")

    def test_daily_v2_replay_rejects_insufficient_coverage(self):
        with self.assertRaisesRegex(RuntimeError, "Need 120 common trading-date files"):
            select_common_dates([f"session-{i:03d}" for i in range(119)])

    def test_select_common_sessions_uses_latest_120_dates(self):
        dates = [f"session-{i:03d}" for i in range(130)]
        selected = select_common_sessions(dates)
        self.assertEqual(len(selected), 120)
        self.assertEqual(selected[0], "session-010")
        self.assertEqual(selected[-1], "session-129")

    def test_select_common_sessions_rejects_insufficient_coverage(self):
        with self.assertRaisesRegex(RuntimeError, "Need 120 common trading dates"):
            select_common_sessions([f"session-{i:03d}" for i in range(119)])

    def test_split_reserves_last_20_signal_sessions_for_oos(self):
        signal_dates = [f"signal-{i:03d}" for i in range(115)]
        split = split_signal_dates(signal_dates)
        self.assertEqual(split, 95)
        self.assertEqual(signal_dates[split:], [f"signal-{i:03d}" for i in range(95, 115)])

    def test_split_rejects_insufficient_training_window(self):
        with self.assertRaisesRegex(RuntimeError, "at least 35 training signal dates"):
            split_signal_dates([f"signal-{i:03d}" for i in range(54)])


if __name__ == "__main__":
    unittest.main()
