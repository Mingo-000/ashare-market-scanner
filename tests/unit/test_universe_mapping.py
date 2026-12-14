import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from ashare.collectors.preparation import universe
from ashare.universe.rules import BOARDS, board_for


def quote_line(market, digits, name, day):
    fields = [""] * 31
    fields[1] = name
    fields[2] = digits
    fields[30] = day.replace("-", "") + "153000"
    return 'v_' + market + digits + '="' + "~".join(fields) + '";'


class TencentUniverseTests(unittest.TestCase):
    def test_board_mapping(self):
        self.assertEqual(board_for("sh.600000"), "main_sh")
        self.assertEqual(board_for("sz.000001"), "main_sz")
        self.assertEqual(board_for("sz.300750"), "chinext")
        self.assertEqual(board_for("sh.688001"), "star")
        self.assertIsNone(board_for("bj.830799"))

    def test_no_baostock_dependency(self):
        source = Path(universe.__file__).read_text(encoding="utf-8")
        self.assertNotIn("import baostock", source)
        self.assertNotIn("providers.baostock", source)

    def test_parse_tencent_quotes_into_four_boards_and_filter_st(self):
        day = "2026-12-14"
        raw = "\n".join([
            quote_line("sh", "600001", "沪市样本", day),
            quote_line("sz", "000001", "深市样本", day),
            quote_line("sz", "300001", "创业板样本", day),
            quote_line("sh", "688001", "科创板样本", day),
            quote_line("sh", "600002", "ST测试", day),
        ])
        pools, info = universe._parse_quote_batch(raw, day)
        self.assertEqual({key: len(value) for key, value in pools.items()},
                         {"main_sh": 1, "main_sz": 1, "chinext": 1, "star": 1})
        self.assertEqual(info["fresh_quote_count"], 4)

    def test_fetch_tencent_batches_and_checks_same_day_quotes(self):
        day = date(2026, 12, 14)
        symbols = [
            ("sh600001", "sh.600001"),
            ("sz000001", "sz.000001"),
            ("sz300001", "sz.300001"),
            ("sh688001", "sh.688001"),
        ]
        payload = "\n".join([
            quote_line("sh", "600001", "沪市样本", day.isoformat()),
            quote_line("sz", "000001", "深市样本", day.isoformat()),
            quote_line("sz", "300001", "创业板样本", day.isoformat()),
            quote_line("sh", "688001", "科创板样本", day.isoformat()),
        ])
        class Response:
            text = payload
            encoding = None
            def raise_for_status(self):
                return None
        calls = []
        def fake_get(url, **kwargs):
            calls.append(url)
            return Response()
        with patch.object(universe, "_candidate_symbols", return_value=iter(symbols)), \
             patch.object(universe, "MINIMUMS", {board: 1 for board in BOARDS}), \
             patch.object(universe, "QUOTE_REQUEST_INTERVAL_SECONDS", 0), \
             patch.object(universe, "QUOTE_BATCH_SIZE", 10):
            pools, info = universe._fetch_tencent_universe(day, http_get=fake_get)
        self.assertEqual(len(calls), 1)
        self.assertTrue(calls[0].startswith(universe.QUOTE_URL))
        self.assertEqual(info["fresh_quote_count"], 4)
        self.assertEqual({key: len(value) for key, value in pools.items()},
                         {"main_sh": 1, "main_sz": 1, "chinext": 1, "star": 1})

    def test_archives_legacy_baostock_snapshot_before_tencent_rebuild(self):
        day = date(2026, 12, 14)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            snapshot = root / "universe" / "daily" / day.isoformat()
            snapshot.mkdir(parents=True)
            (snapshot / "manifest.json").write_text(json.dumps({
                "as_of_date": day.isoformat(),
                "source": "BaoStock query_all_stock",
            }), encoding="utf-8")
            (snapshot / "main_sh.csv").write_text("code,name,board\\n", encoding="utf-8")
            universe._archive_non_tencent_snapshot(root, day)
            archived = root / "universe" / "legacy" / "baostock-query-all-stock" / day.isoformat()
            self.assertTrue((archived / "manifest.json").is_file())
            self.assertFalse(snapshot.exists())

    def test_refuses_snapshot_with_non_tencent_provenance(self):
        day = date(2026, 12, 14)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            snapshot = root / "universe" / "daily" / day.isoformat()
            snapshot.mkdir(parents=True)
            (snapshot / "manifest.json").write_text(json.dumps({
                "as_of_date": day.isoformat(),
                "source": "BaoStock query_all_stock",
            }), encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "Refusing non-Tencent"):
                universe._read_verified_snapshot(root, day)


if __name__ == "__main__":
    unittest.main()
