"""Row-level validation for normalized daily stock bars."""

from dataclasses import dataclass


@dataclass(frozen=True)
class DailyValidationResult:
    valid: bool
    missing_fields: tuple[str, ...]
    malformed_fields: tuple[str, ...]


def validate_daily_values(row: dict) -> DailyValidationResult:
    missing = []
    malformed = []
    prices = ("open", "high", "low", "close")
    parsed = {}
    for field in prices:
        raw = row.get(field)
        if raw is None or str(raw).strip() == "":
            missing.append(field)
            continue
        try:
            parsed[field] = float(raw)
            if parsed[field] <= 0:
                malformed.append(field)
        except (TypeError, ValueError):
            malformed.append(field)

    for field in ("volume", "amount"):
        raw = row.get(field)
        if raw is None or str(raw).strip() == "":
            missing.append(field)
            continue
        try:
            numeric_value = float(raw)
            if numeric_value < 0:
                malformed.append(field)
            if field == "volume" and not numeric_value.is_integer():
                malformed.append(field)
        except (TypeError, ValueError):
            malformed.append(field)

    status = str(row.get("tradestatus", "")).strip()
    if status not in ("0", "1"):
        malformed.append("tradestatus")

    if len(parsed) == 4:
        if parsed["high"] < max(parsed["open"], parsed["close"], parsed["low"]):
            malformed.append("high")
        if parsed["low"] > min(parsed["open"], parsed["close"], parsed["high"]):
            malformed.append("low")

    return DailyValidationResult(
        valid=not missing and not malformed,
        missing_fields=tuple(sorted(set(missing))),
        malformed_fields=tuple(sorted(set(malformed))),
    )
