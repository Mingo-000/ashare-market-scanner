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


def test_suspended_nonflat_ohlc_is_rejected_even_when_volume_is_present():
    raw = {
        "date": "2026-12-02", "open": "10", "high": "11", "low": "9",
        "close": "10", "volume": "100", "amount": "1000", "tradestatus": "0",
    }
    record, diagnostics = normalize_baostock_daily_row(raw, "sh.600000", "sample")
    assert record["row_status"] == "invalid"
    assert "suspended_ohlc_not_identical" in diagnostics["malformed_fields"]


def test_numeric_fractional_volume_remains_accepted_like_legacy():
    result = validate_daily_values({
        "open": 10, "high": 11, "low": 9, "close": 10.5,
        "volume": 1.5, "amount": 100, "tradestatus": "1",
    })
    assert result.valid


def test_no_new_ohlc_shape_rule_for_trading_rows():
    # Legacy checked positive numeric OHLC values, not high/low relationships.
    result = validate_daily_values({
        "open": 10, "high": 9, "low": 11, "close": 10,
        "volume": 100, "amount": 1000, "tradestatus": "1",
    })
    assert result.valid


def test_legacy_csv_adapter_preserves_source_precision_and_column_order():
    from ashare.storage.daily import DAILY_CSV_FIELDS, to_legacy_daily_csv_row

    raw = {
        "date": "2026-12-02", "open": "37.4000", "high": "38.9700",
        "low": "37.3700", "close": "38.0000", "volume": "7069480.000",
        "amount": "270026345.1300", "tradestatus": "1",
    }
    record, _ = normalize_baostock_daily_row(raw, "sh.688001", "华兴源创")
    serialized = to_legacy_daily_csv_row(record)

    assert tuple(serialized) == DAILY_CSV_FIELDS
    assert serialized["open"] == "37.4000"
    assert serialized["high"] == "38.9700"
    assert serialized["volume"] == "7069480.000"
    assert serialized["amount"] == "270026345.1300"


def test_legacy_csv_adapter_preserves_legacy_suspended_zero_repair():
    from ashare.storage.daily import to_legacy_daily_csv_row

    raw = {
        "date": "2026-12-02", "open": "10.0000", "high": "10.0000",
        "low": "10.0000", "close": "10.0000", "volume": "",
        "amount": "", "tradestatus": "0",
    }
    record, diagnostics = normalize_baostock_daily_row(raw, "sh.600000", "sample")
    serialized = to_legacy_daily_csv_row(record)

    assert diagnostics["repaired_suspended_zero_volume_amount"]
    assert serialized["volume"] == "0"
    assert serialized["amount"] == "0"


def test_legacy_csv_adapter_refuses_invalid_records():
    from ashare.storage.daily import to_legacy_daily_csv_row

    raw = {
        "date": "2026-12-02", "open": "", "high": "11", "low": "9",
        "close": "10", "volume": "100", "amount": "1000", "tradestatus": "1",
    }
    record, _ = normalize_baostock_daily_row(raw, "sh.600000", "sample")
    assert record["row_status"] == "invalid"
    try:
        to_legacy_daily_csv_row(record)
    except ValueError as exc:
        assert "only valid daily records" in str(exc)
    else:
        raise AssertionError("invalid daily records must not be serialized")


def test_trading_row_requires_volume_and_amount():
    result = validate_daily_values({
        "open": "10", "high": "11", "low": "9", "close": "10",
        "volume": "", "amount": "1000", "tradestatus": "1",
    })
    assert not result.valid
    assert "volume" in result.missing_fields


def test_negative_volume_or_amount_is_rejected():
    for field in ("volume", "amount"):
        row = {
            "open": "10", "high": "11", "low": "9", "close": "10",
            "volume": "100", "amount": "1000", "tradestatus": "1",
        }
        row[field] = "-1"
        result = validate_daily_values(row)
        assert not result.valid
        assert field in result.malformed_fields


def test_invalid_tradestatus_is_rejected():
    result = validate_daily_values({
        "open": "10", "high": "11", "low": "9", "close": "10",
        "volume": "100", "amount": "1000", "tradestatus": "2",
    })
    assert not result.valid
    assert "tradestatus" in result.malformed_fields


def test_non_numeric_price_is_rejected():
    result = validate_daily_values({
        "open": "bad", "high": "11", "low": "9", "close": "10",
        "volume": "100", "amount": "1000", "tradestatus": "1",
    })
    assert not result.valid
    assert "open" in result.malformed_fields
