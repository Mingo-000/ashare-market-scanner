import csv
import json
import sys
import tempfile
import types
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace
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


    def test_refresh_reuses_verified_same_day_snapshot_without_refetching(self):
        target = date(2026, 12, 11)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            snapshot = root / "universe" / "daily" / target.isoformat()
            snapshot.mkdir(parents=True)
            rows_by_board = {
                "main_sh": [{"code": "sh.600001", "name": "沪市样本", "board": "main_sh"}],
                "main_sz": [{"code": "sz.000001", "name": "深市样本", "board": "main_sz"}],
                "chinext": [{"code": "sz.300001", "name": "创业板样本", "board": "chinext"}],
                "star": [{"code": "sh.688001", "name": "科创板样本", "board": "star"}],
            }
            for board, rows in rows_by_board.items():
                with (snapshot / f"{board}.csv").open("w", newline="", encoding="utf-8-sig") as stream:
                    writer = csv.DictWriter(stream, fieldnames=universe.FIELDS)
                    writer.writeheader()
                    writer.writerows(rows)
            manifest = {
                "as_of_date": target.isoformat(),
                "source": "BaoStock query_all_stock",
                "files": {
                    board: {"path": f"universe/daily/{target.isoformat()}/{board}.csv",
                            "stock_count": len(rows)}
                    for board, rows in rows_by_board.items()
                },
            }
            (snapshot / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            login = SimpleNamespace(error_code="0", error_msg="")
            with patch.object(universe, "MINIMUMS", {board: 1 for board in universe.BOARDS}), \
                 patch.object(universe, "data_root", return_value=root), \
                 patch.object(universe, "login_with_slot", return_value=(login, "slot")), \
                 patch.object(universe, "logout_with_slot"), \
                 patch.object(universe, "resolve_as_of", return_value=target), \
                 patch.object(universe, "fetch_all", side_effect=AssertionError("must reuse snapshot")):
                result = universe.refresh(as_of_date=target)

            self.assertEqual(result["status"], "ALREADY_EXISTS")
            for board, rows in rows_by_board.items():
                current = root / "boards" / board / "universe.csv"
                with current.open("r", newline="", encoding="utf-8-sig") as stream:
                    self.assertEqual(list(csv.DictReader(stream)), rows)
            current_manifest = json.loads((root / "universe" / "current_manifest.json").read_text())
            self.assertEqual(current_manifest["as_of_date"], target.isoformat())

    def test_refresh_collects_and_persists_missing_same_day_snapshot(self):
        target = date(2026, 12, 11)
        pools = {
            "main_sh": [{"code": "sh.600001", "name": "沪市样本", "board": "main_sh"}],
            "main_sz": [{"code": "sz.000001", "name": "深市样本", "board": "main_sz"}],
            "chinext": [{"code": "sz.300001", "name": "创业板样本", "board": "chinext"}],
            "star": [{"code": "sh.688001", "name": "科创板样本", "board": "star"}],
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            login = SimpleNamespace(error_code="0", error_msg="")
            with patch.object(universe, "MINIMUMS", {board: 1 for board in universe.BOARDS}), \
                 patch.object(universe, "data_root", return_value=root), \
                 patch.object(universe, "login_with_slot", return_value=(login, "slot")), \
                 patch.object(universe, "logout_with_slot"), \
                 patch.object(universe, "resolve_as_of", return_value=target), \
                 patch.object(universe, "fetch_all", return_value=pools) as fetch:
                result = universe.refresh(as_of_date=target)

            self.assertEqual(result["status"], "SUCCESS")
            fetch.assert_called_once_with(target)
            snapshot = root / "universe" / "daily" / target.isoformat()
            manifest = json.loads((snapshot / "manifest.json").read_text())
            self.assertEqual(manifest["as_of_date"], target.isoformat())
            for board in universe.BOARDS:
                self.assertTrue((snapshot / f"{board}.csv").is_file())
                self.assertTrue((root / "boards" / board / "universe.csv").is_file())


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
