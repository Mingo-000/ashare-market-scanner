import json
from pathlib import Path

from ashare.collectors.daily import normalize_baostock_daily_row
from ashare.storage.daily import to_legacy_daily_csv_row


def test_real_data_fixture_normalizes_all_four_boards_without_value_drift():
    fixture_path = Path("tests/fixtures/daily_baostock_2026-12-02.json")
    fixture = json.loads(fixture_path.read_text(encoding="utf-8"))

    assert fixture["source_branch"] == "data"
    assert fixture["trade_date"] == "2026-12-02"
    assert len(fixture["rows"]) == 4
    for raw in fixture["rows"]:
        record, diagnostics = normalize_baostock_daily_row(
            raw, raw["code"], raw["name"]
        )
        assert record["row_status"] == "valid", raw["code"]
        assert record["date"] == raw["date"]
        assert record["code"] == raw["code"]
        assert record["name"] == raw["name"]
        assert record["tradestatus"] == raw["tradestatus"]
        for field in ("open", "high", "low", "close", "volume", "amount"):
            assert float(record[field]) == float(raw[field]), (raw["code"], field)
        assert diagnostics["missing_fields"] == []
        assert diagnostics["malformed_fields"] == []
        csv_row = to_legacy_daily_csv_row(record)
        for field in ("open", "high", "low", "close", "volume", "amount"):
            expected = str(raw[field]).strip() if field in ("volume", "amount") else str(raw[field])
            assert csv_row[field] == expected, (raw["code"], field)
