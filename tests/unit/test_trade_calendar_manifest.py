import csv
import tempfile
import unittest
from pathlib import Path

from ashare.storage.availability import write_trade_calendar_manifest


class TradeCalendarManifestTests(unittest.TestCase):
    def test_writes_immutable_authoritative_calendar_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            result = write_trade_calendar_manifest(
                "main_sh",
                ["2026-12-03", "2026-12-04"],
                data_dir=root,
                available_at="2026-12-04T16:30:00+08:00",
                collection_id="test-run",
            )
            path = Path(result["path"])
            self.assertTrue(path.is_file())
            self.assertEqual(result["rows"], 2)
            with path.open(encoding="utf-8-sig", newline="") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual([row["trade_date"] for row in rows], ["2026-12-03", "2026-12-04"])
            self.assertTrue(all(row["source"] == "baostock_trade_calendar" for row in rows))
            with self.assertRaises(FileExistsError):
                write_trade_calendar_manifest(
                    "main_sh",
                    ["2026-12-03", "2026-12-04"],
                    data_dir=root,
                    available_at="2026-12-04T16:30:00+08:00",
                    collection_id="test-run",
                )

    def test_rejects_unsorted_or_naive_calendar_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaises(ValueError):
                write_trade_calendar_manifest(
                    "main_sh", ["2026-12-04", "2026-12-03"], data_dir=root,
                    available_at="2026-12-04T16:30:00+08:00",
                )
            with self.assertRaises(ValueError):
                write_trade_calendar_manifest(
                    "main_sh", ["2026-12-03"], data_dir=root,
                    available_at="2026-12-04T16:30:00",
                )


if __name__ == "__main__":
    unittest.main()
