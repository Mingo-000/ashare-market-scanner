import unittest
from datetime import datetime
from unittest.mock import Mock, patch

from ashare.collectors.afternoon_1440 import (
    fetch,
    fetch_daily_chart_history,
    parse_time,
)


class Afternoon1440CollectorTests(unittest.TestCase):
    def setUp(self):
        self.stock = {
            "code": "600001",
            "sec_code": "sh.600001",
            "board": "main_sh",
            "name": "测试股份",
        }

    def test_parse_time_supports_legacy_formats(self):
        self.assertEqual(parse_time("202612041440"), datetime(2026, 12, 4, 14, 40))
        self.assertEqual(
            parse_time("2026-12-04 14:40:00"),
            datetime(2026, 12, 4, 14, 40),
        )

    @patch("ashare.collectors.afternoon_1440.requests.get")
    def test_fetch_normalizes_rows_and_counts_bad_rows(self, get):
        response = Mock()
        response.json.return_value = {
            "data": {
                "sh600001": {
                    "m5": [
                        ["202612041440", "10", "10.2", "10.3", "9.9", "12"],
                        ["202612041435", "9.9", "10", "10.1", "9.8", "8"],
                        ["bad-row"],
                    ]
                }
            }
        }
        get.return_value = response
        stock, bars, stats = fetch(self.stock, "2026-12-04")
        self.assertIs(stock, self.stock)
        self.assertEqual([bar["dt"].strftime("%H:%M") for bar in bars], ["14:35", "14:40"])
        self.assertEqual(bars[0]["open"], 9.9)
        self.assertEqual(stats, {"raw": 3, "parsed": 2, "bad": 1})
        self.assertEqual(get.call_args.kwargs["params"]["param"], "sh600001,m5,,,640")

    @patch("ashare.collectors.afternoon_1440.requests.get")
    def test_daily_chart_history_keeps_three_month_window_and_excludes_future(self, get):
        rows = []
        for day in range(1, 32):
            date = datetime(2026, 10, day).strftime("%Y-%m-%d")
            rows.append([date, "10", "10.5", "11", "9.5", "1000"])
        rows.append(["2026-12-05", "10", "99", "100", "1", "999999"])
        response = Mock()
        response.json.return_value = {"data": {"sh600001": {"qfqday": rows}}}
        get.return_value = response
        frame = fetch_daily_chart_history(self.stock, "2026-12-04")
        self.assertEqual(len(frame), 31)
        self.assertLessEqual(frame["date"].max(), datetime(2026, 12, 4))
        self.assertIn("ma60", frame.columns)
        self.assertEqual(get.call_args.kwargs["params"]["param"], "sh600001,day,,,120,qfq")


if __name__ == "__main__":
    unittest.main()
