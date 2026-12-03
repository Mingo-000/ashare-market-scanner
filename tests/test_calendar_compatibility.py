from datetime import date, timedelta

import pytest

from ashare.collectors.calendar import (
    ALLOWED_HISTORY_DAYS,
    select_completed_trading_dates,
)


def _calendar_rows(count):
    start = date(2026, 1, 1)
    return [
        {
            "calendar_date": (start + timedelta(days=offset)).isoformat(),
            "is_trading_day": "1",
        }
        for offset in range(count)
    ]


@pytest.mark.parametrize("history_days", ALLOWED_HISTORY_DAYS)
def test_calendar_selection_returns_requested_trailing_sessions(history_days):
    rows = _calendar_rows(60)
    selected = select_completed_trading_dates(
        rows, "2026-12-31", history_days
    )
    assert selected == [row["calendar_date"] for row in rows][-history_days:]


def test_calendar_selection_excludes_nontrading_and_after_cutoff_rows():
    rows = [
        {"calendar_date": "2026-12-01", "is_trading_day": "1"},
        {"calendar_date": "2026-12-02", "is_trading_day": "0"},
        {"calendar_date": "2026-12-03", "is_trading_day": "1"},
    ]
    assert select_completed_trading_dates(rows, "2026-12-02", 1) == [
        "2026-12-01"
    ]


def test_calendar_selection_preserves_source_order_without_sorting():
    rows = [
        {"calendar_date": "2026-12-03", "is_trading_day": "1"},
        {"calendar_date": "2026-12-01", "is_trading_day": "1"},
    ]
    assert select_completed_trading_dates(rows, "2026-12-31", 1) == [
        "2026-12-01"
    ]


def test_calendar_selection_preserves_legacy_invalid_history_error():
    with pytest.raises(RuntimeError) as exc:
        select_completed_trading_dates(_calendar_rows(60), "2026-12-31", 5)
    assert str(exc.value) == "HISTORY_DAYS must be 1, 10, 11, or 60, got 5"


def test_calendar_selection_preserves_legacy_insufficient_sessions_error():
    with pytest.raises(RuntimeError) as exc:
        select_completed_trading_dates(_calendar_rows(3), "2026-12-31", 10)
    assert str(exc.value) == "Need 10 completed sessions, got 3"
