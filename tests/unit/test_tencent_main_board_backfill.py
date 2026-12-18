import csv
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ashare.collectors import baostock_main_board_backfill as backfill


class TencentMainBoardBackfillTests(unittest.TestCase):
    def test_main_board_membership_classification(self):
        self.assertEqual(backfill.board_for("sh.600000"), "main_sh")
        self.assertEqual(backfill.board_for("sz.000001"), "main_sz")
        self.assertIsNone(backfill.board_for("sh.688001"))
        self.assertIsNone(backfill.board_for("sz.300001"))

    def test_point_in_time_pool_includes_st_and_only_main_boards(self):
        class Query:
            fields = ["code", "code_name"]
            error_code = "0"
            error_msg = ""

            def __init__(self):
                self.rows = [
                    {"code": "sh.600000", "code_name": "*ST样本"},
                    {"code": "sz.000001", "code_name": "平安银行"},
                    {"code": "sh.688001", "code_name": "科创板样本"},
                    {"code": "sz.300001", "code_name": "创业板样本"},
                ]
                self.index = -1

            def next(self):
                self.index += 1
                return self.index < len(self.rows)

            def get_row_data(self):
                row = self.rows[self.index]
                return [row[field] for field in self.fields]

        class Api:
            def query_all_stock(self, day):
                return Query()

        with patch.dict(backfill.BOARD_MINIMUMS, {"main_sh": 1, "main_sz": 1}), patch.object(
            backfill, "suspensions_on", return_value={}
        ):
            pools, _, exclusions = backfill._point_in_time_pools(Api(), ["2026-12-17"])
        self.assertEqual(pools["2026-12-17"]["main_sh"]["sh.600000"], "*ST样本")
        self.assertIn("sz.000001", pools["2026-12-17"]["main_sz"])
        self.assertEqual(exclusions["2026-12-17"], [])

    def test_point_in_time_pool_accepts_parallel_batched_results(self):
        class Api:
            def query_all_stock(self, day):
                raise AssertionError("parallel results should avoid a second BaoStock query")

        raw = {
            "2026-12-17": {
                "main_sh": {"sh.600000": "*ST样本"},
                "main_sz": {"sz.000001": "平安银行"},
            }
        }
        with patch.dict(backfill.BOARD_MINIMUMS, {"main_sh": 1, "main_sz": 1}), patch.object(
            backfill, "suspensions_on", return_value={}
        ):
            pools, _, exclusions = backfill._point_in_time_pools(
                Api(), ["2026-12-17"], raw_pools_by_day=raw
            )
        self.assertEqual(pools["2026-12-17"]["main_sh"]["sh.600000"], "*ST样本")
        self.assertEqual(pools["2026-12-17"]["main_sz"]["sz.000001"], "平安银行")
        self.assertEqual(exclusions["2026-12-17"], [])

    def test_parallel_universe_worker_count_respects_host_slot_limit(self):
        with self.assertRaises(ValueError):
            backfill._fetch_point_in_time_pools_parallel([], workers=6)

    def test_baostock_history_query_uses_unadjusted_daily_bars_and_preserves_amount(self):
        class Query:
            fields = ["date", "code", "open", "high", "low", "close", "volume", "amount", "tradestatus"]
            error_code = "0"
            error_msg = ""
            def __init__(self):
                self.rows = [
                    ["2023-12-15", "sh.600000", "9", "10", "8", "9.5", "1000", "9500", "1"],
                    ["2023-12-16", "sh.600000", "", "", "", "", "", "", "0"],
                    ["2023-12-18", "sh.600000", "9.5", "10", "9", "10", "1200", "11800", "1"],
                ]
                self.index = -1
            def next(self):
                self.index += 1
                return self.index < len(self.rows)
            def get_row_data(self):
                return self.rows[self.index]
        class Api:
            def query_history_k_data_plus(self, code, fields, **kwargs):
                self.args = (code, fields, kwargs)
                return Query()
        api = Api()
        rows, error = backfill._fetch_baostock_code_history(
            api, "sh.600000", "浦发银行", "2023-12-18", "2026-12-17"
        )
        self.assertIsNone(error)
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[1]["tradestatus"], "0")
        self.assertEqual(rows[1]["open"], "")
        self.assertEqual(rows[2]["amount"], "11800")
        self.assertEqual(rows[2]["tradestatus"], "1")
        self.assertIn("tradestatus", api.args[1])
        self.assertEqual(api.args[2]["adjustflag"], "3")
        self.assertEqual(api.args[2]["frequency"], "d")

    def test_limit_up_uses_main_board_and_st_price_limits(self):
        indexes = {"2026-12-16": 0, "2026-12-17": 1}
        row = {"date": "2026-12-17", "close": "11.00", "name": "普通股份"}
        self.assertEqual(backfill._limit_up_value(row, "10.00", "", indexes), "true")
        pre_reform_st = {
            "date": "2026-07-03", "close": "10.50", "name": "*ST风险"
        }
        self.assertEqual(
            backfill._limit_up_value(pre_reform_st, "10.00", "", indexes), "true"
        )
        post_reform_st = {
            "date": "2026-12-17", "close": "10.50", "name": "*ST风险"
        }
        self.assertEqual(
            backfill._limit_up_value(post_reform_st, "10.00", "", indexes), "false"
        )
        anomaly = {"date": "2026-12-17", "close": "13.00", "name": "普通股份"}
        self.assertEqual(
            backfill._limit_up_value(anomaly, "10.00", "", indexes), "unknown"
        )
        self.assertEqual(backfill._limit_up_value(row, None, "", indexes), "unknown")

    def test_first_delisting_consolidation_session_has_no_limit(self):
        row = {"date": "2026-12-17", "close": "11.00", "name": "退市某某"}
        self.assertEqual(
            backfill._limit_up_value(row, "10.00", "", {}, previous_name="某某股份"),
            "false",
        )
        self.assertEqual(
            backfill._limit_up_value(row, "10.00", "", {}, previous_name="退市某某"),
            "true",
        )

    def test_ipo_no_limit_sessions_are_false(self):
        indexes = {
            "2026-12-14": 0, "2026-12-15": 1, "2026-12-16": 2,
            "2026-12-17": 3, "2026-12-18": 4, "2026-12-21": 5,
        }
        row = {"date": "2026-12-17", "close": "20.00", "name": "新股"}
        self.assertEqual(
            backfill._limit_up_value(row, "10.00", "2026-12-14", indexes), "false"
        )
        row["date"] = "2026-12-21"
        row["close"] = "11.00"
        self.assertEqual(
            backfill._limit_up_value(row, "10.00", "2026-12-14", indexes), "true"
        )

    def test_snapshot_publish_backs_up_existing_file_and_persists_limit_flag(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "daily.csv"
            target.write_text("old,data\n1,2\n", encoding="utf-8")
            rows = [{
                "date": "2026-12-17", "code": "sh.600000", "name": "浦发银行",
                "open": "10", "high": "11", "low": "9", "close": "11",
                "volume": "1000", "amount": "11000", "is_limit_up": "true",
            }]
            result = backfill._publish_snapshot(target, rows, {"sh.600000"})
            self.assertTrue(Path(result["backup_path"]).is_file())
            with target.open(newline="", encoding="utf-8-sig") as stream:
                saved = list(csv.DictReader(stream))
            self.assertEqual(saved[0]["is_limit_up"], "true")
            self.assertEqual(result["rows"], 1)


if __name__ == "__main__":
    unittest.main()
