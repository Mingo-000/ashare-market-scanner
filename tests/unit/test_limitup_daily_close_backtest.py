import unittest

from scripts.research.run_limitup_daily_close_backtest import (
    MODEL_FAMILIES, chronological_split, enrich_daily, evaluate_trade, passes_filter, simulate_portfolio, summarize,
)


class DailyCloseBacktestTests(unittest.TestCase):
    def _rows(self):
        return [
            {"date": f"2026-01-{day:02d}", "open": 10.0, "high": 10.5,
             "low": 9.8, "close": 10.2, "volume": 100 + day,
             "is_limit_up": False, "is_limit_down": False}
            for day in range(1, 24)
        ]

    def test_134_session_split_has_purge_and_matured_test_window(self):
        self.assertEqual(chronological_split(134), (67, 87, 112))

    def test_a_b_c_families_have_distinct_exit_horizons(self):
        self.assertIn("first_limit_up_next_open", MODEL_FAMILIES["A"])
        self.assertIn("fixed_2d", MODEL_FAMILIES["B"])
        self.assertIn("fixed_20d", MODEL_FAMILIES["C"])
        self.assertNotEqual(MODEL_FAMILIES["A"], MODEL_FAMILIES["B"])
        self.assertNotEqual(MODEL_FAMILIES["B"], MODEL_FAMILIES["C"])

    def test_fixed_exit_uses_next_open_and_respects_t_plus_one(self):
        rows = self._rows()
        rows[1]["open"] = 10.0
        rows[2]["open"] = 10.5
        signal = {"signal_date": rows[0]["date"], "_t2_low": 9.0}
        trade = evaluate_trade(signal, rows, 0, "fixed_1d", 31.0)
        self.assertTrue(trade["filled"])
        self.assertEqual(trade["entry_date"], rows[1]["date"])
        self.assertEqual(trade["exit_date"], rows[2]["date"])
        self.assertAlmostEqual(trade["gross_return_pct"], 5.0)
        self.assertAlmostEqual(trade["net_return_pct"], 4.69)

    def test_portfolio_enforces_position_limit_and_cash_allocation(self):
        rows_a = self._rows()
        rows_b = self._rows()
        rows_a[2]["open"] = 10.5
        rows_b[2]["open"] = 9.5
        signal_a = {"signal_date": rows_a[0]["date"], "_signal_index": 0,
                    "code": "600001", "close_position": 0.8, "volume5_ratio": 0.8}
        signal_b = {"signal_date": rows_b[0]["date"], "_signal_index": 0,
                    "code": "600002", "close_position": 0.6, "volume5_ratio": 0.9}
        dates = [row["date"] for row in rows_a]
        result = simulate_portfolio(
            [(signal_a, rows_a), (signal_b, rows_b)],
            exit_policy="fixed_1d", all_dates=dates, test_start=0, test_end=0,
            max_positions=1, max_weight=1.0,
        )
        self.assertEqual(result["executed_trades"], 1)
        self.assertEqual(result["skipped_position_limit"], 1)
        self.assertEqual(result["max_concurrent_positions"], 1)
        self.assertGreater(result["portfolio_net_return_pct"], 0)

    def test_same_day_close_is_a_non_executable_reference_with_t_plus_one(self):
        rows = self._rows()
        rows[0]["close"] = 10.2
        rows[1]["open"] = 10.3
        rows[2]["open"] = 10.5
        trade = evaluate_trade({"signal_date": rows[0]["date"]}, rows, 0,
                               "fixed_1d", entry_mode="same_day_close_proxy")
        self.assertTrue(trade["filled"])
        self.assertFalse(trade["entry_is_executable"])
        self.assertEqual(trade["entry_price"], 10.2)
        self.assertEqual(trade["exit_date"], rows[2]["date"])
        self.assertEqual(trade["holding_sessions"], 1)

    def test_first_limit_up_exit_occurs_at_following_open(self):
        rows = self._rows()
        rows[2].update({"open": 11.0, "high": 11.0, "low": 10.5,
                        "close": 11.0, "is_limit_up": True})
        rows[3].update({"open": 11.2, "high": 11.3, "low": 11.1, "close": 11.2})
        trade = evaluate_trade({"signal_date": rows[0]["date"]}, rows, 0,
                               "first_limit_up_next_open")
        self.assertTrue(trade["filled"])
        self.assertEqual(trade["exit_date"], rows[3]["date"])
        self.assertEqual(trade["exit_reason"], "first_limit_up_next_open")
        self.assertTrue(trade["again_limit_up_hit"])

    def test_one_price_limit_up_next_open_is_not_filled(self):
        rows = self._rows()
        rows[1].update({"open": 11.0, "high": 11.0, "low": 11.0,
                        "close": 11.0, "is_limit_up": True})
        trade = evaluate_trade({"signal_date": rows[0]["date"]}, rows, 0, "fixed_1d")
        self.assertFalse(trade["filled"])
        self.assertEqual(trade["reason"], "NEXT_OPEN_ONE_PRICE_LIMIT_UP")

    def test_close_stop_exits_at_following_session_open(self):
        rows = self._rows()
        rows = enrich_daily({("main_sh", "600000"): rows})[("main_sh", "600000")]
        rows[1]["ma5"] = 10.5
        rows[1]["close"] = 10.0
        rows[2]["open"] = 9.7
        signal = {"signal_date": rows[0]["date"], "_t2_low": 9.0}
        trade = evaluate_trade(signal, rows, 0, "ma5_close_break")
        self.assertTrue(trade["filled"])
        self.assertEqual(trade["exit_date"], rows[2]["date"])
        self.assertEqual(trade["exit_reason"], "ma5_close_break")

    def test_stop_policy_has_common_maximum_holding_period(self):
        rows = self._rows()
        rows = enrich_daily({("main_sh", "600000"): rows})[("main_sh", "600000")]
        for row in rows:
            row["ma5"] = 0.0
            row["ma10"] = 0.0
        trade = evaluate_trade({"signal_date": rows[0]["date"], "_t2_low": 0.0},
                               rows, 0, "ma5_close_break")
        self.assertTrue(trade["filled"])
        self.assertEqual(trade["holding_sessions"], 20)
        self.assertEqual(trade["exit_reason"], "max_hold_20d")

    def test_summary_reports_sample_size_and_costed_win_rate(self):
        summary = summarize([
            {"filled": True, "net_return_pct": 2.0, "mfe_pct": 3.0, "mae_pct": -1.0,
             "holding_sessions": 1, "exit_date": "2026-01-03", "entry_date": "2026-01-02"},
            {"filled": True, "net_return_pct": -1.0, "mfe_pct": 1.0, "mae_pct": -2.0,
             "holding_sessions": 1, "exit_date": "2026-01-04", "entry_date": "2026-01-03"},
        ])
        self.assertEqual(summary["filled"], 2)
        self.assertEqual(summary["win_rate"], 0.5)
        self.assertEqual(summary["mean_net_pct"], 0.5)


if __name__ == "__main__":
    unittest.main()
