import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from datetime import datetime
from unittest.mock import patch

import pandas as pd

from ashare.orchestration import afternoon_1440_task as task


class Afternoon1440OrchestrationTests(unittest.TestCase):
    def test_analysis_failure_isolated_and_collection_fail_never_enters_strategy(self):
        stocks = [
            {"code": "600001", "sec_code": "sh.600001", "name": "分析异常样本", "board": "main_sh"},
            {"code": "600002", "sec_code": "sh.600002", "name": "正常样本", "board": "main_sh"},
            {"code": "600003", "sec_code": "sh.600003", "name": "采集失败样本", "board": "main_sh"},
        ]
        bars = [{"dt": datetime(2026, 12, 7, 14, 40), "open": 10.0, "close": 10.2,
                 "high": 10.3, "low": 9.9, "volume": 100.0}]
        collection = {
            "target_time": "14:40", "snapshot_version": "1440", "stocks": stocks,
            "results": [(stocks[0], bars, {}), (stocks[1], bars, {})],
            "errors": [{"code": "600003", "error": "target_bar_missing_after_two_requests"}],
            "valid_target_bars": 2, "raw_rows": 2, "parsed_rows": 2, "bad_rows": 0,
            "status": "PARTIAL", "collection_file": "boards/main_sh/snapshot.json",
            "collection_manifest_file": "market_snapshots/manifest.json",
            "collection_run_id": "test-1440-1", "collection_sha256": "abc",
            "collected_at_bj": "2026-12-07T14:40:00+08:00",
        }
        history = {stock["sec_code"]: pd.DataFrame([{"close": 10.0}] * 5) for stock in stocks}
        features = {"prior_five_daily_rows": [{}] * 5}
        valid_record = {
            "code": "600002", "name": "正常样本", "session_open": 10.0,
            "session_close": 10.2, "yesterday_close": 10.1, "session_low": 10.0,
            "today_vs_previous_day_volume_multiple": 2.0,
            "yesterday_vs_previous_3day_avg_multiple": 0.5, "ma5_deviation_pct": 3.0,
            "upper_shadow_ratio": 0.1, "pattern_A_pass": False, "pattern_B_pass": False,
            "limit_up_at_target": False, "final_candidate": False, "score_total": 42,
        }
        params = {
            "today_vs_prevday_min": 1.1, "today_vs_prevday_max": 3.5,
            "yesterday_volume_ratio_max": 0.85, "ma5_deviation_min": 0.0,
            "ma5_deviation_max": 6.0, "upper_shadow_ratio_max": 0.45,
        }
        with patch.dict(os.environ, {"ASHARE_RUN_ID": "test-1440-1"}):
            with patch.object(task, "load_intraday_board_snapshot", return_value=collection), \
                 patch.object(task, "load_history", return_value=history), \
                 patch.object(task, "extract_intraday_features", return_value=(features, "AVAILABLE")), \
                 patch.object(task, "prepare_strategy_input", return_value={}), \
                 patch.object(task, "execute_strategy", side_effect=[RuntimeError("isolated analysis error"), {"reason": "not_candidate"}]) as execute, \
                 patch.object(task, "to_report_payload", return_value=valid_record), \
                 patch.object(task, "P", params):
                result = task.scan_board("main_sh", "2026-12-07")

        self.assertEqual(execute.call_count, 2)
        self.assertEqual(result["universe_count"], 3)
        self.assertEqual(result["valid_target_bars"], 2)
        self.assertEqual(result["collection_fail_count"], 1)
        self.assertEqual(result["analysis_fail_count"], 1)
        self.assertEqual(result["failed_count"], 2)
        self.assertEqual(result["status"], "PARTIAL")
        self.assertEqual(result["strategy_evaluated_count"], 1)
        rows = {row["code"]: row for row in result["all_stock_rows"]}
        self.assertEqual(rows["600001"]["failure_stage"], "analysis")
        self.assertEqual(rows["600001"]["strategy_status"], "FAIL")
        self.assertEqual(rows["600003"]["failure_stage"], "collection")
        self.assertEqual(rows["600003"]["strategy_status"], "NOT_EVALUATED")
        self.assertNotIn("600003", [row.get("code") for row in result["validation_rows"]])
        self.assertEqual(result["candidate_count"], 0)


    def test_delivery_outcomes_update_summary_without_mutating_archived_report_snapshot(self):
        with tempfile.TemporaryDirectory() as temp:
            report_path = Path(temp) / "four_board_afternoon_report.json"
            report_path.write_text(
                json.dumps({
                    "email_status": "NOT_SENT_SIMULATION",
                    "archive_status": "DISPATCHED_IN_PARALLEL",
                }),
                encoding="utf-8",
            )
            frozen_report_sha = hashlib.sha256(report_path.read_bytes()).hexdigest()
            summary = {
                "email_status": "NOT_SENT_SIMULATION",
                "archive_status": "DISPATCHED_IN_PARALLEL",
            }
            summary_path = Path(temp) / "run_summary.json"
            summary_path.write_text(json.dumps(summary), encoding="utf-8")
            frozen_summary_sha = hashlib.sha256(summary_path.read_bytes()).hexdigest()
            task._update_delivery_summary(
                summary,
                "NOT_SENT_SIMULATION",
                {
                    "status": "ARCHIVED",
                    "path": "test/intraday/2026/2026-12-09/test-1",
                    "commit_sha": "content-sha",
                    "receipt_commit_sha": "receipt-sha",
                },
                "2026-12-09T15:00:00+08:00",
            )
            self.assertEqual(
                hashlib.sha256(report_path.read_bytes()).hexdigest(),
                frozen_report_sha,
            )
            self.assertEqual(
                hashlib.sha256(summary_path.read_bytes()).hexdigest(),
                frozen_summary_sha,
            )
            self.assertEqual(summary["archive_status"], "ARCHIVED")
            self.assertEqual(summary["archive_commit_sha"], "content-sha")
            self.assertEqual(summary["archive_receipt_commit_sha"], "receipt-sha")


if __name__ == "__main__":
    unittest.main()
