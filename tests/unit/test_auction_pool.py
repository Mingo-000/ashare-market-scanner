"""Offline tests for previous-session main-board closing-limit-up pool selection."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from ashare.collectors.auction import (
    _is_limit_close, _main_board_limit_price, load_prior_limit_up_pool,
)


TRADE_DATE = "2026-12-09"
DATES = pd.date_range("2026-12-01", periods=6, freq="B")


def stock_rows(code, name, *, sessions=6, status="1", volume=1000):
    rows = []
    for i, date in enumerate(DATES[:sessions]):
        close = 10.0 if i < sessions - 1 else 11.0
        rows.append({
            "date": date.strftime("%Y-%m-%d"), "code": code, "name": name,
            "open": close, "high": close, "low": close, "close": close,
            "preclose": 10.0, "volume": volume, "tradestatus": status, "isST": "0",
        })
    return rows


class PriorLimitUpPoolTests(unittest.TestCase):
    def test_only_previous_session_main_board_closing_limit_ups_are_selected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sh = root / "boards" / "main_sh" / "daily"
            sz = root / "boards" / "main_sz" / "daily"
            sh.mkdir(parents=True)
            sz.mkdir(parents=True)
            sh_rows = []
            sh_rows += stock_rows("sh.600001", "普通沪市股")
            sh_rows += stock_rows("sh.600002", "ST风险股")
            sh_rows += stock_rows("sh.600003", "退市整理股")
            sh_rows += stock_rows("sh.600004", "停牌股", status="0", volume=0)
            sh_rows += stock_rows("sh.600005", "零成交股", volume=0)
            sh_rows += stock_rows("sh.600006", "上市未满六个交易日", sessions=5)
            # CSV numeric inference may turn integer flags into floats (1.0/0.0).
            float_flag_active = stock_rows("sh.600008", "数值型正常交易标记", status=1.0)
            for row in float_flag_active:
                row["isST"] = 0.0
            sh_rows += float_flag_active
            float_flag_st = stock_rows("sh.600009", "数值型ST标记", status=1.0)
            for row in float_flag_st:
                row["isST"] = 1.0
            sh_rows += float_flag_st
            sh_rows += stock_rows("sz.000007", "代码板块不匹配")
            pd.DataFrame(sh_rows).to_csv(sh / "history.csv", index=False, encoding="utf-8-sig")
            pd.DataFrame(stock_rows("sz.000001", "普通深市股")).to_csv(
                sz / "history.csv", index=False, encoding="utf-8-sig"
            )
            with patch("ashare.collectors.auction.DATA_ROOT", root):
                pool, dates = load_prior_limit_up_pool(TRADE_DATE)
        self.assertEqual(dates, {"main_sh": DATES[-1].strftime("%Y-%m-%d"),
                                 "main_sz": DATES[-1].strftime("%Y-%m-%d")})
        self.assertEqual({(x["board"], x["code"]) for x in pool},
                         {("main_sh", "600001"), ("main_sh", "600008"), ("main_sz", "000001")})
        self.assertTrue(all(x["signal_date"] == DATES[-1].strftime("%Y-%m-%d") for x in pool))
        self.assertTrue(all(x["limit_price"] == 11.0 for x in pool))
        self.assertTrue(all(x["previous_close"] == 11.0 for x in pool))
        self.assertTrue(all(x["limit_reference_close"] == 10.0 for x in pool))
        self.assertTrue(all(x["previous_volume_shares"] == 1000 for x in pool))

    def test_ex_right_signal_uses_exchange_preclose_not_prior_raw_close(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for board, code in (("main_sh", "sh.600001"), ("main_sz", "sz.000001")):
                daily = root / "boards" / board / "daily"
                daily.mkdir(parents=True)
                rows = stock_rows(code, "除权测试股")
                rows[-1]["preclose"] = 8.50
                rows[-1]["close"] = 9.35
                rows[-1]["volume"] = 1500
                pd.DataFrame(rows).to_csv(daily / "history.csv", index=False, encoding="utf-8-sig")
            with patch("ashare.collectors.auction.DATA_ROOT", root):
                pool, _ = load_prior_limit_up_pool(TRADE_DATE)
        self.assertEqual(len(pool), 2)
        for item in pool:
            self.assertEqual(item["previous_close"], 9.35)
            self.assertEqual(item["limit_reference_close"], 8.50)
            self.assertEqual(item["prior_bar_close"], 10.0)
            self.assertEqual(item["previous_volume_shares"], 1500)
            self.assertEqual(item["signal_close"], 9.35)
            self.assertEqual(item["limit_price"], 9.35)

    def test_missing_exchange_preclose_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for board, code in (("main_sh", "sh.600001"), ("main_sz", "sz.000001")):
                daily = root / "boards" / board / "daily"
                daily.mkdir(parents=True)
                rows = stock_rows(code, "缺少前收盘参考价")
                rows[-1].pop("preclose")
                pd.DataFrame(rows).to_csv(daily / "history.csv", index=False, encoding="utf-8-sig")
            with patch("ashare.collectors.auction.DATA_ROOT", root):
                with self.assertRaisesRegex(RuntimeError, "preclose reference price"):
                    load_prior_limit_up_pool(TRADE_DATE)
    def test_exchange_limit_price_rounding_and_minimum_tick(self):
        # 10.05 * 1.10 = 11.055; exchange rule rounds half-up to 11.06.
        self.assertEqual(_main_board_limit_price(10.05), 11.06)
        # When rounding would leave less than one tick from previous close,
        # the exchange rule requires at least one minimum price increment.
        self.assertEqual(_main_board_limit_price(0.01), 0.02)

    def test_limit_up_close_tolerance_does_not_admit_adjacent_cent(self):
        self.assertTrue(_is_limit_close(11.06, 11.06))
        self.assertFalse(_is_limit_close(11.05, 11.06))
        self.assertFalse(_is_limit_close(11.07, 11.06))

    def test_board_code_normalization_rejects_wrong_exchange_suffix(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for board, code in (("main_sh", "600001.SZ"), ("main_sz", "000001.SH")):
                daily = root / "boards" / board / "daily"
                daily.mkdir(parents=True)
                pd.DataFrame(stock_rows(code, "代码后缀不匹配")).to_csv(
                    daily / "history.csv", index=False, encoding="utf-8-sig"
                )
            with patch("ashare.collectors.auction.DATA_ROOT", root):
                pool, _ = load_prior_limit_up_pool(TRADE_DATE)
        self.assertEqual(pool, [])


if __name__ == "__main__":
    unittest.main()
