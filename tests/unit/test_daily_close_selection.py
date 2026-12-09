"""Selection parsing tests for the 15:30 collection workflow."""
import unittest

from ashare.orchestration.daily_close_task import _selected_boards


class DailyCloseBoardSelectionTests(unittest.TestCase):
    def test_all_is_default(self):
        self.assertEqual(
            _selected_boards("ALL"),
            ["main_sh", "main_sz", "chinext", "star"],
        )

    def test_aliases_and_multiple_boards(self):
        self.assertEqual(
            _selected_boards("SH,CY,STAR"),
            ["main_sh", "chinext", "star"],
        )

    def test_duplicate_aliases_are_deduplicated(self):
        self.assertEqual(
            _selected_boards("SH,MAIN_SH,SZ"),
            ["main_sh", "main_sz"],
        )

    def test_invalid_board_is_rejected(self):
        with self.assertRaises(SystemExit):
            _selected_boards("SH,UNKNOWN")


if __name__ == "__main__":
    unittest.main()
