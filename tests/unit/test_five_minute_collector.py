"""Offline tests for the STAR BaoStock five-minute collector."""
import csv
from datetime import timedelta
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from ashare.collectors.five_minute import (
    FIELDS,
    collect_star_five_minute,
    load_star_universe,
)


class FakeQuery:
    fields = FIELDS.split(",")
    error_code = "0"
    error_msg = ""

    def __init__(self, rows):
        self.rows = iter(rows)

    def next(self):
        self.current = next(self.rows, None)
        return self.current is not None

    def get_row_data(self):
        return self.current


class FakeApi:
    def __init__(self, rows):
        self.rows = rows
        self.logged_in = False
        self.logged_out = False

    def login(self):
        self.logged_in = True
        return type("Result", (), {"error_code": "0", "error_msg": ""})()

    def logout(self):
        self.logged_out = True

    def query_history_k_data_plus(self, *args, **kwargs):
        return FakeQuery(self.rows)


def sample_rows(date, count=48):
    day = datetime.strptime(date, "%Y-%m-%d")
    rows = []
    for index in range(count):
        if index < 24:
            stamp = day.replace(hour=9, minute=30) + timedelta(minutes=5 * index)
        else:
            stamp = day.replace(hour=13, minute=0) + timedelta(minutes=5 * (index - 24))
        rows.append([
            date, stamp.strftime("%Y%m%d%H%M%S"), "sh.688001",
            "10", "10.2", "9.9", "10.1", "100", "1000", "3",
        ])
    return rows


class FiveMinuteCollectorTests(unittest.TestCase):
    def test_universe_loader_filters_and_deduplicates_star_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "universe.csv"
            with path.open("w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=["code", "name"])
                writer.writeheader()
                writer.writerows([
                    {"code": "sh.688001", "name": "样本股"},
                    {"code": "sh.688001", "name": "重复"},
                    {"code": "sz.300001", "name": "非科创板"},
                ])
            result = load_star_universe(path, minimum_count=1)
            self.assertEqual(result, [{"code": "sh.688001", "name": "样本股"}])

    def test_collects_and_persists_new_csv(self):
        date = "2026-12-04"
        api = FakeApi(sample_rows(date))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            result = collect_star_five_minute(
                trade_date=date,
                stocks=[{"code": "sh.688001", "name": "样本股"}],
                api=api,
                data_dir=root / "data",
                report_dir=root / "reports",
                now=datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc),
                minimum_universe_count=1,
            )
            path = root / "data" / f"{date}_5min_baostock.csv"
            self.assertTrue(path.exists())
            self.assertEqual(result["collection_verdict"], "BAOSTOCK_FULL_UNIVERSE_COLLECTED")
            self.assertTrue(result["data_file_created_by_this_run"])
            self.assertTrue(result["baostock_data_is_canonical"])
            self.assertEqual(result["baostock_rows_total"], 48)
            self.assertTrue(api.logged_in)
            self.assertTrue(api.logged_out)

    def test_existing_date_file_is_never_overwritten_or_collected_again(self):
        date = "2026-12-04"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = root / "data"
            data.mkdir()
            path = data / f"{date}_5min_baostock.csv"
            path.write_text("original immutable data\n", encoding="utf-8")
            api = FakeApi([])
            result = collect_star_five_minute(
                trade_date=date,
                stocks=[{"code": "sh.688001", "name": "样本股"}],
                api=api,
                data_dir=data,
                report_dir=root / "reports",
                minimum_universe_count=1,
            )
            self.assertEqual(result["collection_verdict"], "EXISTING_DATA_PRESERVED_INCOMPLETE")
            self.assertEqual(path.read_text(encoding="utf-8"), "original immutable data\n")
            self.assertFalse(api.logged_in)

    def test_existing_complete_file_is_validated_and_preserved(self):
        date = "2026-12-04"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = root / "data"
            data.mkdir()
            path = data / f"{date}_5min_baostock.csv"
            with path.open("w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=FIELDS.split(",") + ["name"])
                writer.writeheader()
                for row in sample_rows(date):
                    writer.writerow(dict(zip(FIELDS.split(","), row), name="样本股"))
            original = path.read_bytes()
            api = FakeApi([])
            result = collect_star_five_minute(
                trade_date=date,
                stocks=[{"code": "sh.688001", "name": "样本股"}],
                api=api,
                data_dir=data,
                report_dir=root / "reports",
                minimum_universe_count=1,
            )
            self.assertEqual(result["collection_verdict"], "EXISTING_DATA_PRESERVED_FULL")
            self.assertTrue(result["baostock_data_is_canonical"])
            self.assertEqual(path.read_bytes(), original)
            self.assertFalse(api.logged_in)

    def test_incomplete_collection_is_marked_partial(self):
        date = "2026-12-04"
        api = FakeApi(sample_rows(date, count=12))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            result = collect_star_five_minute(
                trade_date=date,
                stocks=[{"code": "sh.688001", "name": "样本股"}],
                api=api,
                data_dir=root / "data",
                report_dir=root / "reports",
                minimum_universe_count=1,
            )
            self.assertEqual(result["collection_verdict"], "BAOSTOCK_PARTIAL_OR_ERRORS")
            self.assertFalse((root / "data" / f"{date}_5min_baostock.csv").exists())
            self.assertTrue((root / "reports" / f"{date}_partial.csv").exists())
            self.assertFalse(result["baostock_data_is_canonical"])


if __name__ == "__main__":
    unittest.main()
