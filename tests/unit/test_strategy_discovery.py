import unittest
import numpy as np

from ashare.research.optimization.strategy_discovery import (
    HORIZONS, candidate_pool, metrics, signal_mask, _net_returns, objective,
)


class StrategyDiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.data = {
            "date": np.asarray(["2026-01-%02d" % i for i in range(1, 7)], dtype=object),
            "bull": np.asarray([True] * 6),
            "close_pos": np.asarray([0.9] * 6),
            "body_pct": np.asarray([1.2] * 6),
            "volume_to_ma5": np.asarray([1.5] * 6),
            "volume_to_ma10": np.asarray([1.3] * 6),
            "volume_to_prev": np.asarray([1.5] * 6),
            "prior_volume_to_prev5": np.asarray([0.8] * 6),
            "recent3_volume_to_prev3": np.asarray([0.7] * 6),
            "open_to_close_pct": np.asarray([1.0] * 6),
            "intraday_rebound_pct": np.asarray([4.0] * 6),
            "low_vs_prev_low_pct": np.asarray([0.5] * 6),
            "low_vs_prior3_low_pct": np.asarray([0.5] * 6),
            "close_vs_prior5_low_pct": np.asarray([3.0] * 6),
            "volatility10_pct": np.asarray([2.0] * 6),
            "gap_pct": np.asarray([0.5] * 6),
            "ma5_gt_ma10": np.asarray([True] * 6),
            "ma10_gt_ma20": np.asarray([True] * 6),
            "ma20_dev_pct": np.asarray([2.0] * 6),
            "return_1d_pct": np.asarray([1.0] * 6),
            "return_3d_pct": np.asarray([1.0] * 6),
            "return_5d_pct": np.asarray([3.0] * 6),
            "return_10d_pct": np.asarray([8.0] * 6),
            "return_20d_pct": np.asarray([12.0] * 6),
            "breakout10_pct": np.asarray([1.5] * 6),
            "breakout20_pct": np.asarray([1.0] * 6),
            "rebound_from_low10_pct": np.asarray([4.0] * 6),
            "rebound_from_low20_pct": np.asarray([5.0] * 6),
            "forward": {h: np.asarray([1.0, -0.5, 2.0, 1.5, -1.0, 2.5]) for h in HORIZONS},
        }

    def test_candidate_pool_is_deterministic_and_spans_families_and_horizons(self):
        first = candidate_pool(300, 17)
        second = candidate_pool(300, 17)
        self.assertEqual(first, second)
        self.assertEqual(len(first), 300)
        self.assertGreaterEqual(len({x["family"] for x in first}), 4)
        self.assertGreaterEqual(len({x["holding_days"] for x in first}), 4)

    def test_breakout_mask_uses_only_defined_point_in_time_fields(self):
        cfg = {
            "family": "breakout", "holding_days": 3, "breakout_window": 10, "close_pos_min": 0.7,
            "body_min_pct": 0.5, "volume_min": 1.0, "volume_max": 2.0,
            "volatility_max": 4.0, "gap_max": 4.0, "breakout_min": 1.0,
        }
        mask = signal_mask(self.data, cfg)
        self.assertTrue(mask.all())

    def test_volume_dryup_reclaim_uses_previous_day_volume_and_recovery(self):
        cfg = {
            "family": "volume_dryup_reclaim", "holding_days": 3, "close_pos_min": 0.7,
            "body_min_pct": 0.5, "volume_min": 1.0, "volume_max": 2.0,
            "volatility_max": 4.0, "gap_max": 4.0, "ret5_min": 5,
            "prev_volume_max": 0.9, "recent_shrink_max": 0.9,
            "prev_volume_min": 1.2, "reclaim_min": 3,
        }
        # The dry-up/reclaim family requires a five-session pullback; the
        # shared fixture's default +3% return is intentionally unsuitable.
        self.data["return_5d_pct"] = np.asarray([-6.0] * 6)
        self.assertTrue(signal_mask(self.data, cfg).all())

    def test_support_reclaim_allows_undercut_of_previous_low(self):
        cfg = {
            "family": "support_reclaim", "holding_days": 3, "close_pos_min": 0.7,
            "body_min_pct": 0.5, "volume_min": 1.0, "volume_max": 2.0,
            "volatility_max": 4.0, "gap_max": 4.0, "support_break_max": -1,
            "close_support_min": 1, "prev_volume_min": 1.2, "reclaim_min": 3,
        }
        self.assertTrue(signal_mask(self.data, cfg).all())

    def test_net_returns_apply_round_trip_costs(self):
        gross = np.asarray([1.0, -1.0])
        net = _net_returns(gross)
        self.assertLess(net[0], gross[0])
        self.assertLess(net[1], gross[1])

    def test_objective_requires_positive_median_and_majority_win_rate(self):
        metrics_ok = {
            "signals": 60, "trade_days": 20, "mean_net_pct": 0.8,
            "median_net_pct": 0.3, "win_rate_pct": 55.0,
            "profit_factor": 1.3, "event_drawdown_pct": -25.0,
        }
        self.assertGreater(objective(metrics_ok), -900)
        bad_median = dict(metrics_ok, median_net_pct=-0.1)
        self.assertEqual(objective(bad_median), -999.0)
        bad_win_rate = dict(metrics_ok, win_rate_pct=49.9)
        self.assertEqual(objective(bad_win_rate), -999.0)

    def test_metrics_reports_event_drawdown_and_trade_days(self):
        result = metrics(self.data, np.ones(6, dtype=bool), 5)
        self.assertEqual(result["signals"], 6)
        self.assertEqual(result["trade_days"], 6)
        self.assertIn("event_drawdown_pct", result)
        self.assertGreater(result["profit_factor"], 0)


if __name__ == "__main__":
    unittest.main()
