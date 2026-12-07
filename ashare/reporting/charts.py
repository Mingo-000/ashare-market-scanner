"""Shared low-level candlestick and volume drawing primitives."""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from matplotlib.patches import Rectangle


def draw_candlesticks_and_volume(
    price_axis: Any,
    volume_axis: Any,
    rows: Iterable[Any],
    *,
    up_color: str,
    down_color: str,
    candle_width: float,
    volume_width: float,
    wick_linewidth: float,
    body_linewidth: float,
    volume_linewidth: float,
) -> list[int]:
    """Draw OHLC candles and matching volume bars; caller owns layout and labels."""
    positions: list[int] = []
    for index, row in enumerate(rows):
        open_price = float(row.open)
        high = float(row.high)
        low = float(row.low)
        close = float(row.close)
        volume = float(row.volume)
        up = close >= open_price
        color = up_color if up else down_color
        price_axis.vlines(index, low, high, color=color, linewidth=wick_linewidth)
        bottom = min(open_price, close)
        height = max(abs(close - open_price), 0.001)
        price_axis.add_patch(Rectangle(
            (index - candle_width / 2.0, bottom),
            candle_width,
            height,
            facecolor="white" if up else color,
            edgecolor=color,
            linewidth=body_linewidth,
        ))
        volume_axis.bar(
            index,
            volume,
            width=volume_width,
            facecolor="white" if up else color,
            edgecolor=color,
            linewidth=volume_linewidth,
        )
        positions.append(index)
    return positions
