import unittest
from unittest.mock import patch
import pandas as pd

from ashare.collectors.auction import build_failure_rows, fetch_one, normalize_auction_rows


STOCK = {"code": "600130", "name": "波导股份", "board": "main_sh"}


class _Ak:
    def __init__(self, raises=False):
        self.calls = 0
        self.raises = raises
    def stock_zh_a_hist_pre_min_em(self, symbol):
        self.calls += 1
        if self.raises:
            raise RuntimeError("provider unavailable")
        return pd.DataFrame()


class AuctionFetchRetryTests(unittest.TestCase):
    def test_failure_report_excludes_complete_final_records(self):
        rows = build_failure_rows("2026-12-14", [
            {"board": "main_sh", "code": "001230", "name": "劲旅环境",
             "status": "complete", "data_status": "COMPLETE", "attempts": 2},
            {"board": "main_sh", "code": "600126", "name": "杭钢股份",
             "status": "error", "data_status": "FAIL", "attempts": 2,
             "error": "missing_0926_source_row"},
        ])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["code"], "600126")
        self.assertEqual(rows[0]["status"], "FAIL")


    def test_normalizer_discards_all_minute_rows_except_0926(self):
        frame = pd.DataFrame([
            {"时间": "2026-12-03 09:15:00", "收盘": 4.0},
            {"时间": "2026-12-03 09:25:00", "收盘": 4.2},
            {"时间": "2026-12-03 09:26:00", "收盘": 4.26},
        ])
        rows, audit = normalize_auction_rows(frame, STOCK, "2026-12-03", "collected")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows.iloc[0]["时间"], "2026-12-03 09:26:00")
        self.assertEqual(audit["status"], "complete")
        self.assertEqual(audit["times"], ["09:26"])

    @patch("ashare.collectors.auction.time.sleep", return_value=None)
    @patch("ashare.collectors.auction.normalize_auction_rows")
    def test_retries_until_0926_source_row_is_present(self, normalize, _sleep):
        ak = _Ak()
        normalize.side_effect = [
            (pd.DataFrame(), {"status": "error", "rows": 0, "error": "missing_0926_source_row"}),
            (pd.DataFrame([{"time": "09:26"}]), {"status": "complete", "rows": 1, "times": ["09:26"]}),
        ]
        rows, audit = fetch_one(ak, STOCK, "2026-12-03", "collected")
        self.assertEqual(ak.calls, 2)
        self.assertEqual(audit["attempts"], 2)
        self.assertEqual(audit["retries"], 1)
        self.assertEqual(audit["status"], "complete")

    @patch("ashare.collectors.auction.time.sleep", return_value=None)
    @patch("ashare.collectors.auction.normalize_auction_rows")
    def test_missing_0926_is_limited_to_two_total_requests(self, normalize, _sleep):
        ak = _Ak()
        normalize.return_value = (
            pd.DataFrame(),
            {"status": "error", "rows": 0, "error": "missing_0926_source_row"},
        )
        rows, audit = fetch_one(ak, STOCK, "2026-12-03", "collected")
        self.assertEqual(ak.calls, 2)
        self.assertEqual(audit["attempts"], 2)
        self.assertEqual(audit["retries"], 1)
        self.assertEqual(audit["status"], "error")
        self.assertEqual(audit["error"], "missing_0926_source_row")

    @patch("ashare.collectors.auction.time.sleep", return_value=None)
    def test_request_failure_is_recorded_after_one_retry(self, _sleep):
        ak = _Ak(raises=True)
        rows, audit = fetch_one(ak, STOCK, "2026-12-03", "collected")
        self.assertEqual(ak.calls, 2)
        self.assertEqual(audit["status"], "error")
        self.assertEqual(audit["attempts"], 2)
        self.assertEqual(audit["retries"], 1)
        self.assertIn("provider unavailable", audit["error"])
