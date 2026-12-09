import unittest
from unittest.mock import patch
import pandas as pd

from ashare.collectors.auction import fetch_one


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
    @patch("ashare.collectors.auction.time.sleep", return_value=None)
    @patch("ashare.collectors.auction.normalize_auction_rows")
    def test_retries_until_0926_source_row_is_present(self, normalize, _sleep):
        ak = _Ak()
        normalize.side_effect = [
            (pd.DataFrame([{"time": "09:15"}]), {"status": "complete", "supplemental_0926_present": False, "rows": 1}),
            (pd.DataFrame([{"time": "09:26"}]), {"status": "complete", "supplemental_0926_present": True, "rows": 1}),
        ]
        rows, audit = fetch_one(ak, STOCK, "2026-12-03", "collected")
        self.assertEqual(ak.calls, 2)
        self.assertEqual(audit["attempts"], 2)
        self.assertEqual(audit["retries"], 1)
        self.assertTrue(audit["supplemental_0926_present"])

    @patch("ashare.collectors.auction.time.sleep", return_value=None)
    @patch("ashare.collectors.auction.normalize_auction_rows")
    def test_missing_0926_is_limited_to_four_total_requests(self, normalize, _sleep):
        ak = _Ak()
        normalize.return_value = (
            pd.DataFrame([{"time": "09:15"}]),
            {"status": "complete", "supplemental_0926_present": False, "rows": 1},
        )
        rows, audit = fetch_one(ak, STOCK, "2026-12-03", "collected")
        self.assertEqual(ak.calls, 4)
        self.assertEqual(audit["attempts"], 4)
        self.assertEqual(audit["retries"], 3)
        self.assertEqual(audit["status"], "partial")
        self.assertEqual(audit["missing_target"], "09:26")

    @patch("ashare.collectors.auction.time.sleep", return_value=None)
    def test_request_failure_is_recorded_after_three_retries(self, _sleep):
        ak = _Ak(raises=True)
        rows, audit = fetch_one(ak, STOCK, "2026-12-03", "collected")
        self.assertEqual(ak.calls, 4)
        self.assertEqual(audit["status"], "error")
        self.assertEqual(audit["attempts"], 4)
        self.assertEqual(audit["retries"], 3)
        self.assertIn("provider unavailable", audit["error"])
