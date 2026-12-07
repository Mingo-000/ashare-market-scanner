#!/usr/bin/env python3
"""Render-only smoke test for the shared production candlestick/volume renderer."""
from datetime import date, timedelta
from pathlib import Path
import tempfile

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from ashare.reporting.charts import draw_candlesticks_and_volume


def main():
    base = date(2026, 10, 1)
    rows = []
    closes = [50.0, 49.2, 50.5, 51.0, 50.2, 48.8, 49.5, 51.3, 52.0, 51.4]
    for i, close in enumerate(closes):
        d = base + timedelta(days=i)
        op = close - 0.8 if i % 2 == 0 else close + 0.7
        rows.append({
            "date": pd.Timestamp(d), "open": op,
            "high": max(op, close) + 0.9, "low": min(op, close) - 0.8,
            "close": close, "volume": 100000 + i * 5000,
        })
    frame = pd.DataFrame(rows)
    frame["ma5"] = frame["close"].rolling(5).mean()
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "sample_daily_candles_and_volume.png"
        fig, (ax, vax) = plt.subplots(2, 1, figsize=(10, 5.8), sharex=True,
                                      gridspec_kw={"height_ratios": [3, 1]})
        xs = draw_candlesticks_and_volume(ax, vax, frame.itertuples(index=False))
        ax.plot(xs, frame["ma5"], label="MA5", linewidth=1)
        ax.set_title("Synthetic daily OHLCV chart smoke test")
        ax.legend(loc="upper left")
        ax.grid(alpha=.18)
        vax.grid(axis="y", alpha=.18)
        fig.tight_layout()
        fig.savefig(path, dpi=130)
        plt.close(fig)
        assert path.exists() and path.stat().st_size > 15000
        out = Path("chart-validation")
        out.mkdir(exist_ok=True)
        target = out / "sample_daily_candles_and_volume.png"
        target.write_bytes(path.read_bytes())
        print(f"CHART_SMOKE_TEST_PASS bytes={target.stat().st_size}")
        print(f"ARTIFACT={target}")


if __name__ == "__main__":
    main()
