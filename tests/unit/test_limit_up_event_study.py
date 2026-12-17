import unittest

import pandas as pd

from ashare.research.replay.limit_up_event_study import _classify_event, _outcomes


class LimitUpEventStudyTests(unittest.TestCase):
    def setUp(self):
        self.calendar = ["2026-06-01", "2026-06-02", "2026-06-03", "2026-06-04"]
        self.bars = {
            "2026-06-01": pd.Series({"open": 10.0, "high": 10.0, "low": 9.5, "close": 10.0, "name": "普通股", "volume": 100}),
            "2026-06-02": pd.Series({"open": 10.0, "high": 11.0, "low": 10.0, "close": 11.0, "name": "普通股", "volume": 200}),
            "2026-06-03": pd.Series({"open": 11.1, "high": 11.8, "low": 10.9, "close": 11.5, "name": "普通股", "volume": 250}),
            "2026-06-04": pd.Series({"open": 11.4, "high": 11.6, "low": 11.0, "close": 11.2, "name": "普通股", "volume": 180}),
        }

    def test_detects_one_word_limit_up(self):
        bars = dict(self.bars)
        bars["2026-06-02"] = pd.Series({"open": 11.0, "high": 11.0, "low": 11.0, "close": 11.0, "name": "普通股", "volume": 200})
        event = _classify_event(pd.DataFrame(), "2026-06-02", self.calendar, bars)
        self.assertEqual(event["event_type"], "ONE_WORD_CLOSE_LIMIT")
        self.assertEqual(event["board_height"], "FIRST_BOARD")

    def test_detects_failed_limit_touch_control(self):
        event = _classify_event(pd.DataFrame(), "2026-06-02", self.calendar, self.bars)
        self.assertEqual(event["event_type"], "TOUCHED_BUT_FAILED_CLOSE")
        self.assertEqual(event["closed_limit_up_d"], 0)

    def test_d2_outcomes_use_market_calendar_and_d2_primary(self):
        event = {"d_close": 11.0}
        history = pd.DataFrame([
            {"date": day, **bar.to_dict()} for day, bar in self.bars.items()
        ])
        result = _outcomes(history, "2026-06-02", self.calendar, event)
        self.assertEqual(result["d1_date"], "2026-06-03")
        self.assertEqual(result["d2_date"], "2026-06-04")
        self.assertEqual(result["d2_status"], "BAR_AVAILABLE")
        self.assertIsNotNone(result["d2_close_return_from_entry_pct"])
        self.assertIn("d3_date", result)  # D+3 is not a primary label and is not emitted.


if __name__ == "__main__":
    unittest.main()
