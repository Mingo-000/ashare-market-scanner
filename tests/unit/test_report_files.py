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

    def test_empty_csv_preserves_no_data_marker_and_utf8_without_bom(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "empty.csv"
            write_csv_rows(path, [])
            self.assertEqual(path.read_bytes(), b"no_data\n")

    def test_json_preserves_chinese_and_two_space_indentation(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "report.json"
            write_json_report(path, {"状态": "完成", "数量": 2})
            self.assertEqual(
                path.read_text(encoding="utf-8"),
                '{\n  "状态": "完成",\n  "数量": 2\n}',
            )


if __name__ == "__main__":
    unittest.main()
