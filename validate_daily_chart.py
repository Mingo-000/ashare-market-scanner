#!/usr/bin/env python3
"""Render-only smoke test for the production A-share daily chart renderer.
Synthetic OHLCV rows are used only to verify rendering; they are not market data.
"""
from datetime import date, timedelta
from pathlib import Path
import tempfile

import scan_star_afternoon as scanner

def main():
    base = date(2026, 10, 1)
    hist = []
    closes = [50.0, 49.2, 50.5, 51.0, 50.2, 48.8, 49.5, 51.3, 52.0, 51.4]
    for i, close in enumerate(closes):
        d = base + timedelta(days=i)
        op = close - 0.8 if i % 2 == 0 else close + 0.7
        hist.append({
            "date": d.strftime("%Y-%m-%d"),
            "open": op, "high": max(op, close) + 0.9,
            "low": min(op, close) - 0.8, "close": close,
            "volume": 100000 + i * 5000,
        })
    c = {
        "code": "sh.688888", "name": "图表样式测试（模拟数据）",
        "types": ["TEST"], "bar_time": "2026-10-15 14:45",
        "open": 51.0, "high": 53.2, "low": 50.4, "close": 52.6,
        "today_cum_volume": 185000,
        "daily_history": hist,
    }
    with tempfile.TemporaryDirectory() as tmp:
        scanner.OUT = Path(tmp)
        p = scanner.make_chart(c, "2026-10-15")
        assert p.exists(), "chart image was not generated"
        assert p.stat().st_size > 15000, f"chart image unexpectedly small: {p.stat().st_size}"
        print(f"CHART_SMOKE_TEST_PASS path={p.name} bytes={p.stat().st_size}")
        # Copy to the workflow artifact directory for visual inspection.
        out = Path("chart-validation")
        out.mkdir(exist_ok=True)
        target = out / "sample_daily_candles_and_volume.png"
        target.write_bytes(p.read_bytes())
        print(f"ARTIFACT={target}")

if __name__ == "__main__":
    main()
