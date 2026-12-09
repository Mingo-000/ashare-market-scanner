import os
import unittest
from unittest.mock import patch

from ashare.orchestration.daily_close_task import selected_boards


class DailyCloseBoardSelectionTests(unittest.TestCase):
    def test_default_selects_all_four_boards(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(selected_boards(), ("main_sh", "main_sz", "chinext", "star"))

    def test_single_and_multiple_board_selection(self):
        with patch.dict(os.environ, {"BOARD_SELECTION": "chinext,star"}):
            self.assertEqual(selected_boards(), ("chinext", "star"))

    def test_short_board_aliases_are_supported(self):
        with patch.dict(os.environ, {"BOARD_SELECTION": "SH,CY"}):
            self.assertEqual(selected_boards(), ("main_sh", "chinext"))

    def test_unknown_board_is_rejected(self):
        with patch.dict(os.environ, {"BOARD_SELECTION": "main_sh,unknown"}):
            with self.assertRaises(ValueError):
                selected_boards()


if __name__ == "__main__":
    unittest.main()
