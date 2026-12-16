import unittest

from ashare.research.optimization.ab_template_similarity import (
    A_KEYS, B_KEYS, _case_matches, _label_forward, extract_signal_features, fit_scales,
    matched_control_report, similarity_score,
)
from ashare.research.optimization.ab_portfolio import _locked, _simulate_one
from ashare.research.replay.execution import ExecutionModel


class ABTemplateSimilarityTests(unittest.TestCase):
    def setUp(self):
        self.history = []
        for i in range(20):
            close = 10.0 - i * 0.03
            self.history.append({
                "date": f"2026-06-{i + 1:02d}", "open": close + 0.02,
                "high": close + 0.08, "low": close - 0.08, "close": close,
                "volume": 1000.0 - i * 15.0, "amount": 100000.0 - i * 1000.0,
            })
        self.signal = {
            "date": "2026-07-01", "open": 9.35, "high": 9.65,
            "low": 9.20, "close": 9.60, "volume": 1400.0,
            "amount": 140000.0, "name": "模板测试",
        }

    def test_feature_vector_uses_only_prior_rows_and_signal_bar(self):
        a = extract_signal_features(self.history, self.signal, board="main_sh", code="600000")
        changed_future = dict(self.signal)
        changed_future["close"] = 9.60
        b = extract_signal_features(self.history, changed_future, board="main_sh", code="600000")
        self.assertEqual(a, b)
        self.assertEqual(a["date"], "2026-07-01")
        self.assertGreater(a["signal_volume_vs_prev"], 1.0)
        self.assertGreater(a["close_position"], 0.0)
        self.assertIn("signal_low_vs_prior10_low_pct", a)

    def test_previous_day_volume_shrink_excludes_previous_day_from_reference(self):
        history = [dict(row) for row in self.history]
        for row in history[-6:-1]:
            row["volume"] = 100.0
        history[-1]["volume"] = 10.0
        feature = extract_signal_features(history, self.signal, board="main_sh", code="600000")
        self.assertAlmostEqual(feature["prev_volume_vs_prior5"], 0.1)
    def test_similarity_is_one_for_anchor_and_bounded(self):
        row = extract_signal_features(self.history, self.signal, board="main_sh", code="600000")
        scales_a = fit_scales([row, row], A_KEYS)
        score, details = similarity_score(row, row, A_KEYS, scales_a, {k: 1.0 for k in A_KEYS})
        self.assertAlmostEqual(score, 1.0)
        self.assertEqual(len(details), len(A_KEYS))

    def test_forward_labels_never_cross_the_assigned_split_boundary(self):
        dates = ["2026-09-01", "2026-09-02", "2026-09-03", "2026-09-04"]
        row = {"date": dates[0], "board": "main_sh", "close": 10.0}
        by_day = {
            dates[1]: {"open": 10.0, "high": 10.2, "low": 9.9, "close": 10.1},
            dates[2]: {"open": 10.1, "high": 10.4, "low": 10.0, "close": 10.3},
            dates[3]: {"open": 10.3, "high": 10.5, "low": 10.2, "close": 10.4},
        }
        blocked = _label_forward(row, by_day, dates, {d: i for i, d in enumerate(dates)},
                                 model=ExecutionModel(), split_end_index=1)
        allowed = _label_forward(row, by_day, dates, {d: i for i, d in enumerate(dates)},
                                 model=ExecutionModel(), split_end_index=2)
        self.assertIsNone(blocked["net_1d_pct"])
        self.assertIsNotNone(allowed["net_1d_pct"])
    def test_case_matching_does_not_invent_year(self):
        rows = [
            {"name": "深科达", "date": "2026-07-08", "code": "688328"},
            {"name": "鼎阳科技", "date": "2026-09-16", "code": "688112"},
            {"name": "鼎阳科技", "date": "2026-11-23", "code": "688112"},
        ]
        result = _case_matches(rows)
        self.assertEqual([x["status"] for x in result], ["RESOLVED", "RESOLVED", "RESOLVED"])
        self.assertEqual(result[0]["match"]["date"], "2026-07-08")
        self.assertEqual(result[2]["role"], "holdout_case_B")

    def test_case_matching_flags_ambiguous_multiple_years(self):
        rows = [
            {"name": "深科达", "date": "2025-07-08"},
            {"name": "深科达", "date": "2026-07-08"},
        ]
        result = _case_matches(rows)
        self.assertEqual(result[0]["status"], "AMBIGUOUS")
        self.assertIsNone(result[0]["match"])

    def test_matched_control_is_same_day_board_and_liquidity_bucket(self):
        rows = [
            {"date": "2026-09-01", "board": "main_sh", "code": "a",
             "similarity_A": 0.9, "liquidity_bucket": 2, "avg_amount_20": 100,
             "net_1d_pct": 2.0},
            {"date": "2026-09-01", "board": "main_sh", "code": "b",
             "similarity_A": 0.2, "liquidity_bucket": 2, "avg_amount_20": 105,
             "net_1d_pct": -1.0},
            {"date": "2026-09-02", "board": "main_sh", "code": "c",
             "similarity_A": 0.95, "liquidity_bucket": 1, "avg_amount_20": 200,
             "net_1d_pct": 3.0},
            {"date": "2026-09-02", "board": "main_sh", "code": "d",
             "similarity_A": 0.1, "liquidity_bucket": 1, "avg_amount_20": 190,
             "net_1d_pct": 1.0},
        ]
        report = matched_control_report(rows, "A", 0.8, 1, seed=3)
        self.assertEqual(report["matched_pairs"], 2)
        self.assertAlmostEqual(report["paired_mean_difference_pct"], 2.5)
        self.assertEqual(report["paired_difference_95ci"]["method"], "signal_date_cluster_bootstrap")
        self.assertEqual(report["paired_difference_95ci"]["clusters"], 2)


class ABPortfolioSimulationTests(unittest.TestCase):
    def test_one_price_lock_with_unknown_previous_close_fails_closed(self):
        row = {"open": 10.0, "high": 10.0, "low": 10.0, "close": 10.0}
        self.assertTrue(_locked(row, "main_sh", "BUY", previous_close=None))
        self.assertTrue(_locked(row, "main_sh", "SELL", previous_close=None))
    def test_account_nav_is_marked_to_market_with_cash_and_positions(self):
        dates = ["2026-09-01", "2026-09-02", "2026-09-03"]
        board_rows = {
            "main_sh": {
                "600000": {
                    "2026-09-02": {"open": 10.0, "high": 10.3, "low": 9.9,
                                   "close": 10.1, "volume": 10000, "amount": 100000,
                                   "name": "测试"},
                    "2026-09-03": {"open": 10.5, "high": 11.2, "low": 10.4,
                                   "close": 11.0, "volume": 10000, "amount": 110000,
                                   "name": "测试"},
                }
            }
        }
        events = [
            {"date": dates[0], "split": "validation", "board": "main_sh",
             "code": "600000", "name": "测试", "close": 10.0,
             "avg_amount_20": 100000, "similarity_A": 0.95},
            {"date": dates[2], "split": "validation", "board": "main_sh",
             "code": "600001", "name": "边界样本", "close": 10.0,
             "avg_amount_20": 100000, "similarity_A": 0.1},
        ]
        result = _simulate_one(
            events, board_rows, dates, family="A", threshold=0.8,
            holding_days=1, max_positions=1, slippage_bps=10,
            initial_capital=100000,
        )
        self.assertEqual(result["scope"], "account_level_daily_mark_to_market_research_simulation")
        self.assertEqual(result["closed_trades"], 1)
        self.assertGreater(result["final_nav"], result["initial_capital"])
        self.assertLessEqual(result["account_max_drawdown_pct"], 0.0)
        self.assertEqual(result["max_concurrent_positions"], 1)
        self.assertEqual(len([x for x in result["trades"] if x["side"] == "BUY"]), 1)
        self.assertEqual(len([x for x in result["trades"] if x["side"] == "SELL"]), 1)


if __name__ == "__main__":
    unittest.main()
