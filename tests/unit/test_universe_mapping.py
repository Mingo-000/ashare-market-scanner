import sys
import types
import unittest
from datetime import date
from unittest.mock import patch

# Board mapping is deterministic and has no live data dependency.
sys.modules.setdefault("baostock", types.ModuleType("baostock"))

from ashare.collectors.preparation import universe
from ashare.universe.refresh import board_for


class _Query:
    fields = ["code", "code_name", "tradeStatus"]
    error_code = "0"
    error_msg = ""

    def __init__(self, rows):
        self.rows = rows
        self.index = -1

    def next(self):
        self.index += 1
        return self.index < len(self.rows)

    def get_row_data(self):
        row = self.rows[self.index]
        return [row.get(field, "") for field in self.fields]


class BoardMappingTests(unittest.TestCase):
    def test_maps_all_four_supported_boards(self):
        self.assertEqual(board_for("sh.600000"), "main_sh")
        self.assertEqual(board_for("sz.000001"), "main_sz")
        self.assertEqual(board_for("sz.300750"), "chinext")
        self.assertEqual(board_for("sh.688001"), "star")

    def test_rejects_unrelated_or_invalid_codes(self):
        self.assertIsNone(board_for("bj.430047"))
        self.assertIsNone(board_for("sh.000001"))
        self.assertIsNone(board_for("sz.600000"))
        self.assertIsNone(board_for("not-a-code"))

    def test_universe_does_not_filter_stocks_by_trade_status(self):
        rows = [
            {"code": "sh.600001", "code_name": "正常沪市股", "tradeStatus": "1"},
            {"code": "sh.600002", "code_name": "停牌沪市股", "tradeStatus": "0"},
            {"code": "sz.000001", "code_name": "正常深市股", "tradeStatus": "1"},
            {"code": "sz.300001", "code_name": "正常创业板股", "tradeStatus": "1"},
            {"code": "sh.688001", "code_name": "正常科创板股", "tradeStatus": "1"},
        ]
        minimums = {"main_sh": 1, "main_sz": 1, "chinext": 1, "star": 1}
        with patch.object(universe.bs, "query_all_stock", return_value=_Query(rows), create=True), \
             patch.dict(universe.MINIMUMS, minimums):
            pools = universe.fetch_all(date(2026, 12, 12))
        self.assertIn("sh.600002", {item["code"] for item in pools["main_sh"]})


if __name__ == "__main__":
    unittest.main()
