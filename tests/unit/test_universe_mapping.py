import sys
import types
import unittest

# The board classifier has no live data dependency; provide a lightweight
# BaoStock module stub so this unit test does not require network access.
sys.modules.setdefault("baostock", types.ModuleType("baostock"))

from ashare.universe.refresh import board_for


class BoardMappingTests(unittest.TestCase):
    def test_maps_all_four_supported_boards(self):
        self.assertEqual(board_for("sh.600000"), "main_sh")
        self.assertEqual(board_for("sz.000001"), "main_sz")
        self.assertEqual(board_for("sz.300750"), "chinext")
        self.assertEqual(board_for("sh.688001"), "star")

    def test_rejects_unrelated_or_invalid_codes(self):
        self.assertIsNone(board_for("bj.430047"))
        self.assertIsNone(board_for("sh.000001"))
        self.assertIsNone(board_for("sz.600000"))
        self.assertIsNone(board_for("not-a-code"))


if __name__ == "__main__":
    unittest.main()
