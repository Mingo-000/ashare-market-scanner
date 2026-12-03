"""Pure trading-calendar selection extracted from legacy fetch_board_history.py."""


ALLOWED_HISTORY_DAYS = (1, 10, 11, 60)


def select_completed_trading_dates(calendar_rows, session_cutoff: str, history_days: int):
    """Select the legacy trailing completed sessions without reordering source rows."""
    days = []
    for row in calendar_rows:
        if (
            row.get("is_trading_day") == "1"
            and row.get("calendar_date", "") <= session_cutoff
        ):
            days.append(row["calendar_date"])

    if history_days not in ALLOWED_HISTORY_DAYS:
        raise RuntimeError(
            "HISTORY_DAYS must be 1, 10, 11, or 60, got " + str(history_days)
        )

    dates = days[-history_days:]
    if len(dates) != history_days:
        raise RuntimeError(
            "Need " + str(history_days) + " completed sessions, got " + str(len(dates))
        )
    return dates
