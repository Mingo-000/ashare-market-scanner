"""Offline tests for the shared BaoStock trading-calendar adapter."""
import unittest

from ashare.providers.baostock import get_trade_dates


class FakeQuery:
    fields = ["calendar_date", "is_trading_day"]
    error_code = "0"
    error_msg = ""

    def __init__(self, rows):
        self.rows = iter(rows)

    def next(self):
        self.current = next(self.rows, None)
        return self.current is not None

    def get_row_data(self):
        return self.current


class FakeApi:
    def __init__(self, query):
        self.query = query
        self.logged_out = False

    def login(self):
        return type("Result", (), {"error_code": "0", "error_msg": ""})()

    def query_trade_dates(self, **kwargs):
        self.kwargs = kwargs
        return self.query

    def logout(self):
        self.logged_out = True


class BaoStockCalendarTests(unittest.TestCase):
    def test_returns_only_trading_days_and_logs_out(self):
        query = FakeQuery([
            ["2026-06-01", "1"], ["2026-06-02", "0"], ["2026-06-03", "1"]
        ])
        api = FakeApi(query)
        self.assertEqual(
            get_trade_dates("2026-06-01", "2026-06-03", api=api),
            ["2026-06-01", "2026-06-03"],
        )
        self.assertEqual(api.kwargs, {"start_date": "2026-06-01", "end_date": "2026-06-03"})
        self.assertTrue(api.logged_out)

    def test_calendar_query_error_still_logs_out(self):
        query = FakeQuery([])
        query.error_code = "1"
        query.error_msg = "calendar unavailable"
        api = FakeApi(query)
        with self.assertRaisesRegex(RuntimeError, "calendar unavailable"):
            get_trade_dates("2026-06-01", "2026-06-03", api=api)
        self.assertTrue(api.logged_out)


if __name__ == "__main__":
    unittest.main()
