"""Read-only quality checks over normalized records."""
from __future__ import annotations
import math
from collections import Counter
from datetime import date
from typing import Any, Iterable, Mapping, Sequence
NUMERIC_FIELDS = ("open", "high", "low", "close", "volume")
def _number(value: Any):
    try:
        number = float(value)
        return number if math.isfinite(number) else None
    except (TypeError, ValueError): return None
def _valid_date(value: Any) -> bool:
    try: date.fromisoformat(str(value)[:10]); return True
    except (TypeError, ValueError): return False
def inspect_daily_records(records: Iterable[Mapping[str, Any]], *, required_fields: Sequence[str] = ("date", "code", *NUMERIC_FIELDS)) -> dict[str, Any]:
    rows = [dict(row) for row in records]
    missing = sorted(field for field in required_fields if any(field not in row for row in rows))
    invalid_numeric = Counter(); seen = set(); duplicates = blank = invalid_dates = invalid_ohlc = 0
    dates = []; codes = set()
    for row in rows:
        code, day = str(row.get("code", "")).strip(), str(row.get("date", ""))[:10]
        blank += int(not code or not day)
        if not _valid_date(day): invalid_dates += 1
        else: dates.append(day)
        if code: codes.add(code)
        key = (code, day)
        if code and day and key in seen: duplicates += 1
        seen.add(key)
        values = {key: _number(row.get(key)) for key in NUMERIC_FIELDS}
        for key, value in values.items():
            if value is None: invalid_numeric[key] += 1
        if all(values[k] is not None for k in ("open", "high", "low", "close")):
            if values["high"] < max(values["open"], values["close"], values["low"]) or values["low"] > min(values["open"], values["close"], values["high"]): invalid_ohlc += 1
    return {"record_count": len(rows), "stock_count": len(codes), "date_min": min(dates) if dates else None, "date_max": max(dates) if dates else None, "missing_required_fields": missing, "blank_code_or_date_rows": blank, "invalid_date_rows": invalid_dates, "duplicate_code_date_rows": duplicates, "invalid_numeric_counts": dict(sorted(invalid_numeric.items())), "invalid_ohlc_rows": invalid_ohlc, "read_only": True, "rows_modified": 0}
