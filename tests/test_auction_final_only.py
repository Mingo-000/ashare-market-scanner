import pandas as pd

from collect_daily_auction import normalize_auction_rows


def test_only_0925_final_auction_row_is_kept():
    frame = pd.DataFrame([
        {"时间": "2026-12-03 09:24:00", "成交价": 10.0, "成交量": 100},
        {"时间": "2026-12-03 09:25:00", "成交价": 10.2, "成交量": 1500},
        {"时间": "2026-12-03 09:26:00", "成交价": 10.3, "成交量": 200},
    ])
    stock = {"board": "main_sh", "code": "600001", "name": "测试股"}
    rows, audit = normalize_auction_rows(
        frame, stock, "2026-12-03", "2026-12-03T09:26:10+08:00"
    )
    assert len(rows) == 1
    assert rows.iloc[0]["auction_result_time"] == "09:25"
    assert rows.iloc[0]["成交价"] == 10.2
    assert rows.iloc[0]["成交量"] == 1500
    assert audit["status"] == "complete"


def test_missing_0925_row_is_reported_not_substituted():
    frame = pd.DataFrame([
        {"时间": "2026-12-03 09:24:00", "成交价": 10.0, "成交量": 100},
        {"时间": "2026-12-03 09:26:00", "成交价": 10.3, "成交量": 200},
    ])
    stock = {"board": "main_sz", "code": "000001", "name": "测试股"}
    rows, audit = normalize_auction_rows(
        frame, stock, "2026-12-03", "2026-12-03T09:26:10+08:00"
    )
    assert rows.empty
    assert audit["status"] == "missing_0925_final_match"
