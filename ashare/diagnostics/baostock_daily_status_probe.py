"""Read-only live BaoStock schema/status probe; never writes market or stock assets."""
from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from ashare.providers.baostock_concurrency import login_with_slot, logout_with_slot
from ashare.universe.historical_status import (
    NORMAL, SUSPENDED, NOT_LISTED, DELISTED, UNKNOWN,
    classify_historical_status, validate_all_stock_fields,
    validate_daily_fields, validate_stock_basic_fields,
)
from ashare.universe.rules import BOARDS, board_for

BJ = timezone(timedelta(hours=8))
DEFAULT_DATES = (
    "2026-12-07", "2026-12-08", "2026-12-09", "2026-12-10", "2026-12-11",
)
DAILY_FIELDS = (
    "date,code,open,high,low,close,preclose,volume,amount,"
    "adjustflag,turn,tradestatus,pctChg,isST"
)


def _read(query):
    rows = []
    while query.next():
        rows.append(dict(zip(query.fields, query.get_row_data())))
    if query.error_code != "0":
        raise RuntimeError(query.error_msg)
    return rows


def probe_baostock_daily_status(trade_dates=DEFAULT_DATES, api=None):
    """Query metadata/calendar-status and one history sample per selected code."""
    if api is None:
        import baostock as api

    login, slot = login_with_slot(api)
    if login.error_code != "0":
        raise RuntimeError("BaoStock login failed: " + login.error_msg)
    try:
        calendar_query = api.query_trade_dates(
            start_date=min(trade_dates), end_date=max(trade_dates)
        )
        if calendar_query.error_code != "0":
            raise RuntimeError("query_trade_dates failed: " + calendar_query.error_msg)
        required_calendar = {"calendar_date", "is_trading_day"}
        missing_calendar = sorted(required_calendar.difference(calendar_query.fields))
        if missing_calendar:
            raise RuntimeError("BaoStock trade-calendar schema missing: " + ",".join(missing_calendar))
        calendar_rows = _read(calendar_query)
        trading_dates = sorted(
            row["calendar_date"] for row in calendar_rows
            if row.get("is_trading_day") == "1"
        )

        basic_query = api.query_stock_basic()
        if basic_query.error_code != "0":
            raise RuntimeError("query_stock_basic failed: " + basic_query.error_msg)
        validate_stock_basic_fields(list(basic_query.fields))
        basic_rows = _read(basic_query)
        basic_by_code = {
            row["code"]: row for row in basic_rows
            if row.get("code") and row.get("type") == "1" and board_for(row["code"]) in BOARDS
        }

        daily_universes = {}
        for day in trade_dates:
            query = api.query_all_stock(day=day)
            if query.error_code != "0":
                raise RuntimeError(f"query_all_stock failed for {day}: " + query.error_msg)
            validate_all_stock_fields(list(query.fields))
            daily_universes[day] = {row["code"]: row for row in _read(query) if row.get("code")}

        counts = {board: {day: {state: 0 for state in
                  (NORMAL, SUSPENDED, NOT_LISTED, DELISTED, UNKNOWN)}
                  for day in trade_dates} for board in BOARDS}
        samples = {}
        for board in BOARDS:
            for day in trade_dates:
                daily = daily_universes[day]
                for code, basic in basic_by_code.items():
                    if board_for(code) != board:
                        continue
                    state = classify_historical_status(day, basic, daily.get(code))
                    counts[board][day][state] += 1
                    sample_key = (board, state)
                    if state in (NORMAL, SUSPENDED, NOT_LISTED, DELISTED, UNKNOWN):
                        samples.setdefault(sample_key, code)

        selected_codes = sorted(set(samples.values()))
        history_samples = {}
        read_counts = defaultdict(int)
        for code in selected_codes:
            query = api.query_history_k_data_plus(
                code, DAILY_FIELDS, min(trade_dates), max(trade_dates),
                frequency="d", adjustflag="3",
            )
            read_counts[code] += 1
            if query.error_code != "0":
                history_samples[code] = {"error": query.error_msg}
                continue
            validate_daily_fields(list(query.fields))
            rows = _read(query)
            sample_rows = {
                row.get("date"): row for row in rows if row.get("date") in trade_dates
            }
            board = board_for(code)
            crosscheck = []
            for day in trade_dates:
                historical_state = classify_historical_status(
                    day, basic_by_code.get(code), daily_universes[day].get(code)
                )
                history_row = sample_rows.get(day)
                observed_status = (
                    (history_row.get("tradestatus") or "").strip()
                    if history_row else None
                )
                expected_status = (
                    "1" if historical_state == NORMAL
                    else "0" if historical_state == SUSPENDED
                    else None
                )
                crosscheck.append({
                    "date": day,
                    "historical_state": historical_state,
                    "query_all_stock_tradeStatus": (
                        (daily_universes[day].get(code) or {}).get("tradeStatus")
                    ),
                    "query_history_tradestatus": observed_status,
                    "result": (
                        "MATCH" if expected_status is not None and observed_status == expected_status
                        else "NO_HISTORY_ROW" if expected_status is not None and observed_status is None
                        else "MISMATCH" if expected_status is not None
                        else "NOT_COMPARABLE"
                    ),
                })
            history_samples[code] = {
                "board": board,
                "fields": list(query.fields),
                "rows": [row for row in rows if row.get("date") in trade_dates],
                "tradestatus_values": sorted({
                    row.get("tradestatus", "") for row in rows if row.get("date") in trade_dates
                }),
                "status_crosscheck": crosscheck,
            }

        return {
            "status": "READ_ONLY_PROBE_COMPLETE",
            "source": "BaoStock",
            "queried_at_beijing": datetime.now(BJ).isoformat(),
            "trade_dates": list(trade_dates),
            "calendar_trading_dates": trading_dates,
            "all_requested_dates_are_trading_days": set(trade_dates).issubset(set(trading_dates)),
            "stock_basic_fields": list(basic_query.fields),
            "all_stock_fields_by_date": {
                day: list(next(iter(daily_universes[day].values())).keys())
                if daily_universes[day] else []
                for day in trade_dates
            },
            "historical_status_counts": counts,
            "selected_sample_codes": {
                f"{board}:{state}": code for (board, state), code in samples.items()
            },
            "history_samples": history_samples,
            "history_read_counts": dict(read_counts),
            "writes_performed": False,
        }
    finally:
        try:
            logout_with_slot(api, slot)
        except Exception:
            pass


def main():
    result = probe_baostock_daily_status()
    print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
