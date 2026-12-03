from dataclasses import dataclass

from ashare.providers.baostock import BaoStockDailyProvider


@dataclass
class FakeResult:
    error_code: str = "0"
    error_msg: str = ""


class FakeQuery(FakeResult):
    fields = ["date", "code", "close"]

    def __init__(self, rows=None, error_code="0", error_msg=""):
        super().__init__(error_code, error_msg)
        self._rows = list(rows or [])
        self._index = 0

    def next(self):
        return self._index < len(self._rows)

    def get_row_data(self):
        row = self._rows[self._index]
        self._index += 1
        return row


class FakeBaoStock:
    def __init__(self, queries):
        self.queries = list(queries)
        self.query_calls = []
        self.login_calls = 0
        self.logout_calls = 0

    def login(self):
        self.login_calls += 1
        return FakeResult()

    def logout(self):
        self.logout_calls += 1

    def query_history_k_data_plus(self, *args, **kwargs):
        self.query_calls.append((args, kwargs))
        return self.queries.pop(0)


def test_provider_uses_legacy_daily_query_defaults():
    client = FakeBaoStock([FakeQuery([["2026-12-02", "sh.600000", "10.5"]])])
    provider = BaoStockDailyProvider(client=client, sleep=lambda _: None)

    rows, error, retries = provider.fetch_daily_rows(
        "sh.600000", "2026-12-02", "2026-12-02"
    )

    assert error is None
    assert retries == 0
    assert rows == [{
        "date": "2026-12-02", "code": "sh.600000", "close": "10.5"
    }]
    args, kwargs = client.query_calls[0]
    assert args[0] == "sh.600000"
    assert args[1] == "date,code,open,high,low,close,volume,amount,tradestatus,isST"
    assert args[2:] == ("2026-12-02", "2026-12-02")
    assert kwargs == {"frequency": "d", "adjustflag": "3"}


def test_provider_retries_with_legacy_backoff_and_reconnect_order():
    client = FakeBaoStock([
        FakeQuery(error_code="1", error_msg="temporary"),
        FakeQuery([["2026-12-02", "sh.600000", "10.5"]]),
    ])
    sleeps = []
    provider = BaoStockDailyProvider(client=client, sleep=sleeps.append)

    rows, error, retries = provider.fetch_daily_rows(
        "sh.600000", "2026-12-02", "2026-12-02"
    )

    assert error is None
    assert retries == 1
    assert len(rows) == 1
    assert sleeps == [2]
    assert client.logout_calls == 1
    assert client.login_calls == 1
    assert len(client.query_calls) == 2


def test_provider_stops_after_three_attempts():
    client = FakeBaoStock([
        FakeQuery(error_code="1", error_msg="first"),
        FakeQuery(error_code="1", error_msg="second"),
        FakeQuery(error_code="1", error_msg="third"),
    ])
    sleeps = []
    provider = BaoStockDailyProvider(client=client, sleep=sleeps.append)

    rows, error, retries = provider.fetch_daily_rows(
        "sh.600000", "2026-12-02", "2026-12-02"
    )

    assert rows is None
    assert "query error: third" in error
    assert retries == 2
    assert len(client.query_calls) == 3
    assert sleeps == [2, 4]
    assert client.logout_calls == 2
    assert client.login_calls == 2


class ReadErrorQuery(FakeQuery):
    def next(self):
        if self._index < len(self._rows):
            return True
        self.error_code = "1"
        self.error_msg = "read failed"
        return False


class RaisingBaoStock(FakeBaoStock):
    def query_history_k_data_plus(self, *args, **kwargs):
        self.query_calls.append((args, kwargs))
        result = self.queries.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


def test_provider_retries_after_read_error():
    client = FakeBaoStock([
        ReadErrorQuery([["2026-12-02", "sh.600000", "10.5"]]),
        FakeQuery([["2026-12-02", "sh.600000", "10.5"]]),
    ])
    sleeps = []
    provider = BaoStockDailyProvider(client=client, sleep=sleeps.append)

    rows, error, retries = provider.fetch_daily_rows(
        "sh.600000", "2026-12-02", "2026-12-02"
    )

    assert error is None
    assert retries == 1
    assert len(rows) == 1
    assert sleeps == [2]


def test_provider_retries_after_transport_exception():
    client = RaisingBaoStock([
        TimeoutError("network timeout"),
        FakeQuery([["2026-12-02", "sh.600000", "10.5"]]),
    ])
    sleeps = []
    provider = BaoStockDailyProvider(client=client, sleep=sleeps.append)

    rows, error, retries = provider.fetch_daily_rows(
        "sh.600000", "2026-12-02", "2026-12-02"
    )

    assert error is None
    assert retries == 1
    assert len(rows) == 1
    assert sleeps == [2]
