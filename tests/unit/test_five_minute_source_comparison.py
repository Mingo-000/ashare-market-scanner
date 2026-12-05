"""Offline tests for Tencent/BaoStock five-minute comparison diagnostics."""
import unittest
from datetime import datetime

from ashare.diagnostics.five_minute_source_comparison import (
    compare_five_minute_sources,
    fetch_tencent_one,
    parse_tencent_timestamp,
)


class FakeResponse:
    def raise_for_status(self):
        return None

    def json(self):
        return {
            "data": {
                "sh688001": {
                    "m5": [
                        ["202612040930", "10", "10.1", "10.2", "9.9", "100"],
                        ["202612040935", "10.1", "10.2", "10.3", "10", "120"],
                        ["202612050930", "10.2", "10.3", "10.4", "10.1", "130"],
                    ]
                }
            }
        }


class FiveMinuteSourceComparisonTests(unittest.TestCase):
    def test_timestamp_parser_supports_legacy_formats(self):
        self.assertEqual(
            parse_tencent_timestamp("202612040930"),
            datetime(2026, 12, 4, 9, 30),
        )
        self.assertEqual(
            parse_tencent_timestamp("2026-12-04 09:30:00"),
            datetime(2026, 12, 4, 9, 30),
        )
        with self.assertRaises(ValueError):
            parse_tencent_timestamp("not-a-time")

    def test_tencent_fetch_filters_requested_day_and_keeps_raw_label(self):
        calls = []
        def fake_get(url, **kwargs):
            calls.append((url, kwargs))
            return FakeResponse()

        code, result = fetch_tencent_one(
            {"code": "sh.688001", "name": "样本股"}, "2026-12-04", get=fake_get
        )
        self.assertEqual(code, "sh.688001")
        self.assertTrue(result["http_ok"])
        self.assertEqual(result["raw_row_count"], 3)
        self.assertEqual(result["parsed_target_day_count"], 2)
        self.assertEqual(result["rows"][0]["raw_time"], "202612040930")
        self.assertEqual(calls[0][1]["params"]["param"], "sh688001,m5,,,640")

    def test_comparison_checks_raw_and_plus_five_minute_alignment(self):
        stocks = [{"code": "sh.688001", "name": "样本股"}]
        tencent = {
            "sh.688001": {
                "http_ok": True,
                "raw_row_count": 2,
                "rows": [
                    {"raw_time": "202612040930", "plus5_dt": datetime(2026, 12, 4, 9, 35), "close": 10.1},
                    {"raw_time": "202612040935", "plus5_dt": datetime(2026, 12, 4, 9, 40), "close": 10.2},
                ],
            }
        }
        baostock = {
            "sh.688001": [
                {"time": "20261204093500", "close": "10.1"},
                {"time": "20261204094000", "close": "10.2"},
            ]
        }
        result = compare_five_minute_sources(
            stocks, baostock, tencent, {"sh.688001": "sample query warning"}
        )
        self.assertEqual(result["timestamp_match_count_using_raw_tencent_label"], 1)
        self.assertEqual(result["timestamp_match_count_using_tencent_label_plus_5min"], 2)
        self.assertEqual(result["tencent_timestamp_alignment_verdict"], "PLUS_5_MIN_MATCHES_BETTER")
        self.assertEqual(result["comparison_sample_first_20"][0]["baostock_error"], "sample query warning")


if __name__ == "__main__":
    unittest.main()
