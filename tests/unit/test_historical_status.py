import unittest

from ashare.universe.historical_status import (
    DELISTED, NORMAL, NOT_LISTED, SUSPENDED, UNKNOWN,
    classify_historical_status, validate_all_stock_fields,
    validate_daily_fields, validate_stock_basic_fields,
)


BASIC = {
    "code": "sh.600000", "code_name": "样本", "ipoDate": "2000-11-10",
    "outDate": "", "type": "1", "status": "1",
}


class HistoricalStatusTests(unittest.TestCase):
    def test_normal_and_suspended_are_explicit_trade_statuses(self):
        self.assertEqual(classify_historical_status("2026-12-07", BASIC, {"tradeStatus": "1"}), NORMAL)
        self.assertEqual(classify_historical_status("2026-12-07", BASIC, {"tradeStatus": "0"}), SUSPENDED)

    def test_listing_and_delisting_boundaries_are_date_based(self):
        later_ipo = dict(BASIC, ipoDate="2026-12-08")
        delisted = dict(BASIC, outDate="2026-12-08", status="0")
        self.assertEqual(classify_historical_status("2026-12-07", later_ipo, None), NOT_LISTED)
        self.assertEqual(classify_historical_status("2026-12-08", delisted, None), DELISTED)

    def test_absence_or_unknown_status_is_never_excluded(self):
        self.assertEqual(classify_historical_status("2026-12-07", BASIC, None), UNKNOWN)
        self.assertEqual(classify_historical_status("2026-12-07", BASIC, {"tradeStatus": ""}), UNKNOWN)
        self.assertEqual(classify_historical_status("bad-date", BASIC, {"tradeStatus": "1"}), UNKNOWN)
        self.assertEqual(classify_historical_status("2026-12-07", dict(BASIC, ipoDate="bad"), {"tradeStatus": "1"}), UNKNOWN)

    def test_api_schema_must_be_present(self):
        validate_stock_basic_fields(["code", "code_name", "ipoDate", "outDate", "type", "status"])
        validate_all_stock_fields(["code", "code_name", "tradeStatus"])
        validate_daily_fields(["date", "code", "open", "high", "low", "close", "volume", "amount", "tradestatus"])
        with self.assertRaises(RuntimeError):
            validate_all_stock_fields(["code", "code_name"])
        with self.assertRaises(RuntimeError):
            validate_daily_fields(["date", "code", "open", "high", "low", "close", "volume", "amount"])


if __name__ == "__main__":
    unittest.main()
