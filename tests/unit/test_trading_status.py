import unittest
from ashare.collectors.trading_status import fetch_trading_statuses, normalize_tradestatus

class _Login:
    error_code = "0"
    error_msg = ""

class _Query:
    def __init__(self, rows=None, error_code="0", error_msg=""):
        self.rows = list(rows or [])
        self.error_code = error_code
        self.error_msg = error_msg
    def next(self):
        return bool(self.rows)
    def get_row_data(self):
        return self.rows.pop(0)

class _Client:
    def __init__(self, mapping, login_codes=None):
        self.mapping = mapping
        self.login_codes = list(login_codes or ["0"])
        self.login_calls = 0
        self.logout_calls = 0
    def login(self):
        self.login_calls += 1
        result = _Login()
        result.error_code = self.login_codes[min(self.login_calls - 1, len(self.login_codes) - 1)]
        result.error_msg = "simulated"
        return result
    def query_history_k_data_plus(self, code, fields, **kwargs):
        value = self.mapping.get(code, [])
        if isinstance(value, tuple):
            return _Query(error_code=value[0], error_msg=value[1])
        return _Query(value)
    def logout(self):
        self.logout_calls += 1

class TradingStatusTests(unittest.TestCase):
    def test_normalize_tradestatus_is_explicit(self):
        self.assertEqual(normalize_tradestatus("0"), "SUSPENDED")
        self.assertEqual(normalize_tradestatus("1"), "TRADING")
        self.assertEqual(normalize_tradestatus(None), "UNKNOWN")
    def test_fetches_suspended_and_trading_statuses(self):
        client = _Client({"sh.603778": [["2026-12-08", "sh.603778", "0"]],
                          "sz.000001": [["2026-12-08", "sz.000001", "1"]]})
        result = fetch_trading_statuses(["603778", "000001"], "2026-12-08", client=client, sleep_fn=lambda _: None)
        self.assertEqual(result["603778"]["status"], "SUSPENDED")
        self.assertEqual(result["603778"]["tradestatus"], "0")
        self.assertEqual(result["000001"]["status"], "TRADING")
        self.assertEqual(client.logout_calls, 1)
    def test_successful_query_without_row_is_unknown_not_suspended(self):
        client = _Client({"sh.603778": []})
        result = fetch_trading_statuses(["603778"], "2026-12-08", client=client, sleep_fn=lambda _: None)
        self.assertEqual(result["603778"]["status"], "UNKNOWN")
        self.assertEqual(result["603778"]["error"], "no_status_row")
    def test_login_failure_retries_at_most_three_times(self):
        client = _Client({}, login_codes=["1", "1", "1", "1"])
        result = fetch_trading_statuses(["603778"], "2026-12-08", max_retries=3, client=client, sleep_fn=lambda _: None)
        self.assertEqual(client.login_calls, 4)
        self.assertEqual(result["603778"]["attempts"], 4)
        self.assertEqual(result["603778"]["status"], "UNKNOWN")
    def test_retry_limit_cannot_exceed_three(self):
        with self.assertRaises(ValueError):
            fetch_trading_statuses(["603778"], "2026-12-08", max_retries=4, client=_Client({}))

    def test_status_lookup_timeout_returns_unknown_without_blocking(self):
        import time
        class SlowClient(_Client):
            def query_history_k_data_plus(self, code, fields, **kwargs):
                time.sleep(0.1)
                return _Query([["2026-12-08", code, "0"]])
        client = SlowClient({})
        result = fetch_trading_statuses(
            ["603778"], "2026-12-08", client=client,
            sleep_fn=lambda _: None, timeout_seconds=0.01,
        )
        self.assertEqual(result["603778"]["status"], "UNKNOWN")
        self.assertIn("status_lookup_timeout_after_", result["603778"]["error"])
        time.sleep(0.15)
