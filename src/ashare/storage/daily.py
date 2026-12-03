"""Legacy-compatible daily CSV serialization adapters."""

DAILY_CSV_FIELDS = (
    "date", "code", "name", "open", "high", "low", "close",
    "volume", "amount", "tradestatus",
)


def to_legacy_daily_csv_row(record: dict) -> dict[str, str]:
    """Recreate the legacy daily CSV row representation.

    Callers should only persist records whose row_status is valid.
    The adapter intentionally uses retained source text rather than converting
    numeric values back from float, preserving trailing zeros and source text.
    """
    if record.get("row_status") != "valid":
        raise ValueError("only valid daily records can be serialized")

    source_values = record.get("source_values")
    if not isinstance(source_values, dict):
        raise ValueError("daily record is missing source_values for legacy serialization")

    return {
        "date": str(record["date"]),
        "code": str(record["code"]),
        "name": str(record["name"]),
        "open": str(source_values["open"]),
        "high": str(source_values["high"]),
        "low": str(source_values["low"]),
        "close": str(source_values["close"]),
        "volume": str(source_values["volume"]),
        "amount": str(source_values["amount"]),
        "tradestatus": str(record["tradestatus"]),
    }
