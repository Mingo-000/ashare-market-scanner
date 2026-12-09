import math
import unittest
from datetime import datetime

import pandas as pd

from ashare.analysis.afternoon_1440 import extract_intraday_features
from ashare.analysis.contracts import DataVersion, Intraday1440Input
from ashare.strategies.afternoon_1440 import evaluate_intraday_strategy

PARAMS = {
    'today_vs_prevday_min': 1.1, 'today_vs_prevday_max': 3.5,
    'yesterday_volume_ratio_max': 0.85, 'ma5_deviation_min': 0,
    'ma5_deviation_max': 6, 'upper_shadow_ratio_max': 0.45,
    'close_position_a_min': 0.6, 'close_position_b_min': 0.7,
    'b_range_max_pct': 12,
}


class Afternoon1440AnalysisTests(unittest.TestCase):
    def setUp(self):
        self.stock = {
            "board": "main_sh",
            "code": "600001",
            "name": "测试股份",
            "sec_code": "sh.600001",
        }
        self.history = pd.DataFrame([
            {"date": pd.Timestamp(f"2026-11-{day:02d}"),
             "open": op, "high": high, "low": low, "close": close, "volume": volume}
            for day, (op, high, low, close, volume) in enumerate([
                (10.0, 10.2, 9.8, 10.0, 10000.0),
                (9.8, 10.0, 9.6, 9.8, 10000.0),
                (9.7, 9.9, 9.5, 9.7, 10000.0),
                (9.6, 9.8, 9.4, 9.6, 8000.0),
                (9.5, 9.7, 9.3, 9.5, 7000.0),
            ], start=1)
        ])
        self.bars = [
            {"dt": datetime(2026, 12, 4, 9, 35), "open": 9.6, "high": 9.8,
             "low": 9.5, "close": 9.7, "volume": 60.0},
            {"dt": datetime(2026, 12, 4, 14, 40), "open": 9.7, "high": 10.0,
             "low": 9.2, "close": 9.8, "volume": 40.0},
            # Must be excluded: after the configured 14:40 signal cutoff.
            {"dt": datetime(2026, 12, 4, 14, 45), "open": 9.8, "high": 50.0,
             "low": 1.0, "close": 40.0, "volume": 100000.0},
        ]

    def test_uses_authoritative_1440_bar_and_shared_ab_rules(self):
        features, status = extract_intraday_features(self.stock, self.bars, self.history, "2026-12-04", target_time="14:40")
        self.assertEqual(status, "features_ready")
        record, reason = evaluate_intraday_strategy(features, PARAMS)
        self.assertEqual(reason, "candidate")
        self.assertTrue(record["base_pass"])
        self.assertTrue(record["pattern_A_pass"])
        self.assertTrue(record["pattern_B_pass"])
        self.assertEqual(record["bar_time"], "2026-12-04 14:40")
        self.assertEqual(record["session_high"], 10.0)
        self.assertEqual(record["session_low"], 9.2)
        self.assertAlmostEqual(record["today_vs_previous_day_volume_multiple"], 10000.0 / 7000.0)
        self.assertAlmostEqual(record["ma5"], 9.68)
        self.assertIsNone(features["ma10"])
        self.assertIsNone(features["ma25"])
        self.assertAlmostEqual(record["ma5_deviation_pct"], (9.8 / 9.68 - 1.0) * 100.0)
        self.assertAlmostEqual(record["close_position"], 0.75)
        self.assertAlmostEqual(record["lower_shadow_ratio"], 0.5)
        self.assertAlmostEqual(record["upper_shadow_ratio"], 0.25)
        self.assertIsNotNone(record["score_total"])

    def test_compact_selected_bar_uses_persisted_session_summary(self):
        request = Intraday1440Input(
            version=DataVersion(
                trade_date="2026-12-04", decision_time="14:40",
                snapshot_version="1440", source="test",
                completeness_status="AVAILABLE",
            ),
            board="main_sh", stock=self.stock,
            intraday_bars=[self.bars[1]],
            prior_daily_bars=self.history.to_dict("records"),
            session_summary={
                "session_open": 9.6, "session_high": 10.0, "session_low": 9.2,
                "session_volume_raw": 100.0, "session_bar_count": 2,
            },
        )
        features, status = extract_intraday_features(request)
        self.assertEqual(status, "features_ready")
        self.assertEqual(features["session_open"], 9.6)
        self.assertEqual(features["session_high"], 10.0)
        self.assertEqual(features["session_low"], 9.2)
        self.assertEqual(features["today_cum_volume_raw"], 100.0)
        self.assertEqual(features["bar_time"], "2026-12-04 14:40")

    def test_missing_collection_cutoff_is_not_inferred_from_future_rows(self):
        features, reason = extract_intraday_features(
            self.stock, self.bars, self.history, "2026-12-04"
        )
        self.assertIsNone(features)
        self.assertEqual(reason, "missing_collection_cutoff")

    def test_all_three_temporary_moving_averages_use_the_signal_price(self):
        history = pd.DataFrame([
            {"date": pd.Timestamp("2026-10-01") + pd.Timedelta(days=i),
             "open": float(i + 1), "high": float(i + 1) * 1.02,
             "low": float(i + 1) * 0.98, "close": float(i + 1),
             "volume": 10000.0}
            for i in range(25)
        ])
        features, status = extract_intraday_features(
            self.stock, self.bars, history, "2026-12-04", target_time="14:40"
        )
        self.assertEqual(status, "features_ready")
        self.assertAlmostEqual(features["ma5"], (22 + 23 + 24 + 25 + 9.8) / 5)
        self.assertAlmostEqual(features["ma10"], (17 + 18 + 19 + 20 + 21 + 22 + 23 + 24 + 25 + 9.8) / 10)
        self.assertAlmostEqual(features["ma25"], (2 + 3 + 4 + 5 + 6 + 7 + 8 + 9 + 10 + 11 + 12 + 13 + 14 + 15 + 16 + 17 + 18 + 19 + 20 + 21 + 22 + 23 + 24 + 25 + 9.8) / 25)

    def test_insufficient_prior_daily_history_is_a_per_stock_exclusion(self):
        short_history = self.history.tail(4).copy()
        features, reason = extract_intraday_features(
            self.stock, self.bars, short_history, "2026-12-04", target_time="14:40"
        )
        self.assertIsNone(features)
        self.assertEqual(reason, "insufficient_prior_daily_history")

    def test_legacy_shrink_ratio_is_preserved_when_prior_three_include_zero(self):
        history = self.history.copy()
        history.loc[1, "volume"] = 0.0
        prior3_average = history["volume"].iloc[:-1].tail(3).mean()
        features, _ = extract_intraday_features(self.stock, self.bars, history, "2026-12-04", target_time="14:40")
        record, reason = evaluate_intraday_strategy(features, PARAMS)
        self.assertIsNotNone(record)
        self.assertAlmostEqual(
            record["yesterday_vs_previous_3day_avg_multiple"],
            7000.0 / prior3_average,
        )
        self.assertIn("此前3个交易日全天均量", reason)

    def test_nonfinite_vendor_inputs_keep_legacy_arithmetic_fallback(self):
        history = self.history.copy()
        history.loc[1, "close"] = float("inf")
        bars = [dict(row) for row in self.bars]
        bars[1]["high"] = float("inf")
        features, _ = extract_intraday_features(self.stock, bars, history, "2026-12-04", target_time="14:40")
        record, _ = evaluate_intraday_strategy(features, PARAMS)
        self.assertIsNotNone(record)
        self.assertFalse(record["base_pass"])
        self.assertTrue(math.isinf(record["ma5"]))
        self.assertEqual(record["ma5_deviation_pct"], -100.0)
        self.assertTrue(math.isnan(record["upper_shadow_ratio"]))
        self.assertIsNotNone(record["score_total"])

    def test_original_base_filters_still_gate_shared_ab_tags(self):
        excessive_volume_bars = [dict(row) for row in self.bars]
        excessive_volume_bars[0]["volume"] = 360.0
        excessive_volume_bars[1]["volume"] = 40.0
        features, _ = extract_intraday_features(self.stock, excessive_volume_bars, self.history, "2026-12-04", target_time="14:40")
        record, reason = evaluate_intraday_strategy(features, PARAMS)
        self.assertIsNotNone(record)
        self.assertFalse(record["base_pass"])
        self.assertFalse(record["pattern_A_pass"])
        self.assertFalse(record["pattern_B_pass"])
        self.assertIn("1.1–3.5倍", reason)


if __name__ == "__main__":
    unittest.main()
