import unittest

from ashare.orchestration.market_kline_task import parse_collection_window, validate_market_context_cutoff


class MarketKlineTaskWindowTests(unittest.TestCase):
    def test_single_time_selects_one_five_minute_bar(self):
        self.assertEqual(
            parse_collection_window("14:40"),
            ("14:40", "14:40", "14:35-14:40"),
        )

    def test_range_selects_inclusive_bar_end_times(self):
        self.assertEqual(
            parse_collection_window("14:20-14:40"),
            ("14:20", "14:40", "14:20-14:40"),
        )

    def test_reversed_range_is_rejected(self):
        with self.assertRaises(ValueError):
            parse_collection_window("14:40-14:20")

    def test_future_market_snapshot_is_rejected_for_earlier_intraday_cutoff(self):
        validate_market_context_cutoff("14:20", "1420", True)
        with self.assertRaises(ValueError):
            validate_market_context_cutoff("14:20", "1440", True)
        validate_market_context_cutoff("14:20", "1530", False)

    def test_non_five_minute_boundary_is_rejected(self):
        with self.assertRaises(ValueError):
            parse_collection_window("14:31-14:40")


if __name__ == "__main__":
    unittest.main()
