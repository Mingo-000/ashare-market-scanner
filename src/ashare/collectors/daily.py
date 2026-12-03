"""Daily-bar normalization separated from network access and persistence."""

from ashare.validation.daily import validate_daily_values


def normalize_baostock_daily_row(
    raw: dict[str, str],
    code: str,
    name: str,
) -> tuple[dict, dict]:
    """Normalize one BaoStock row and return (record, diagnostics).

    Numeric values are provided for internal calculations. source_values
    retains exact legacy CSV field text, including decimal trailing zeros,
    so the storage adapter can reproduce the old CSV representation.
    """
    row = dict(raw)
    status = str(row.get("tradestatus", "")).strip()
    diagnostics = {"repaired_suspended_zero_volume_amount": False}

    if status == "0":
        try:
            prices = [float(row[k]) for k in ("open", "high", "low", "close")]
            if all(value > 0 for value in prices) and len(set(prices)) == 1:
                if not str(row.get("volume", "")).strip():
                    row["volume"] = "0"
                if not str(row.get("amount", "")).strip():
                    row["amount"] = "0"
                diagnostics["repaired_suspended_zero_volume_amount"] = True
        except (KeyError, TypeError, ValueError):
            pass

    result, errors = _build_record(row, code, name)
    diagnostics.update(errors)
    return result, diagnostics


def _build_record(row: dict, code: str, name: str) -> tuple[dict, dict]:
    normalized = {
        "date": str(row.get("date", "")).strip(),
        "code": code,
        "name": name,
        "open": _number(row.get("open")),
        "high": _number(row.get("high")),
        "low": _number(row.get("low")),
        "close": _number(row.get("close")),
        "volume": _integer_like(row.get("volume")),
        "amount": _number(row.get("amount")),
        "tradestatus": str(row.get("tradestatus", "")).strip(),
        "row_status": "valid",
        "source": "baostock",
        "source_values": {
            "open": row.get("open", ""),
            "high": row.get("high", ""),
            "low": row.get("low", ""),
            "close": row.get("close", ""),
            "volume": str(row.get("volume", "")).strip(),
            "amount": str(row.get("amount", "")).strip(),
        },
    }
    validation = validate_daily_values(normalized)
    if not validation.valid:
        normalized["row_status"] = "invalid"
    return normalized, {
        "missing_fields": list(validation.missing_fields),
        "malformed_fields": list(validation.malformed_fields),
    }


def _number(value):
    try:
        return float(value) if str(value).strip() else None
    except (TypeError, ValueError):
        return None


def _integer_like(value):
    number = _number(value)
    if number is None:
        return None
    if number < 0:
        return number
    return int(number) if number.is_integer() else number
