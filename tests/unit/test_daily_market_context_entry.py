import tempfile
import json
import unittest
from pathlib import Path
from unittest.mock import patch

from collect_daily_market_context import common_daily_dates, main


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

    @patch("collect_daily_market_context.results_root")
    @patch("collect_daily_market_context.data_root")
    def test_main_records_skip_when_four_board_calendar_is_incomplete(self, data_root_mock, results_root_mock):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "boards/main_sh/daily").mkdir(parents=True)
            (root / "boards/main_sh/daily/2026-12-04.csv").write_text("date,code\\n", encoding="utf-8")
            output = root / "results"
            output.mkdir(parents=True)
            data_root_mock.return_value = root
            results_root_mock.return_value = output
            self.assertEqual(main(), 0)
            report = json.loads((output / "collection_status.json").read_text(encoding="utf-8"))
            self.assertEqual(report["status"], "SKIPPED_INCOMPLETE_FOUR_BOARD_CALENDAR")

    def test_fails_when_a_board_has_no_canonical_daily_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for board in ("main_sh", "main_sz", "chinext", "star"):
                (root / "boards" / board / "daily").mkdir(parents=True)
            with self.assertRaises(RuntimeError):
                common_daily_dates(root)


if __name__ == "__main__":
    unittest.main()
