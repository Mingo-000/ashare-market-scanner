import json
import tempfile
import unittest
from pathlib import Path
from datetime import datetime
from unittest.mock import Mock, patch

from ashare.collectors.afternoon_1440 import (
    collect_board,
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


    @patch("ashare.collectors.afternoon_1440.fetch")
    @patch("ashare.collectors.afternoon_1440.load_universe")
    @patch("ashare.storage.paths.results_root")
    def test_collect_board_persists_normalized_rows_and_collection_audit(
        self, results_root, load_universe, fetch_mock
    ):
        with tempfile.TemporaryDirectory() as temp_dir:
            results_root.return_value = Path(temp_dir)
            load_universe.return_value = [self.stock]
            fetch_mock.return_value = (
                self.stock,
                [{
                    "dt": datetime(2026, 12, 4, 14, 40),
                    "open": 10.0, "close": 10.2, "high": 10.3,
                    "low": 9.9, "volume": 12.0,
                }],
                {"raw": 1, "parsed": 1, "bad": 0},
            )
            result = collect_board("main_sh", "2026-12-04", max_workers=1)
            self.assertEqual(result["valid_target_bars"], 1)
            self.assertEqual(result["raw_rows"], 1)
            self.assertEqual(result["parsed_rows"], 1)
            self.assertEqual(result["bad_rows"], 0)
            saved = Path(result["collection_file"])
            self.assertTrue(saved.is_file())
            payload = json.loads(saved.read_text(encoding="utf-8"))
            self.assertEqual(payload["board"], "main_sh")
            self.assertEqual(payload["target_time"], "14:40")
            self.assertEqual(payload["stocks"][0]["bars"][0]["dt"], "2026-12-04T14:40:00")
            self.assertEqual(payload["request_errors"], [])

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
