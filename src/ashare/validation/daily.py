"""Daily-row checks kept behavior-compatible with legacy fetch_board_history.py.

Do not add new rejection rules here without explicit approval and a separate
strategy/data-quality change request.
"""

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
    malformed_prices = set()

    for field in prices:
        raw = row.get(field)
        if raw is None or str(raw).strip() == "":
            missing.append(field)
            continue
        try:
            parsed[field] = float(raw)
            if parsed[field] <= 0:
                malformed.append(field)
                malformed_prices.add(field)
        except (TypeError, ValueError):
            malformed.append(field)
            malformed_prices.add(field)

    status = str(row.get("tradestatus", "")).strip()

    # Preserve the legacy ordering and rule: only confirmed suspended rows
    # with all four valid OHLC values are checked for exact OHLC equality.
    if (
        status == "0"
        and len(parsed) == 4
        and not malformed_prices
        and len(set(parsed.values())) != 1
    ):
        malformed.append("suspended_ohlc_not_identical")

    for field in ("volume", "amount"):
        raw = row.get(field)
        if raw is None or str(raw).strip() == "":
            missing.append(field)
            continue
        try:
            if float(raw) < 0:
                malformed.append(field)
        except (TypeError, ValueError):
            malformed.append(field)

    if status not in ("0", "1"):
        malformed.append("tradestatus")

    return DailyValidationResult(
        valid=not missing and not malformed,
        missing_fields=tuple(sorted(set(missing))),
        malformed_fields=tuple(malformed),
    )
