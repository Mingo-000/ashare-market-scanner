from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path

from ashare.collectors.preparation.suspension_calendar import (
    filter_staged_universe,
    suspensions_on,
)


class SuspensionCalendarTests(unittest.TestCase):
    def _write_universe(self, path: Path, rows: list[dict]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", newline="", encoding="utf-8-sig") as stream:
            writer = csv.DictWriter(stream, fieldnames=["code", "name", "board"])
            writer.writeheader()
            writer.writerows(rows)

    def test_official_suspension_effective_dates(self):
        on_1211 = suspensions_on("2026-12-11")
        self.assertIn("sh.603213", on_1211)
        self.assertIn("sz.301611", on_1211)
        self.assertNotIn("sz.301611", suspensions_on("2026-12-10"))
        self.assertNotIn("sh.603213", suspensions_on("2026-12-03"))
        self.assertNotIn("sh.688130", suspensions_on("2026-12-13"))
        self.assertIn("sh.688130", suspensions_on("2026-12-14"))
        self.assertNotIn("sh.688130", suspensions_on("2026-12-15"))

    def test_filter_staged_universe_updates_both_universe_views(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            snapshot = root / "universe" / "daily" / "2026-12-11"
            snapshot.mkdir(parents=True)
            (snapshot / "manifest.json").write_text(
                json.dumps({"as_of_date": "2026-12-11", "source": "fixture"}),
                encoding="utf-8",
            )
            (root / "universe" / "current_manifest.json").write_text(
                json.dumps({"as_of_date": "2026-12-11"}),
                encoding="utf-8",
            )
            rows_by_board = {
                "main_sh": [
                    {"code": "sh.603213", "name": "镇洋发展", "board": "main_sh"},
                    {"code": "sh.600000", "name": "浦发银行", "board": "main_sh"},
                ],
                "main_sz": [
                    {"code": "sz.000001", "name": "平安银行", "board": "main_sz"},
                ],
                "chinext": [
                    {"code": "sz.301611", "name": "珂玛科技", "board": "chinext"},
                    {"code": "sz.300750", "name": "宁德时代", "board": "chinext"},
                ],
                "star": [
                    {"code": "sh.688130", "name": "晶华微", "board": "star"},
                    {"code": "sh.688981", "name": "中芯国际", "board": "star"},
                ],
            }
            for board, rows in rows_by_board.items():
                self._write_universe(snapshot / f"{board}.csv", rows)
                self._write_universe(root / "boards" / board / "universe.csv", rows)

            result = filter_staged_universe(root, "2026-12-14", snapshot_date="2026-12-11")
            self.assertEqual(result["trade_date"], "2026-12-14")
            self.assertEqual(result["snapshot_date"], "2026-12-11")
            self.assertEqual(result["excluded_count"], 3)
            self.assertEqual(result["board_counts_after_filter"]["main_sh"], 1)
            self.assertEqual(result["board_counts_after_filter"]["chinext"], 1)
            self.assertEqual(result["board_counts_after_filter"]["star"], 1)
            self.assertEqual(
                [item["code"] for item in result["excluded_by_board"]["main_sh"]],
                ["sh.603213"],
            )
            self.assertEqual(
                [item["code"] for item in result["excluded_by_board"]["chinext"]],
                ["sz.301611"],
            )
            self.assertEqual(
                [item["code"] for item in result["excluded_by_board"]["star"]],
                ["sh.688130"],
            )

            for board, expected in (("main_sh", "sh.600000"), ("chinext", "sz.300750"), ("star", "sh.688981")):
                for path in (snapshot / f"{board}.csv", root / "boards" / board / "universe.csv"):
                    with path.open("r", newline="", encoding="utf-8-sig") as stream:
                        self.assertEqual([row["code"] for row in csv.DictReader(stream)], [expected])

            snapshot_manifest = json.loads((snapshot / "manifest.json").read_text(encoding="utf-8"))
            current_manifest = json.loads((root / "universe" / "current_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(snapshot_manifest["suspension_filter"]["excluded_count"], 3)
            self.assertEqual(current_manifest["suspension_filter"]["trade_date"], "2026-12-14")
            self.assertTrue((root / "universe" / "suspension_exclusions.json").is_file())

    def test_fallback_filter_preserves_raw_previous_day_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            snapshot = root / "universe" / "daily" / "2026-12-11"
            snapshot.mkdir(parents=True)
            (snapshot / "manifest.json").write_text(
                json.dumps({"as_of_date": "2026-12-11", "source": "BaoStock query_all_stock"}),
                encoding="utf-8",
            )
            rows_by_board = {
                "main_sh": [
                    {"code": "sh.603213", "name": "镇洋发展", "board": "main_sh"},
                    {"code": "sh.600000", "name": "浦发银行", "board": "main_sh"},
                ],
                "main_sz": [{"code": "sz.000001", "name": "平安银行", "board": "main_sz"}],
                "chinext": [
                    {"code": "sz.301611", "name": "珂玛科技", "board": "chinext"},
                    {"code": "sz.300750", "name": "宁德时代", "board": "chinext"},
                ],
                "star": [
                    {"code": "sh.688130", "name": "晶华微", "board": "star"},
                    {"code": "sh.688981", "name": "中芯国际", "board": "star"},
                ],
            }
            files = {}
            for board, rows in rows_by_board.items():
                self._write_universe(snapshot / f"{board}.csv", rows)
                self._write_universe(root / "boards" / board / "universe.csv", rows)
                files[board] = {
                    "path": f"boards/{board}/universe.csv",
                    "stock_count": len(rows),
                }
            (root / "universe" / "current_manifest.json").write_text(
                json.dumps({
                    "as_of_date": "2026-12-11",
                    "requested_trade_date": "2026-12-14",
                    "source": "BaoStock query_all_stock",
                    "files": files,
                }),
                encoding="utf-8",
            )

            result = filter_staged_universe(
                root, "2026-12-14", snapshot_date="2026-12-11", preserve_snapshot=True
            )
            self.assertEqual(result["excluded_count"], 3)
            # Raw dated source remains intact; only the current target-date view is filtered.
            for board, rows in rows_by_board.items():
                with (snapshot / f"{board}.csv").open("r", newline="", encoding="utf-8-sig") as stream:
                    self.assertEqual(len(list(csv.DictReader(stream))), len(rows))
            for board, code in (("main_sh", "sh.600000"), ("chinext", "sz.300750"), ("star", "sh.688981")):
                with (root / "boards" / board / "universe.csv").open("r", newline="", encoding="utf-8-sig") as stream:
                    self.assertEqual([row["code"] for row in csv.DictReader(stream)], [code])
            snapshot_manifest = json.loads((snapshot / "manifest.json").read_text(encoding="utf-8"))
            current_manifest = json.loads((root / "universe" / "current_manifest.json").read_text(encoding="utf-8"))
            self.assertNotIn("suspension_filter", snapshot_manifest)
            self.assertEqual(current_manifest["suspension_filter"]["trade_date"], "2026-12-14")
            self.assertEqual(current_manifest["files"]["main_sh"]["stock_count"], 1)

    def test_same_day_suspension_filter_preserves_existing_exclusion_audit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            snapshot = root / "universe" / "daily" / "2026-12-11"
            snapshot.mkdir(parents=True)
            previous = {
                "trade_date": "2026-12-11",
                "snapshot_date": "2026-12-11",
                "excluded_count": 1,
                "excluded_by_board": {"main_sh": [{"code": "sh.603213"}]},
                "board_counts_after_filter": {"main_sh": 1, "main_sz": 1, "chinext": 1, "star": 1},
            }
            (snapshot / "manifest.json").write_text(
                json.dumps({"as_of_date": "2026-12-11", "suspension_filter": previous}),
                encoding="utf-8",
            )
            (root / "universe" / "current_manifest.json").parent.mkdir(parents=True, exist_ok=True)
            rows_by_board = {
                "main_sh": [{"code": "sh.600000", "name": "浦发银行", "board": "main_sh"}],
                "main_sz": [{"code": "sz.000001", "name": "平安银行", "board": "main_sz"}],
                "chinext": [{"code": "sz.300750", "name": "宁德时代", "board": "chinext"}],
                "star": [{"code": "sh.688981", "name": "中芯国际", "board": "star"}],
            }
            for board, rows in rows_by_board.items():
                self._write_universe(snapshot / f"{board}.csv", rows)
                self._write_universe(root / "boards" / board / "universe.csv", rows)
            result = filter_staged_universe(root, "2026-12-11", snapshot_date="2026-12-11")
            self.assertEqual(result["excluded_count"], 1)
            saved = json.loads((root / "universe" / "suspension_exclusions.json").read_text())
            self.assertEqual(saved["excluded_count"], 1)

    def test_suspension_filter_is_date_bounded(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            snapshot = root / "universe" / "daily" / "2026-12-03"
            snapshot.mkdir(parents=True)
            (snapshot / "manifest.json").write_text(
                json.dumps({"as_of_date": "2026-12-03"}), encoding="utf-8"
            )
            (root / "universe" / "current_manifest.json").write_text(
                json.dumps({"as_of_date": "2026-12-03"}), encoding="utf-8"
            )
            for board in ("main_sh", "main_sz", "chinext", "star"):
                rows = [{"code": "sh.603213", "name": "镇洋发展", "board": board}]
                self._write_universe(snapshot / f"{board}.csv", rows)
                self._write_universe(root / "boards" / board / "universe.csv", rows)
            result = filter_staged_universe(root, "2026-12-03")
            self.assertEqual(result["excluded_count"], 0)
            self.assertEqual(result["board_counts_after_filter"]["main_sh"], 1)


if __name__ == "__main__":
    unittest.main()
