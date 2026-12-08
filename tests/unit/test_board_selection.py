import unittest
from ashare.orchestration.board_selection import parse_board_selection, selection_label, BOARD_CODES
class BoardSelectionTests(unittest.TestCase):
    def test_default_all(self):
        self.assertEqual(parse_board_selection(None), BOARD_CODES)
        self.assertEqual(parse_board_selection("ALL"), BOARD_CODES)
    def test_single_and_multiple(self):
        self.assertEqual(parse_board_selection("SH"), ("main_sh",))
        self.assertEqual(parse_board_selection("STAR,CY"), ("chinext", "star"))
        self.assertEqual(selection_label(("main_sh","star")), "SH,STAR")
    def test_invalid_or_duplicate(self):
        for value in ("UNKNOWN","SH,SH",","):
            with self.subTest(value=value), self.assertRaises(ValueError): parse_board_selection(value)
if __name__ == "__main__": unittest.main()
