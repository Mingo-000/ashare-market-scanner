"""Offline tests for the normalized AKShare 09:26 auction result collector."""
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from ashare.collectors.auction import (
    persist_final_result_records,
    standardize_final_result,
)


STOCK = {
    "trade_date": "2026-12-03",
    "signal_date": "2026-12-02",
    "board": "main_sh",
    "code": "600130",
    "name": "波导股份",
    "previous_close": 4.0,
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
        self.assertAlmostEqual(result["auction_change_pct"], 6.5)
        self.assertEqual(result["price_field_check"], "MATCH")
        self.assertEqual(result["auction_amount_unit"], "UNVERIFIED")
        self.assertEqual(result["unmatched_volume"], "")
        self.assertIn("unmatched_side", result["unsupported_fields"])
        self.assertIn("成交额", result["raw_fields_json"])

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
        self.assertEqual(result["row_status"], "MISSING_TARGET_BAR")
        self.assertEqual(result["auction_price"], "")

    def test_source_failure_is_not_reported_as_strategy_failure(self):
        result = standardize_final_result(
            pd.DataFrame(), STOCK, "2026-12-03", "collected", "error"
        )
        self.assertEqual(result["row_status"], "REQUEST_FAILED")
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


    def test_suspended_status_is_explicit_and_not_a_missing_bar(self):
        result = standardize_final_result(
            pd.DataFrame(), STOCK, "2026-12-03", "collected", "suspended"
        )
        self.assertEqual(result["row_status"], "SUSPENDED")
        self.assertEqual(result["auction_price"], "")

    def test_no_trade_record_and_unknown_status_are_distinct(self):
        no_record = standardize_final_result(
            pd.DataFrame(), STOCK, "2026-12-03", "collected", "no_trade_record"
        )
        unknown = standardize_final_result(
            pd.DataFrame(), STOCK, "2026-12-03", "collected", "unknown_status_no_auction_record"
        )
        self.assertEqual(no_record["row_status"], "NO_TRADE_RECORD")
        self.assertEqual(unknown["row_status"], "UNKNOWN_STATUS_NO_AUCTION_RECORD")

    def test_request_and_parse_failures_are_distinct(self):
        request_failed = standardize_final_result(
            pd.DataFrame(), STOCK, "2026-12-03", "collected", "request_failed"
        )
        parse_failed = standardize_final_result(
            pd.DataFrame(), STOCK, "2026-12-03", "collected", "parse_failed"
        )
        self.assertEqual(request_failed["row_status"], "REQUEST_FAILED")
        self.assertEqual(parse_failed["row_status"], "PARSE_FAILED")

    def test_persistence_does_not_downgrade_existing_suspended_record(self):
        suspended = standardize_final_result(
            pd.DataFrame(), STOCK, "2026-12-03", "first", "suspended"
        )
        unknown = standardize_final_result(
            pd.DataFrame(), STOCK, "2026-12-03", "retry", "unknown_status_no_auction_record"
        )
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "auction_final.csv"
            self.assertEqual(persist_final_result_records(path, [suspended]), 1)
            self.assertEqual(persist_final_result_records(path, [unknown]), 1)
            saved = pd.read_csv(path, dtype={"code": str})
            self.assertEqual(saved.iloc[0]["row_status"], "SUSPENDED")

    def test_persistence_does_not_downgrade_existing_complete_record(self):
        complete = standardize_final_result(
            provider_rows(), STOCK, "2026-12-03", "first"
        )
        missing = standardize_final_result(
            pd.DataFrame(), STOCK, "2026-12-03", "retry", "missing_target_bar"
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
