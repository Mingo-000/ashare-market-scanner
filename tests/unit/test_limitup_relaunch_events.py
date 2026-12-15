import unittest
from datetime import date, timedelta

from ashare.research.events.limitup_relaunch import (
    _limit_price,
    build_limitup_relaunch_events,
)


def make_rows(board="main_sh", code="sh.600001", name="测试股份", count=32):
    start = date(2026, 1, 5)
    rows = []
    for i in range(count):
        day = (start + timedelta(days=i)).isoformat()
        rows.append({
            "date": day, "board": board, "code": code, "name": name,
            "open": "10", "high": "10.1", "low": "9.9", "close": "10",
            "volume": "1000", "amount": "10000", "tradestatus": "1",
        })
    return rows


class LimitupRelaunchEventTests(unittest.TestCase):
    def test_limit_price_uses_half_up_cent_rounding(self):
        self.assertEqual(_limit_price(10.05, False), 11.06)
        self.assertEqual(_limit_price(10.00, True), 10.50)

    def test_builds_t0_t1_t2_event_and_separates_forward_labels(self):
        rows = make_rows(count=35)
        rows[5].update({"open": "10.8", "high": "11.0", "low": "10.8", "close": "11.0"})
        rows[6].update({"open": "11.8", "high": "12.1", "low": "11.8", "close": "12.1"})
        rows[7].update({"open": "12.0", "high": "12.0", "low": "11.6", "close": "11.8"})
        rows[7]["volume"] = "1000"
        rows[8].update({"open": "11.8", "high": "12.1", "low": "11.7", "close": "11.9"})
        rows[8]["volume"] = "500"
        rows[8]["amount"] = "5000"
        rows[9].update({"open": "12.0", "high": "12.3", "low": "11.9", "close": "12.2"})
        result = build_limitup_relaunch_events(rows)
        self.assertEqual(result["event_count"], 1)
        event = result["events"][0]
        self.assertEqual(event["consecutive_limit_up_count"], 2)
        self.assertEqual(event["t0_date"], rows[6]["date"])
        self.assertEqual(event["t1_date"], rows[7]["date"])
        self.assertEqual(event["t2_date"], rows[8]["date"])
        self.assertAlmostEqual(event["t2_t1_volume_ratio"], 0.5)
        self.assertEqual(event["first_range_breakout_date"], rows[9]["date"])
        self.assertTrue(event["future_20d_mature"])
        self.assertFalse(result["source_mutated"])

    def test_stocks_use_five_percent_limit(self):
        rows = make_rows(name="ST测试股份", count=18)
        rows[5].update({"open": "10.4", "high": "10.5", "low": "10.4", "close": "10.5"})
        rows[6].update({"open": "10.9", "high": "11.03", "low": "10.9", "close": "11.03"})
        result = build_limitup_relaunch_events(rows)
        self.assertEqual(result["event_count"], 1)
        self.assertEqual(result["events"][0]["consecutive_limit_up_count"], 2)

    def test_sentinel_rows_are_excluded_and_calendar_gap_is_recorded(self):
        rows = make_rows(count=18)
        rows[5].update({"open": "10.8", "high": "11", "low": "10.8", "close": "11"})
        rows[6].update({"open": "11.8", "high": "12.1", "low": "11.8", "close": "12.1"})
        sentinel = {
            "date": rows[7]["date"], "board": "main_sh", "code": "sh.600001",
            "name": "测试股份", "open": "-1", "high": "-1", "low": "-1",
            "close": "-1", "volume": "-1", "amount": "-1", "tradestatus": "-1",
        }
        rows[7] = sentinel
        rows[8].update({"open": "12", "high": "12", "low": "11.5", "close": "11.8"})
        result = build_limitup_relaunch_events(rows)
        self.assertEqual(result["event_count"], 1)
        event = result["events"][0]
        self.assertEqual(event["t1_date"], rows[8]["date"])
        self.assertEqual(event["t1_gap_calendar_sessions"], 1)
        self.assertGreater(result["exclusions"]["PRELISTING_OR_SENTINEL"], 0)

    def test_overlapping_event_window_suppresses_second_setup(self):
        rows = make_rows(count=30)
        rows[5].update({"open": "10.8", "high": "11", "low": "10.8", "close": "11"})
        rows[6].update({"open": "11.8", "high": "12.1", "low": "11.8", "close": "12.1"})
        rows[7].update({"open": "12", "high": "12", "low": "11.6", "close": "11.8"})
        rows[8].update({"open": "11.8", "high": "12.1", "low": "11.7", "close": "11.9"})
        rows[9].update({"open": "11.8", "high": "12.0", "low": "11.8", "close": "11.9"})
        rows[10].update({"open": "12.8", "high": "13.09", "low": "12.8", "close": "13.09"})
        rows[11].update({"open": "14.3", "high": "14.4", "low": "14.3", "close": "14.4"})
        rows[12].update({"open": "14.2", "high": "14.2", "low": "13.9", "close": "14.0"})
        result = build_limitup_relaunch_events(rows)
        self.assertEqual(result["event_count"], 1)
        self.assertGreater(result["exclusions"].get("overlapping_event_suppressed", 0), 0)


if __name__ == "__main__":
    unittest.main()
