"""Offline contract tests for historical stock daily-bar backfill."""
import unittest

from ashare.collectors.daily_backfill import BOARDS, board_for


class DailyBackfillTests(unittest.TestCase):
    def test_board_mapping_matches_supported_exchange_codes(self):
        self.assertEqual(board_for("sh.600000"), "main_sh")
        self.assertEqual(board_for("sh.688001"), "star")
        self.assertEqual(board_for("sz.000001"), "main_sz")
        self.assertEqual(board_for("sz.300001"), "chinext")
        self.assertEqual(board_for("sz.301001"), "chinext")

    def test_board_mapping_rejects_unrelated_or_malformed_codes(self):
        for code in ("sh.500001", "sz.30001", "sh.60000", "sz.000001x", ""):
            self.assertIsNone(board_for(code))

    def test_four_board_scope_is_unchanged(self):
        self.assertEqual(BOARDS, ("main_sh", "main_sz", "star", "chinext"))


if __name__ == "__main__":
    unittest.main()
