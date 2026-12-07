import tempfile
import unittest
from pathlib import Path

from ashare.reporting.files import write_csv_rows, write_json_report


class ReportFileTests(unittest.TestCase):
    def test_csv_preserves_union_field_order_and_utf8_bom(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "report.csv"
            write_csv_rows(path, [
                {"date": "2026-12-05", "name": "测试"},
                {"code": "600001", "date": "2026-12-06"},
            ])
            raw = path.read_bytes()
            self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
            self.assertEqual(
                raw.decode("utf-8-sig").splitlines(),
                ["date,name,code", "2026-12-05,测试,", "2026-12-06,,600001"],
            )

    def test_csv_optional_list_delimiter_is_applied_when_lists_are_included(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "list.csv"
            write_csv_rows(path, [{"types": ["A", "B"]}], list_delimiter="/")
            self.assertEqual(
                path.read_text(encoding="utf-8-sig").splitlines(),
                ["types", "A/B"],
            )

    def test_empty_csv_preserves_no_data_marker_and_utf8_without_bom(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "empty.csv"
            write_csv_rows(path, [])
            self.assertEqual(path.read_bytes(), b"no_data\n")


    def test_1440_csv_rules_exclude_nested_fields_and_keep_empty_marker_row(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "afternoon.csv"
            write_csv_rows(
                path,
                [
                    {"code": "600001", "types": ["A", "B"], "details": {"x": 1}},
                    {"code": "600002", "types": "C"},
                ],
                exclude_nested=True,
                list_delimiter=";",
                empty_rows=[{"message": "No screening rows"}],
            )
            self.assertEqual(
                path.read_text(encoding="utf-8-sig").splitlines(),
                ["code,types", "600001,A;B", "600002,C"],
            )
            write_csv_rows(
                path, [], exclude_nested=True, list_delimiter=";",
                empty_rows=[{"message": "No screening rows"}],
            )
            self.assertEqual(
                path.read_text(encoding="utf-8-sig").splitlines(),
                ["message", "No screening rows"],
            )

    def test_daily_close_csv_rules_exclude_nested_fields_and_header_only_empty_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "close.csv"
            write_csv_rows(
                path,
                [
                    {"code": "600001", "types": ["A", "涨停"], "details": {"x": 1}},
                    {"code": "600002", "types": "B"},
                ],
                exclude_nested=True,
                list_delimiter="/",
                empty_fields=["message"],
            )
            self.assertEqual(
                path.read_text(encoding="utf-8-sig").splitlines(),
                ["code,types", "600001,A/涨停", "600002,B"],
            )
            write_csv_rows(
                path, [], exclude_nested=True, list_delimiter="/",
                empty_fields=["message"],
            )
            self.assertEqual(
                path.read_text(encoding="utf-8-sig").splitlines(),
                ["message"],
            )

    def test_json_preserves_chinese_and_two_space_indentation(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "report.json"
            write_json_report(path, {"状态": "完成", "数量": 2})
            self.assertEqual(
                path.read_text(encoding="utf-8"),
                '{\n  "状态": "完成",\n  "数量": 2\n}',
            )
    def test_json_serializes_datetime_values_as_iso8601(self):
        from datetime import datetime, timezone
        import json

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "dates.json"
            value = datetime(2026, 12, 7, 14, 40, tzinfo=timezone.utc)
            write_json_report(path, {"snapshot_time": value, "nested": [{"time": value}]})
            payload = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(payload["snapshot_time"], "2026-12-07T14:40:00+00:00")
            self.assertEqual(payload["nested"][0]["time"], "2026-12-07T14:40:00+00:00")


    def test_json_serializes_pandas_timestamp_as_iso8601(self):
        import json
        import pandas as pd
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "pandas-dates.json"
            value = pd.Timestamp("2026-12-07 14:40:00", tz="Asia/Shanghai")
            write_json_report(path, {"snapshot_time": value, "nested": [{"time": value}]})
            payload = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(payload["snapshot_time"], "2026-12-07T14:40:00+08:00")
            self.assertEqual(payload["nested"][0]["time"], "2026-12-07T14:40:00+08:00")



if __name__ == "__main__":
    unittest.main()
