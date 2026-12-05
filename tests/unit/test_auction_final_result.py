"""Offline tests for the normalized AKShare 09:26 auction result collector."""
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from pathlib import Path

import pandas as pd

from ashare.collectors.auction import (
    fetch_one,
    normalize_auction_rows,
    persist_final_result_records,
    standardize_final_result,
)


STOCK = {
    "trade_date": "2026-12-03",
    "signal_date": "2026-12-02",
    "board": "main_sh",
    "code": "600130",
    "name": "波导股份",
    "previous_close": 4.4,
    "limit_reference_close": 4.0,
    "signal_close": 4.4,
    "previous_volume_shares": 10000000,
}


def provider_rows(**overrides):
    row = {
        "时间": "2026-12-03 09:26:00",
        "开盘": 4.26,
        "收盘": 4.26,
        "最高": 4.26,
        "最低": 4.26,
        "成交量": 28449,
        "成交额": 12119274.0,
        "最新价": 4.26,
    }
    row.update(overrides)
    return pd.DataFrame([row])


class AuctionFinalResultTests(unittest.TestCase):
    def test_standardizes_0926_result_without_relabeling_source_time(self):
        result = standardize_final_result(
            provider_rows(), STOCK, "2026-12-03", "2026-12-03T09:27:00+08:00"
        )
        self.assertEqual(result["row_status"], "COMPLETE")
        self.assertEqual(result["source_timestamp"], "2026-12-03 09:26:00")
        self.assertEqual(result["business_signal_time"], "09:25")
        self.assertEqual(result["record_type"], "auction_final_result_source_0926")
        self.assertEqual(result["auction_price"], 4.26)
        self.assertEqual(result["auction_volume"], 28449)
        self.assertEqual(result["auction_volume_shares"], 2844900)
        self.assertAlmostEqual(result["auction_volume_to_prevday_pct"], 28.449)
        self.assertAlmostEqual(result["auction_change_pct"], -3.181818, places=5)
        self.assertEqual(result["previous_close"], 4.4)
        self.assertEqual(result["limit_reference_close"], 4.0)
        self.assertEqual(result["signal_close"], 4.4)
        self.assertEqual(result["price_field_check"], "MATCH")
        self.assertEqual(result["auction_amount_unit"], "UNVERIFIED")
        self.assertNotIn("source_semantics_status", result)
        self.assertEqual(result["unmatched_volume"], "")
        self.assertIn("unmatched_side", result["unsupported_fields"])
        self.assertIn("成交额", result["raw_fields_json"])

    def test_normalizer_keeps_only_final_0926_row_and_not_minute_snapshots(self):
        rows = pd.concat([
            provider_rows(**{"时间": "2026-12-03 09:25:00", "成交量": 0, "成交额": 0}),
            provider_rows(),
        ], ignore_index=True)
        normalized, audit = normalize_auction_rows(
            rows, STOCK, "2026-12-03", "2026-12-03T09:27:00+08:00"
        )
        self.assertEqual(len(normalized), 1)
        self.assertEqual(normalized.iloc[0]["时间"], "2026-12-03 09:26:00")
        self.assertEqual(audit["status"], "complete")
        self.assertEqual(audit["times"], ["09:26"])

    def test_available_at_is_response_receipt_not_batch_start(self):
        class FakeAK:
            @staticmethod
            def stock_zh_a_hist_pre_min_em(symbol):
                return provider_rows()

        started = "2026-12-03T09:26:00+08:00"
        received = datetime(
            2026, 12, 3, 9, 27, 12, 345678,
            tzinfo=timezone(timedelta(hours=8)),
        )
        expected = received.isoformat(timespec="microseconds")
        with patch("ashare.collectors.auction.now_bj", return_value=received):
            rows, audit = fetch_one(FakeAK(), STOCK, "2026-12-03", started)
        self.assertEqual(audit["request_started_at"], started)
        self.assertEqual(audit["collected_at"], expected)
        self.assertEqual(audit["available_at"], expected)
        self.assertEqual(rows.iloc[0]["collected_at_bj"], expected)
        record = standardize_final_result(
            rows, STOCK, "2026-12-03", audit["available_at"], audit["status"]
        )
        self.assertEqual(record["available_at"], expected)
        self.assertNotEqual(record["available_at"], started)

    def test_price_field_conflict_is_not_silently_resolved(self):
        result = standardize_final_result(
            provider_rows(**{"最新价": 4.25}), STOCK, "2026-12-03", "collected"
        )
        self.assertEqual(result["row_status"], "ANOMALOUS_PRICE_FIELD_CONFLICT")
        self.assertEqual(result["price_field_check"], "MISMATCH")
        self.assertEqual(result["auction_price"], "")

    def test_missing_0926_row_is_data_missing_not_strategy_failure(self):
        rows = pd.DataFrame([{"时间": "2026-12-03 09:25:00", "收盘": 4.26, "最新价": 4.26}])
        result = standardize_final_result(rows, STOCK, "2026-12-03", "collected")
        self.assertEqual(result["row_status"], "MISSING")
        self.assertEqual(result["auction_price"], "")

    def test_source_failure_is_not_reported_as_strategy_failure(self):
        result = standardize_final_result(
            pd.DataFrame(), STOCK, "2026-12-03", "collected", "error"
        )
        self.assertEqual(result["row_status"], "SOURCE_ERROR")
        self.assertEqual(result["auction_price"], "")

    def test_duplicate_0926_rows_are_anomalous(self):
        rows = pd.concat([provider_rows(), provider_rows()], ignore_index=True)
        result = standardize_final_result(rows, STOCK, "2026-12-03", "collected")
        self.assertEqual(result["row_status"], "ANOMALOUS_DUPLICATE_0926")

    def test_non_finite_provider_values_are_rejected(self):
        result = standardize_final_result(
            provider_rows(**{"成交量": float("inf")}), STOCK, "2026-12-03", "collected"
        )
        self.assertEqual(result["row_status"], "ANOMALOUS_VOLUME")
        result = standardize_final_result(
            provider_rows(**{"收盘": float("inf"), "最新价": float("inf")}),
            STOCK, "2026-12-03", "collected"
        )
        self.assertEqual(result["row_status"], "ANOMALOUS_MISSING_PRICE")

    def test_missing_previous_daily_volume_is_anomalous(self):
        stock = dict(STOCK)
        stock["previous_volume_shares"] = ""
        result = standardize_final_result(provider_rows(), stock, "2026-12-03", "collected")
        self.assertEqual(result["row_status"], "ANOMALOUS_PREVIOUS_VOLUME")
        self.assertEqual(result["auction_volume_to_prevday_pct"], "")

    def test_persistence_does_not_downgrade_existing_complete_record(self):
        complete = standardize_final_result(
            provider_rows(), STOCK, "2026-12-03", "first"
        )
        missing = standardize_final_result(
            pd.DataFrame(), STOCK, "2026-12-03", "retry", "MISSING"
        )
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "auction_final.csv"
            self.assertEqual(persist_final_result_records(path, [complete]), 1)
            self.assertEqual(persist_final_result_records(path, [missing]), 1)
            saved = pd.read_csv(path, dtype={"code": str})
            self.assertEqual(saved.iloc[0]["row_status"], "COMPLETE")
            self.assertEqual(saved.iloc[0]["auction_price"], 4.26)


if __name__ == "__main__":
    unittest.main()
