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
    error_code = "0"
    error_msg = ""

    def __init__(self, rows):
        self.rows = rows
        self.fields = list(rows[0]) if rows else ["code", "code_name"]
        self.index = -1

    def next(self):
        self.index += 1
        return self.index < len(self.rows)

    def get_row_data(self):
        row = self.rows[self.index]
        return [row.get(field, "") for field in self.fields]


class BoardMappingTests(unittest.TestCase):
    def test_previous_trading_day_uses_calendar_not_calendar_day_subtraction(self):
        calendar = _Query([
            {"calendar_date": "2026-12-11", "is_trading_day": "1"},
            {"calendar_date": "2026-12-12", "is_trading_day": "0"},
            {"calendar_date": "2026-12-13", "is_trading_day": "0"},
        ])
        with patch.object(universe.bs, "query_trade_dates", return_value=calendar, create=True):
            self.assertEqual(
                universe.resolve_previous_trading_day(date(2026, 12, 14)),
                date(2026, 12, 11),
            )

    def test_empty_same_day_baostock_result_is_marked_not_published(self):
        basic = _Query([{
            "code": "sh.600001", "code_name": "样本", "ipoDate": "2000-01-01",
            "outDate": "", "type": "1", "status": "1",
        }])
        with patch.object(universe.bs, "query_stock_basic", return_value=basic, create=True), \
             patch.object(universe.bs, "query_all_stock", return_value=_Query([]), create=True):
            with self.assertRaises(universe.UniverseNotPublishedError):
                universe.fetch_all(date(2026, 12, 14))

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

    def test_reuses_verified_same_day_baostock_snapshot(self):
        import csv
        import json
        import tempfile
        from pathlib import Path

        boards = {
            "main_sh": ("sh.600001", "沪市样本"),
            "main_sz": ("sz.000001", "深市样本"),
            "chinext": ("sz.300001", "创业板样本"),
            "star": ("sh.688001", "科创板样本"),
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            snapshot = root / "universe" / "daily" / "2026-12-14"
            snapshot.mkdir(parents=True)
            for board, (code, name) in boards.items():
                with (snapshot / f"{board}.csv").open("w", newline="", encoding="utf-8-sig") as stream:
                    writer = csv.DictWriter(stream, fieldnames=["code", "name", "board"])
                    writer.writeheader()
                    writer.writerow({"code": code, "name": name, "board": board})
            manifest = {
                "as_of_date": "2026-12-14",
                "collected_at_beijing": "2026-12-14T15:30:00+08:00",
                "source": "BaoStock query_all_stock",
                "files": {board: {"stock_count": 1} for board in boards},
            }
            (snapshot / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            minimums = {board: 1 for board in boards}
            with patch.dict(universe.MINIMUMS, minimums), \
                 patch.object(universe, "universe_path", side_effect=lambda board: root / "boards" / board / "universe.csv"):
                result = universe._reuse_snapshot(root, date(2026, 12, 14))
            self.assertEqual(result["status"], "ALREADY_EXISTS")
            self.assertEqual(result["source"], "BaoStock query_all_stock")
            self.assertEqual(result["boards"], {board: 1 for board in boards})
            self.assertTrue((root / "universe" / "current_manifest.json").is_file())

    def test_universe_includes_all_valid_board_stocks(self):
        rows = [
            {"code": "sh.600001", "code_name": "沪市样本一"},
            {"code": "sh.600002", "code_name": "沪市样本二"},
            {"code": "sz.000001", "code_name": "深市样本"},
            {"code": "sz.300001", "code_name": "创业板样本"},
            {"code": "sh.688001", "code_name": "科创板样本"},
            {"code": "sh.600003", "code_name": "已退市样本"},
        ]
        basic_rows = [
            {"code": row["code"], "code_name": row["code_name"], "ipoDate": "2000-01-01",
             "outDate": "2026-12-01" if row["code"] == "sh.600003" else "",
             "type": "1", "status": "0" if row["code"] == "sh.600003" else "1"}
            for row in rows
        ]
        minimums = {"main_sh": 1, "main_sz": 1, "chinext": 1, "star": 1}
        with patch.object(universe.bs, "query_all_stock", return_value=_Query(rows), create=True), \
             patch.object(universe.bs, "query_stock_basic", return_value=_Query(basic_rows), create=True), \
             patch.dict(universe.MINIMUMS, minimums):
            pools = universe.fetch_all(date(2026, 12, 12))
        self.assertEqual({item["code"] for item in pools["main_sh"]}, {"sh.600001", "sh.600002"})
        self.assertNotIn("sh.600003", {item["code"] for item in pools["main_sh"]})
        self.assertEqual(len(pools["main_sz"]), 1)
        self.assertEqual(len(pools["chinext"]), 1)
        self.assertEqual(len(pools["star"]), 1)


    def test_historical_universe_uses_as_of_out_date_not_current_status(self):
        rows = [
            {"code": "sh.688496", "code_name": "科创历史样本"},
            {"code": "sh.600004", "code_name": "沪市历史退市样本"},
            {"code": "sz.000002", "code_name": "深市样本"},
            {"code": "sz.300002", "code_name": "创业板样本"},
            {"code": "sh.688002", "code_name": "科创板样本"},
        ]
        basic_rows = [
            {"code": "sh.688496", "code_name": "科创历史样本", "ipoDate": "2021-01-01",
             "outDate": "2025-01-01", "type": "1", "status": "1"},
            {"code": "sh.600004", "code_name": "沪市历史退市样本", "ipoDate": "2000-01-01",
             "outDate": "2026-12-20", "type": "1", "status": "0"},
            {"code": "sz.000002", "code_name": "深市样本", "ipoDate": "2000-01-01",
             "outDate": "", "type": "1", "status": "1"},
            {"code": "sz.300002", "code_name": "创业板样本", "ipoDate": "2000-01-01",
             "outDate": "", "type": "1", "status": "1"},
            {"code": "sh.688002", "code_name": "科创板样本", "ipoDate": "2020-01-01",
             "outDate": "", "type": "1", "status": "1"},
        ]
        minimums = {"main_sh": 1, "main_sz": 1, "chinext": 1, "star": 1}
        with patch.object(universe.bs, "query_all_stock", return_value=_Query(rows), create=True), \
             patch.object(universe.bs, "query_stock_basic", return_value=_Query(basic_rows), create=True), \
             patch.dict(universe.MINIMUMS, minimums):
            pools = universe.fetch_all(date(2026, 12, 9))
        self.assertIn("sh.688496", {item["code"] for item in pools["star"]})
        self.assertIn("sh.600004", {item["code"] for item in pools["main_sh"]})


if __name__ == "__main__":
    unittest.main()
