import unittest

import pandas as pd

from ashare.research.replay.r002_three_year_full_market import (
    _flag, _one_word, _metrics, _history_exit, _score,
)


class R002ThreeYearFullMarketTests(unittest.TestCase):
    def test_limit_flag_is_strict_and_unknown_is_not_true(self):
        self.assertIs(_flag("true"), True)
        self.assertIs(_flag("false"), False)
        self.assertIsNone(_flag("unknown"))
        self.assertIsNone(_flag(""))

    def test_one_word_requires_source_limit_flag_and_flat_ohlc(self):
        flat = {"is_limit_up": "true", "open": "11", "high": "11",
                "low": "11", "close": "11"}
        self.assertTrue(_one_word(flat))
        self.assertFalse(_one_word({**flat, "low": "10.9"}))
        self.assertFalse(_one_word({**flat, "is_limit_up": "unknown"}))

    def test_one_word_accepts_pandas_namedtuple_rows(self):
        row = next(pd.DataFrame([{
            "is_limit_up": "true", "open": 11, "high": 11,
            "low": 11, "close": 11,
        }]).itertuples(index=False))
        self.assertTrue(_one_word(row))

    def test_metrics_include_win_and_tail_risk(self):
        result = _metrics([2.0, 1.0, -6.0, -9.0], [-1.0, -2.0, -7.0, -10.0])
        self.assertEqual(result["trade_count"], 4)
        self.assertEqual(result["win_rate"], 0.5)
        self.assertEqual(result["loss_5pct_rate"], 0.5)
        self.assertEqual(result["loss_8pct_rate"], 0.25)
        self.assertEqual(result["avg_mae_pct"], -5.0)

    def test_intraday_ma5_exit_uses_five_prior_closes_and_next_open(self):
        frame = pd.DataFrame({
            "date": ["d0", "d1", "d2", "d3", "d4", "d5", "d6"],
            "open": [10, 10, 10, 10, 10, 10, 9],
            "high": [10, 10, 10, 10, 10, 10, 9.5],
            "low": [9.8, 9.8, 9.8, 9.8, 9.8, 8.8, 8.5],
            "close": [10, 10, 10, 10, 10, 9.0, 8.9],
        })
        result = _history_exit(frame, "d5", 10, "ma5_intraday_low", ["d0", "d1", "d2", "d3", "d4", "d5", "d6"])
        self.assertIsNotNone(result)
        self.assertEqual(result["exit_date"], "d6")
        self.assertEqual(result["exit_price"], 9)
        # Exit is next open, so the next day's low is not counted in MAE.
        self.assertAlmostEqual(result["mae"], -12.0)


    def test_d2_exit_does_not_shift_to_d3_when_d2_bar_is_missing(self):
        frame = pd.DataFrame({
            "date": ["d0", "d1", "d3"],
            "open": [10, 10, 8],
            "high": [10, 11, 9],
            "low": [9, 9, 7],
            "close": [10, 10, 8],
        })
        result = _history_exit(frame, "d1", 10, "d2_open", ["d0", "d1", "d2", "d3"])
        self.assertIsNone(result)

    def test_score_rejects_too_few_trades(self):
        self.assertEqual(_score({"trade_count": 99, "mean_net_return_pct": 10,
                                 "win_rate": 1, "loss_5pct_rate": 0,
                                 "loss_8pct_rate": 0}), -1e9)


if __name__ == "__main__":
    unittest.main()
