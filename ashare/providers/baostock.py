"""Small BaoStock adapter for the authoritative trading calendar."""
from __future__ import annotations


def get_trade_dates(start_date: str, end_date: str, api=None) -> list[str]:
    """Return BaoStock trading dates for the requested inclusive date range."""
    if api is None:
        import baostock as api

    login = api.login()
    if login.error_code != "0":
        raise RuntimeError("BaoStock login failed: " + login.error_msg)
    try:
        query = api.query_trade_dates(start_date=start_date, end_date=end_date)
        if query.error_code != "0":
            raise RuntimeError("BaoStock trading calendar failed: " + query.error_msg)
        dates = []
        while query.next():
            row = dict(zip(query.fields, query.get_row_data()))
            if row.get("is_trading_day") == "1":
                dates.append(row.get("calendar_date", ""))
        if query.error_code != "0":
            raise RuntimeError("BaoStock trading calendar failed: " + query.error_msg)
        return [date for date in dates if date]
    finally:
        try:
            api.logout()
        except Exception:
            pass
