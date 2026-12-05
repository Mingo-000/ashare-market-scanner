import tempfile
import unittest
from pathlib import Path

from collect_daily_market_context import common_daily_dates


class DailyMarketContextEntryTests(unittest.TestCase):
    def test_uses_only_common_dates_across_all_four_boards(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for board in ("main_sh", "main_sz", "chinext", "star"):
                folder = root / "boards" / board / "daily"
                folder.mkdir(parents=True)
                (folder / "2026-12-03.csv").write_text("date,code\n", encoding="utf-8")
                (folder / "2026-12-04.csv").write_text("date,code\n", encoding="utf-8")
            (root / "boards" / "star" / "daily" / "2026-12-04.csv").unlink()
            self.assertEqual(common_daily_dates(root), ["2026-12-03"])

    def test_fails_when_a_board_has_no_canonical_daily_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for board in ("main_sh", "main_sz", "chinext", "star"):
                (root / "boards" / board / "daily").mkdir(parents=True)
            with self.assertRaises(RuntimeError):
                common_daily_dates(root)


if __name__ == "__main__":
    unittest.main()
