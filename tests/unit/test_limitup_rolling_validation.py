import unittest

from scripts.research.run_limitup_rolling_validation import (
    build_rolling_folds,
    deduplicate_trades,
)


class RollingValidationTests(unittest.TestCase):
    def test_134_sessions_create_four_non_overlapping_purged_folds(self):
        folds = build_rolling_folds(134)
        self.assertEqual(len(folds), 4)
        for fold in folds:
            self.assertEqual(fold["test_start_index"] - fold["train_end_exclusive"], 20)
            self.assertLess(fold["test_end_index"], folds[-1]["maturity_end_index"] + 1)
        for left, right in zip(folds, folds[1:]):
            self.assertLess(left["test_end_index"], right["test_start_index"])
            self.assertEqual(right["train_end_exclusive"], right["test_start_index"] - 20)

    def test_all_test_labels_have_maturity_bars(self):
        session_count = 134
        folds = build_rolling_folds(session_count)
        for fold in folds:
            self.assertLess(fold["maturity_end_index"], session_count)

    def test_insufficient_history_does_not_create_invalid_fold(self):
        folds = build_rolling_folds(60)
        self.assertTrue(all(x["maturity_end_index"] < 60 for x in folds))
        self.assertTrue(all(x["train_end_exclusive"] >= 25 for x in folds))

    def test_deduplicate_uses_ex_ante_rank_and_one_stock_entry(self):
        trades = [
            {"code": "600001", "entry_date": "2026-10-01", "close_position": 0.60,
             "volume5_ratio": 0.5, "signal_date": "2026-09-30", "net_return_pct": 2.0},
            {"code": "600001", "entry_date": "2026-10-01", "close_position": 0.80,
             "volume5_ratio": 0.8, "signal_date": "2026-09-30", "net_return_pct": -1.0},
            {"code": "600002", "entry_date": "2026-10-01", "close_position": 0.70,
             "volume5_ratio": 0.7, "signal_date": "2026-09-30", "net_return_pct": 1.0},
        ]
        result = deduplicate_trades(trades)
        self.assertEqual(len(result), 2)
        chosen = next(x for x in result if x["code"] == "600001")
        self.assertEqual(chosen["close_position"], 0.80)


if __name__ == "__main__":
    unittest.main()
