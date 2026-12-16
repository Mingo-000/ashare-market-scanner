import unittest

from scripts.research.run_limitup_entry_exit_diagnostics import bucket_value


class EntryExitDiagnosticsTests(unittest.TestCase):
    def test_volume_buckets(self):
        self.assertEqual(bucket_value("volume5_ratio", 0.49), "<0.5")
        self.assertEqual(bucket_value("volume5_ratio", 0.5), "0.5-0.8")
        self.assertEqual(bucket_value("volume5_ratio", 0.8), "0.8-1.0")
        self.assertEqual(bucket_value("volume5_ratio", 1.0), ">=1.0")

    def test_close_position_buckets(self):
        self.assertEqual(bucket_value("close_position", 0.39), "<0.4")
        self.assertEqual(bucket_value("close_position", 0.4), "0.4-0.6")
        self.assertEqual(bucket_value("close_position", 0.6), "0.6-0.8")
        self.assertEqual(bucket_value("close_position", 0.8), ">=0.8")

    def test_ma10_buckets(self):
        self.assertEqual(bucket_value("close_vs_ma10_pct", 0), "<=0")
        self.assertEqual(bucket_value("close_vs_ma10_pct", 1.5), "0-3")
        self.assertEqual(bucket_value("close_vs_ma10_pct", 4), "3-5")
        self.assertEqual(bucket_value("close_vs_ma10_pct", 5.1), ">5")

    def test_entry_gap_buckets(self):
        self.assertEqual(bucket_value("entry_gap_pct", -1), "<=-1")
        self.assertEqual(bucket_value("entry_gap_pct", -0.5), "-1-0")
        self.assertEqual(bucket_value("entry_gap_pct", 0.5), "0-1")
        self.assertEqual(bucket_value("entry_gap_pct", 1.5), "1-2")
        self.assertEqual(bucket_value("entry_gap_pct", 2.1), ">2")

    def test_missing_and_invalid_dimension(self):
        self.assertEqual(bucket_value("volume5_ratio", None), "MISSING")
        with self.assertRaises(ValueError):
            bucket_value("unknown", 1)


if __name__ == "__main__":
    unittest.main()
