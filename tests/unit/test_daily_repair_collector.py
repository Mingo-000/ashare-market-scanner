"""Offline validation tests for the migrated ChiNext daily repair collector."""

import sys
import types
import unittest

sys.modules.setdefault("baostock", types.ModuleType("baostock"))

from ashare.collectors.daily_repair import valid_row


class DailyRepairValidationTests(unittest.TestCase):
    def test_accepts_valid_trading_bar(self):
        row = {
            "open": "10.0", "high": "11.0", "low": "9.5", "close": "10.5",
            "volume": "1000", "amount": "10000", "tradestatus": "1",
        }
        self.assertTrue(valid_row(row))

    def test_accepts_explicit_suspension_with_zero_volume(self):
        row = {
            "open": "10.0", "high": "10.0", "low": "10.0", "close": "10.0",
            "volume": "0", "amount": "0", "tradestatus": "0",
        }
        self.assertTrue(valid_row(row))

    def test_rejects_invalid_ohlc_or_trade_status(self):
        bad_ohlc = {
            "open": "10.0", "high": "9.0", "low": "9.5", "close": "10.5",
            "volume": "1000", "amount": "10000", "tradestatus": "1",
        }
        bad_status = {
            "open": "10.0", "high": "11.0", "low": "9.5", "close": "10.5",
            "volume": "1000", "amount": "10000", "tradestatus": "2",
        }
        self.assertFalse(valid_row(bad_ohlc))
        self.assertFalse(valid_row(bad_status))


if __name__ == "__main__":
    unittest.main()
