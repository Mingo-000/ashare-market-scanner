import unittest

from ashare.research.optimization.daily_v3 import BOARDS, build_context


class OptimizerMarketContextFeatureTests(unittest.TestCase):
    def setUp(self):
        self.dates = ["d1", "d2", "d3", "d4", "d5"]
        self.board_data = {board: {} for board in BOARDS}
        for board in BOARDS:
            if board == "star":
                continue
            self.board_data[board] = {
                "stock_a": {
                    day: {
                        "close": str(close), "volume": str(volume), "amount": str(amount)
                    }
                    for day, close, volume, amount in zip(
                        self.dates,
                        [10, 11, 10, 12, 13],
                        [100, 120, 90, 100, 150],
                        [1000, 1200, 900, 1000, 1500],
                    )
                },
                "stock_b": {
                    day: {
                        "close": str(close), "volume": str(volume), "amount": str(amount)
                    }
                    for day, close, volume, amount in zip(
                        self.dates,
                        [20, 20, 21, 20, 22],
                        [200, 200, 210, 190, 220],
                        [2000, 2000, 2100, 1900, 2200],
                    )
                },
            }
        # This stock has a current amount but no previous-day amount row.
        # The legacy amount-change calculation deliberately uses different cohorts.
        self.board_data["main_sh"]["stock_c"] = {
            "d5": {"close": "15", "volume": "100", "amount": "1000"}
        }

    def test_market_and_board_metrics_keep_legacy_semantics(self):
        contexts, rows = build_context(self.board_data, self.dates)
        context = contexts["d5"]
        board = context["boards"]["main_sh"]

        self.assertAlmostEqual(board["breadth"], 100.0)
        self.assertAlmostEqual(board["median_return"], 10.0)
        self.assertAlmostEqual(board["mean_return"], (100.0 / 12.0 + 10.0) / 2.0)
        self.assertAlmostEqual(board["volume_ratio"], (1.5 + 220.0 / 190.0) / 2.0)
        self.assertAlmostEqual(board["amount_change"], (4700.0 / 2900.0 - 1.0) * 100.0)
        self.assertAlmostEqual(board["trend5"], 11.25)
        self.assertEqual(board["stocks"], 2)

        self.assertAlmostEqual(context["market_breadth"], 100.0)
        self.assertAlmostEqual(context["market_median_return"], 10.0)
        self.assertAlmostEqual(context["market_mean_return"], (100.0 / 12.0 + 10.0) / 2.0)
        self.assertAlmostEqual(context["market_volume_ratio"], (1.5 + 220.0 / 190.0) / 2.0)
        self.assertEqual(rows[-1]["stocks"], 6)

    def test_empty_board_defaults_remain_unchanged(self):
        contexts, _ = build_context(self.board_data, self.dates)
        empty = contexts["d5"]["boards"]["star"]
        self.assertEqual(empty["breadth"], 0)
        self.assertEqual(empty["median_return"], 0)
        self.assertEqual(empty["mean_return"], 0)
        self.assertEqual(empty["volume_ratio"], 1)
        self.assertEqual(empty["amount_change"], 0)
        self.assertEqual(empty["trend5"], 0)
        self.assertEqual(empty["stocks"], 0)


if __name__ == "__main__":
    unittest.main()
