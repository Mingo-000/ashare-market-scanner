import json
import tempfile
import unittest
from pathlib import Path
from datetime import datetime
from unittest.mock import Mock, patch

from ashare.collectors.afternoon_1440 import (
    collect_board,
    fetch,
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
    @patch("ashare.collectors.afternoon_1440.data_root")
    def test_collect_board_persists_normalized_rows_and_collection_audit(
        self, data_root, load_universe, fetch_mock
    ):
        with tempfile.TemporaryDirectory() as temp_dir:
            data_root.return_value = Path(temp_dir)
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

    @patch("ashare.collectors.afternoon_1440.fetch")
    @patch("ashare.collectors.afternoon_1440.load_universe")
    @patch("ashare.collectors.afternoon_1440.data_root")
    def test_range_persists_only_selected_bars_and_compact_session_summary(self, data_root, load_universe, fetch_mock):
        with tempfile.TemporaryDirectory() as temp_dir:
            data_root.return_value = Path(temp_dir)
            load_universe.return_value = [self.stock]
            bars = [
                {"dt": datetime(2026, 12, 4, 9, 35), "open": 9.5, "close": 9.6, "high": 9.7, "low": 9.4, "volume": 10.0},
                {"dt": datetime(2026, 12, 4, 14, 30), "open": 9.6, "close": 9.7, "high": 9.8, "low": 9.5, "volume": 20.0},
                {"dt": datetime(2026, 12, 4, 14, 35), "open": 9.7, "close": 9.8, "high": 9.9, "low": 9.6, "volume": 30.0},
                {"dt": datetime(2026, 12, 4, 14, 40), "open": 9.8, "close": 9.9, "high": 10.0, "low": 9.7, "volume": 40.0},
                {"dt": datetime(2026, 12, 4, 14, 45), "open": 9.9, "close": 10.0, "high": 10.1, "low": 9.8, "volume": 50.0},
            ]
            fetch_mock.return_value = (self.stock, bars, {"raw": 5, "parsed": 5, "bad": 0})
            result = collect_board(
                "main_sh", "2026-12-04", target_time="14:40",
                collection_start_time="14:30", max_workers=1,
            )
            payload = json.loads(Path(result["collection_file"]).read_text(encoding="utf-8"))
            saved_times = [item["dt"][11:16] for item in payload["stocks"][0]["bars"]]
            self.assertEqual(saved_times, ["14:30", "14:35", "14:40"])
            self.assertEqual(payload["target_interval"], "14:30-14:40")
            self.assertEqual(payload["stocks"][0]["session_summary"]["session_open"], 9.5)
            self.assertEqual(payload["stocks"][0]["session_summary"]["session_high"], 10.0)
            self.assertEqual(payload["stocks"][0]["session_summary"]["session_low"], 9.4)
            self.assertEqual(payload["stocks"][0]["session_summary"]["session_volume_raw"], 100.0)

    @patch("ashare.collectors.afternoon_1440.fetch")
    @patch("ashare.collectors.afternoon_1440.load_universe")
    @patch("ashare.collectors.afternoon_1440.data_root")
    def test_missing_target_bar_is_retried_once_then_marked_fail(self, data_root, load_universe, fetch_mock):
        with tempfile.TemporaryDirectory() as temp_dir:
            data_root.return_value = Path(temp_dir)
            load_universe.return_value = [self.stock]
            fetch_mock.return_value = (self.stock, [], {"raw": 0, "parsed": 0, "bad": 0})
            result = collect_board("main_sh", "2026-12-04", target_time="11:10", max_workers=1)
            self.assertEqual(result["valid_target_bars"], 0)
            self.assertEqual(result["missing_target_codes"], ["600001"])
            self.assertEqual(result["failures"][0]["failure_stage"], "collection")
            self.assertEqual(result["failures"][0]["request_count"], 2)
            self.assertEqual(result["failures"][0]["data_status"], "FAIL")
            self.assertEqual(result["target_bar_retry_attempts"]["600001"], 1)
            self.assertEqual(result["stocks"], [self.stock])
            self.assertEqual(fetch_mock.call_count, 2)
            self.assertTrue(Path(result["failed_codes_csv"]).is_file())

    @patch("ashare.collectors.afternoon_1440.fetch")
    @patch("ashare.collectors.afternoon_1440.load_universe")
    @patch("ashare.collectors.afternoon_1440.data_root")
    def test_missing_target_bar_is_fail_without_suspension_classification(self, data_root, load_universe, fetch_mock):
        with tempfile.TemporaryDirectory() as temp_dir:
            data_root.return_value = Path(temp_dir)
            load_universe.return_value = [self.stock]
            fetch_mock.return_value = (self.stock, [], {"raw": 0, "parsed": 0, "bad": 0})
            result = collect_board("main_sh", "2026-12-04", target_time="11:10", max_workers=1)
        self.assertEqual(result["valid_target_bars"], 0)
        self.assertEqual(result["suspended_count"], 0)
        self.assertEqual(result["failed_count"], 1)
        self.assertEqual(result["status"], "FAILED")
        self.assertEqual(result["missing_target_codes"], ["600001"])
        self.assertEqual(result["failures"][0]["data_status"], "FAIL")
        self.assertEqual(result["failures"][0]["request_count"], 2)
        self.assertEqual(fetch_mock.call_count, 2)

    @patch("ashare.collectors.afternoon_1440.fetch")
    @patch("ashare.collectors.afternoon_1440.load_universe")
    @patch("ashare.collectors.afternoon_1440.data_root")
    def test_missing_target_bar_is_recovered_by_second_attempt(self, data_root, load_universe, fetch_mock):
        with tempfile.TemporaryDirectory() as temp_dir:
            data_root.return_value = Path(temp_dir)
            load_universe.return_value = [self.stock]
            target_bar = {"dt": datetime(2026, 12, 4, 11, 10), "open": 10.0,
                          "close": 10.2, "high": 10.3, "low": 9.9, "volume": 12.0}
            fetch_mock.side_effect = [
                (self.stock, [], {"raw": 0, "parsed": 0, "bad": 0}),
                (self.stock, [target_bar], {"raw": 1, "parsed": 1, "bad": 0}),
            ]
            result = collect_board("main_sh", "2026-12-04", target_time="11:10", max_workers=1)
            self.assertEqual(result["valid_target_bars"], 1)
            self.assertEqual(result["missing_target_codes"], [])
            self.assertEqual(result["results"][0][2]["request_count"], 2)
            self.assertEqual(result["target_bar_retry_attempts"]["600001"], 1)
            self.assertEqual(fetch_mock.call_count, 2)

    @patch("ashare.collectors.afternoon_1440.fetch")
    @patch("ashare.collectors.afternoon_1440.load_universe")
    @patch("ashare.collectors.afternoon_1440.data_root")
    def test_one_stock_fail_does_not_abort_board_collection(self, data_root, load_universe, fetch_mock):
        with tempfile.TemporaryDirectory() as temp_dir:
            data_root.return_value = Path(temp_dir)
            failed_stock = {**self.stock, "code": "600002", "sec_code": "sh.600002", "name": "失败样本"}
            load_universe.return_value = [self.stock, failed_stock]
            target_bar = {"dt": datetime(2026, 12, 4, 14, 40), "open": 10.0,
                          "close": 10.2, "high": 10.3, "low": 9.9, "volume": 12.0}
            def fetch_by_stock(stock, trade_date):
                if stock["code"] == "600002":
                    return stock, [], {"raw": 0, "parsed": 0, "bad": 0}
                return stock, [target_bar], {"raw": 1, "parsed": 1, "bad": 0}
            fetch_mock.side_effect = fetch_by_stock
            result = collect_board("main_sh", "2026-12-04", max_workers=2)
        self.assertEqual(len(result["stocks"]), 2)
        self.assertEqual(result["valid_target_bars"], 1)
        self.assertEqual([item[0]["code"] for item in result["results"]], ["600001"])
        self.assertEqual([item["code"] for item in result["failures"]], ["600002"])
        self.assertEqual(fetch_mock.call_count, 3)
        self.assertEqual(result["failures"][0]["data_status"], "FAIL")
        self.assertTrue(Path(result["failed_codes_csv"]).is_file())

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




if __name__ == "__main__":
    unittest.main()
