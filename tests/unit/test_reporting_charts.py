import unittest
from types import SimpleNamespace

from matplotlib.figure import Figure

from ashare.reporting.charts import draw_candlesticks_and_volume


class ReportingChartTests(unittest.TestCase):
    def test_draws_up_and_down_candles_with_matching_volume_bars(self):
        figure = Figure()
        price_axis, volume_axis = figure.subplots(2, 1)
        rows = [
            SimpleNamespace(open=10, high=11, low=9, close=10.5, volume=120),
            SimpleNamespace(open=10.5, high=11, low=9.5, close=10, volume=90),
        ]

        positions = draw_candlesticks_and_volume(
            price_axis, volume_axis, rows,
            up_color="#e60000", down_color="#00a32a",
            candle_width=0.64, volume_width=0.64,
            wick_linewidth=0.9, body_linewidth=0.9, volume_linewidth=0.9,
        )

        self.assertEqual(positions, [0, 1])
        self.assertEqual(len(price_axis.patches), 2)
        self.assertEqual(len(price_axis.collections), 2)
        self.assertEqual(len(volume_axis.patches), 2)
        self.assertAlmostEqual(price_axis.patches[0].get_width(), 0.64)
        self.assertAlmostEqual(price_axis.patches[1].get_width(), 0.64)
        self.assertEqual(price_axis.patches[0].get_facecolor()[:3], (1.0, 1.0, 1.0))
        self.assertEqual(price_axis.patches[1].get_edgecolor()[:3], (0.0, 0.6392156862745098, 0.16470588235294117))


if __name__ == "__main__":
    unittest.main()
