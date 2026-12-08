import tempfile
import unittest
from pathlib import Path

from ashare.analysis.data_access.market_snapshots import resolve_market_context_files


class MarketSnapshotResolutionTests(unittest.TestCase):
    def test_exact_version_is_selected_without_fallback(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            daily = root / "daily"
            daily.mkdir()
            (daily / "2026-12-04_0926.csv").write_text("x\n1\n", encoding="utf-8")
            (daily / "2026-12-04_1440.csv").write_text("x\n2\n", encoding="utf-8")
            result = resolve_market_context_files("2026-12-04", "1440", context_root=root)
            self.assertEqual(result["sector_daily"], daily / "2026-12-04_1440.csv")
            self.assertFalse((daily / "2026-12-04_1530.csv").exists())

    def test_previous_snapshot_uses_same_version_and_strictly_earlier_date(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            daily = root / "daily"
            daily.mkdir()
            for name in ("2026-12-02_1440.csv", "2026-12-03_1440.csv",
                         "2026-12-04_1440.csv", "2026-12-03_1530.csv"):
                (daily / name).write_text("x\n1\n", encoding="utf-8")
            result = resolve_market_context_files("2026-12-04", "1440", context_root=root)
            self.assertEqual(result["previous_sector_daily"].name, "2026-12-03_1440.csv")

    def test_collection_defined_snapshot_version_is_accepted(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            daily = root / "daily"
            daily.mkdir()
            (daily / "2026-12-04_1045.csv").write_text("x\\n1\\n", encoding="utf-8")
            result = resolve_market_context_files("2026-12-04", "1045", context_root=root)
            self.assertEqual(result["sector_daily"], daily / "2026-12-04_1045.csv")

    def test_unsafe_snapshot_version_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(ValueError):
                resolve_market_context_files("2026-12-04", "../1440", context_root=Path(temp))


if __name__ == "__main__":
    unittest.main()
