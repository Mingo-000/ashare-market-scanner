"""Selection parsing tests for the 15:30 collection workflow."""
import unittest

from ashare.orchestration.board_selection import parse_board_selection


class DailyCloseBoardSelectionTests(unittest.TestCase):
    def test_all_is_default(self):
        self.assertEqual(
            parse_board_selection("ALL"),
            ["main_sh", "main_sz", "chinext", "star"],
        )

    def test_aliases_and_multiple_boards(self):
        self.assertEqual(
            parse_board_selection("SH,CY,STAR"),
            ["main_sh", "chinext", "star"],
        )

    def test_duplicate_boards_are_rejected(self):
        with self.assertRaises(ValueError):
            parse_board_selection("SH,SH")

    def test_invalid_board_is_rejected(self):
        with self.assertRaises(ValueError):
            parse_board_selection("SH,UNKNOWN")


if __name__ == "__main__":
    unittest.main()
