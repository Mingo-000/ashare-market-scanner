import unittest

from ashare.analysis.contracts import DataVersion, HistoricalReplayInput
from ashare.analysis.daily_replay import analyze_daily_replay
from ashare.strategies.daily_replay import evaluate_daily_replay


class DailyReplayContractTests(unittest.TestCase):
    def make_rows(self):
        rows = []
        for i, close, volume in zip(range(1, 6), [10, 9.9, 9.8, 9.7, 9.6], [1000, 1000, 1000, 700, 700]):
            rows.append({
                "date": f"2026-12-0{i}", "open": close, "high": close + .2,
                "low": close - .2, "close": close, "volume": volume,
            })
        rows.append({
            "date": "2026-12-06", "open": 9.7, "high": 10.0,
            "low": 9.5, "close": 9.9, "volume": 840,
        })
        return rows

    def request(self, rows):
        return HistoricalReplayInput(
            version=DataVersion("2026-12-06", "15:00", "daily", "replay fixture", "AVAILABLE"),
            board="main_sh", decision_date="2026-12-06",
            daily_history_visible_at_decision=rows,
        )

    def test_features_and_strategy_are_separate(self):
        features, status = analyze_daily_replay(self.request(self.make_rows()))
        self.assertEqual(status, "features_ready")
        result = evaluate_daily_replay(features)
        self.assertIsNotNone(result)
        self.assertTrue(result["A"])
        self.assertTrue(result["B"])

    def test_future_rows_are_not_used_as_signal_rows(self):
        rows = self.make_rows() + [{
            "date": "2026-12-07", "open": 9.9, "high": 20,
            "low": 1, "close": 19, "volume": 100000,
        }]
        features, status = analyze_daily_replay(self.request(rows))
        self.assertEqual(status, "features_ready")
        self.assertEqual(features["decision_date"], "2026-12-06")
        self.assertEqual(features["close"], 9.9)

    def test_missing_decision_date_bar_is_rejected(self):
        rows = self.make_rows()[:-1]
        features, status = analyze_daily_replay(self.request(rows))
        self.assertIsNone(features)
        self.assertEqual(status, "missing_decision_date_bar")


if __name__ == "__main__":
    unittest.main()
