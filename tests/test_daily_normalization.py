from ashare.collectors.daily import normalize_baostock_daily_row
from ashare.validation.daily import validate_daily_values


def test_normalizes_regular_baostock_row():
    raw = {
        "date": "2026-12-02", "open": "10", "high": "11", "low": "9",
        "close": "10.5", "volume": "1200", "amount": "12500",
        "tradestatus": "1",
    }
    record, diagnostics = normalize_baostock_daily_row(raw, "sh.600000", "sample")
    assert record["row_status"] == "valid"
    assert record["volume"] == 1200
    assert record["source"] == "baostock"
    assert diagnostics["missing_fields"] == []


def test_repairs_only_confirmed_suspended_flat_ohlc():
    raw = {
        "date": "2026-12-02", "open": "10", "high": "10", "low": "10",
        "close": "10", "volume": "", "amount": "", "tradestatus": "0",
    }
    record, diagnostics = normalize_baostock_daily_row(raw, "sh.600000", "sample")
    assert record["row_status"] == "valid"
    assert record["volume"] == 0
    assert record["amount"] == 0
    assert diagnostics["repaired_suspended_zero_volume_amount"]


def test_does_not_repair_suspended_row_with_nonflat_ohlc():
    raw = {
        "date": "2026-12-02", "open": "10", "high": "11", "low": "9",
        "close": "10", "volume": "", "amount": "", "tradestatus": "0",
    }
    record, diagnostics = normalize_baostock_daily_row(raw, "sh.600000", "sample")
    assert record["row_status"] == "invalid"
    assert not diagnostics["repaired_suspended_zero_volume_amount"]


def test_rejects_impossible_daily_high_low():
    result = validate_daily_values({
        "open": 10, "high": 9, "low": 11, "close": 10,
        "volume": 100, "amount": 1000, "tradestatus": "1",
    })
    assert not result.valid
    assert "high" in result.malformed_fields
    assert "low" in result.malformed_fields

    
def test_fractional_share_volume_is_invalid():
    raw = {
        "date": "2026-12-02", "open": "10", "high": "11", "low": "9",
        "close": "10.5", "volume": "1.5", "amount": "100", "tradestatus": "1",
    }
    record, _ = normalize_baostock_daily_row(raw, "sh.600000", "sample")
    assert record["row_status"] == "invalid"
