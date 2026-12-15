import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from ashare.research.optimization.prepare_ab_dynamic_dataset import (
    _json_event, _load_board_stock_rows,
)


class PrepareDynamicDatasetTests(unittest.TestCase):
    def test_forward_labels_are_separated_and_tuple_state_keys_are_json_safe(self):
        event = {
            "date": "2026-01-01", "board": "main_sh", "code": "sh.600001",
            "b_states": {(5, 2): {"decline_pct": 6.0}},
            "forward": {"1": 1.0, "5": 3.0},
        }
        feature, label = _json_event(event)
        self.assertNotIn("forward", feature)
        self.assertEqual(feature["b_states"], {"5:2": {"decline_pct": 6.0}})
        json.dumps(feature, ensure_ascii=False)
        json.dumps(label, ensure_ascii=False)
        self.assertEqual(label["forward"], {"1": 1.0, "5": 3.0})
        self.assertEqual(label["date"], feature["date"])
        self.assertEqual(label["code"], feature["code"])

    def test_source_event_is_not_mutated(self):
        event = {
            "date": "2026-01-01", "board": "star", "code": "sh.688001",
            "b_states": {}, "forward": {"1": None},
        }
        _json_event(event)
        self.assertIn("forward", event)
        self.assertEqual(event["b_states"], {})

    def test_board_loader_streams_sessions_and_normalizes_rows(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            first = root / "2026-01-01.csv"
            second = root / "2026-01-02.csv"
            ignored = root / "2026-01-03.csv"
            pd.DataFrame([{
                "date": "2026-01-01", "code": " sh.600001 ", "open": "10",
                "high": "11", "low": "9", "close": "10.5", "volume": "100",
                "name": "测试",
            }]).to_csv(first, index=False)
            pd.DataFrame([{
                "date": "2026-01-02", "code": "sh.600001", "open": "10.5",
                "high": "11", "low": "10", "close": "10.8", "volume": "80",
                "name": "测试",
            }]).to_csv(second, index=False)
            pd.DataFrame([{
                "date": "2026-01-03", "code": "sh.600002", "open": "5",
                "high": "6", "low": "4", "close": "5.5", "volume": "50",
            }]).to_csv(ignored, index=False)
            stocks, row_count, stock_count = _load_board_stock_rows(
                {"2026-01-01": first, "2026-01-02": second, "2026-01-03": ignored},
                ["2026-01-01", "2026-01-02"],
            )
            self.assertEqual(row_count, 2)
            self.assertEqual(stock_count, 1)
            self.assertEqual(set(stocks), {"sh.600001"})
            self.assertEqual(set(stocks["sh.600001"]), {"2026-01-01", "2026-01-02"})
            self.assertEqual(stocks["sh.600001"]["2026-01-01"]["volume"], 100)


if __name__ == "__main__":
    unittest.main()
