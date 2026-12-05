"""Offline tests for the intraday quote snapshot collector."""
import importlib
import os
import unittest
from unittest.mock import patch

from ashare.collectors import intraday_snapshot


class IntradaySnapshotTests(unittest.TestCase):
    def test_module_import_does_not_require_board(self):
        with patch.dict(os.environ, {"BOARD": ""}):
            importlib.reload(intraday_snapshot)
            self.assertEqual(intraday_snapshot.BOARD, "")

    def test_number_normalization(self):
        self.assertEqual(intraday_snapshot.number("12.5"), 12.5)
        self.assertIsNone(intraday_snapshot.number("-"))
        self.assertIsNone(intraday_snapshot.number("not-a-number"))

    def test_invalid_board_fails_before_network_access(self):
        with patch.dict(os.environ, {"BOARD": ""}):
            with self.assertRaisesRegex(RuntimeError, "BOARD must be one of"):
                intraday_snapshot.main(board_name="invalid")

    def test_invalid_snapshot_label_fails_before_network_access(self):
        with patch.dict(os.environ, {"BOARD": "main_sh"}):
            with self.assertRaisesRegex(RuntimeError, "SNAPSHOT_LABEL"):
                intraday_snapshot.main(snapshot_label="../outside")


if __name__ == "__main__":
    unittest.main()
