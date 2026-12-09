import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from ashare.orchestration.auction_analysis_task import run_auction_analysis
from ashare.orchestration.run_receipts import record_collection_receipt


class AuctionAnalysisOrchestrationTests(unittest.TestCase):
    def test_reads_persisted_inputs_calls_analysis_and_strategy_and_saves_manifest(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "data"
            results = Path(temp) / "results"
            auction_dir = root / "auction_daily"
            auction_dir.mkdir(parents=True)
            close_run = results / "four-board-daily-close" / "run-1"
            close_run.mkdir(parents=True)

            signal_date = "2026-12-03"
            trade_date = "2026-12-04"
            pd.DataFrame([{
                "trade_date": signal_date, "signal_date": signal_date,
                "board": "main_sh", "code": "600001", "name": "测试股票",
                "previous_close": 10.0, "previous_volume_shares": 100000,
            }]).to_csv(auction_dir / f"{signal_date}_pool.csv", index=False, encoding="utf-8-sig")
            pd.DataFrame([{
                "trade_date": trade_date, "signal_date": signal_date,
                "board": "main_sh", "code": "600001", "name": "测试股票",
                "row_status": "COMPLETE",
                "record_type": "auction_final_result_source_0926",
                "source_timestamp": f"{trade_date} 09:26:00",
                "business_signal_time": "09:25",
                "auction_price": 10.2, "previous_close": 10.0,
                "auction_change_pct": 2.0, "auction_volume": 500,
                "auction_volume_shares": 50000,
                "auction_volume_to_prevday_pct": 50.0,
                "auction_amount": 510000, "auction_amount_unit": "UNVERIFIED",
                "error": "",
            }]).to_csv(auction_dir / f"{trade_date}_final.csv", index=False, encoding="utf-8-sig")
            pd.DataFrame([{
                "trade_date": signal_date, "signal_date": signal_date,
                "board": "main_sh", "code": "600001", "name": "测试股票",
                "pattern_A": True, "pattern_B": False,
            }]).to_csv(close_run / "close_candidates.csv", index=False, encoding="utf-8-sig")
            (auction_dir / f"{trade_date}_report.json").write_text(
                json.dumps({"raw_snapshot_status": "COMPLETE", "raw_snapshot_status_counts": {"complete": 1}}),
                encoding="utf-8",
            )
            (close_run / "four_board_daily_close_report.json").write_text(
                '{"trade_date":"2026-12-03"}', encoding="utf-8"
            )

            history = pd.DataFrame([
                {"date": day, "code": "600001",
                 "open": 9.5, "high": 10.1, "low": 9.4, "close": 10.0,
                 "volume": 100000 + index}
                for index, day in enumerate((
                    "2026-11-26", "2026-11-27", "2026-11-30",
                    "2026-12-01", "2026-12-02", "2026-12-03"
                ))
            ])
            def results_path(namespace):
                return results / namespace / "current"

            market_snapshot = root / "market_context" / "sina_sectors" / "daily" / f"{trade_date}_0926.csv"
            market_snapshot.parent.mkdir(parents=True, exist_ok=True)
            market_snapshot.write_text("sector,value\\nindustry,1\\n", encoding="utf-8")
            run_env = {
                "COLLECT_MARKET": "true", "ASHARE_DISABLE_NOTIFICATIONS": "1",
                "ASHARE_RUN_ID": "test-run", "ASHARE_RUN_ATTEMPT": "1",
                "ASHARE_GITHUB_SHA": "a" * 40,
            }
            with patch.dict(os.environ, run_env, clear=True), \
                 patch("ashare.orchestration.run_receipts.results_root", side_effect=results_path):
                record_collection_receipt(
                    "auction_0926", trade_date, "auction_data", "PASS",
                    {"snapshot_path": str(auction_dir / f"{trade_date}_final.csv"),
                     "report_path": str(auction_dir / f"{trade_date}_report.json")},
                )
                record_collection_receipt(
                    "auction_0926", trade_date, "market_context_0926", "PASS",
                    {"snapshot_path": str(market_snapshot)},
                )
                with patch("ashare.orchestration.auction_analysis_task.data_root", return_value=root), \
                     patch("ashare.orchestration.auction_analysis_task.results_root", side_effect=results_path), \
                     patch("ashare.orchestration.auction_analysis_task.load_board_daily_bars", return_value=history), \
                     patch("ashare.analysis.data_access.market_snapshots.data_root", return_value=root), \
                     patch("ashare.orchestration.auction_analysis_task.analyze_market_context", return_value={
                         "status": "MISSING", "summary": {}, "missing_files": ["sector_daily:NOT_FOUND"],
                         "stock_context": {},
                     }), \
                     patch("ashare.analysis.auction.attach_stock_context", side_effect=lambda row, context: row):
                    result = run_auction_analysis(trade_date)

            self.assertEqual(result["record_count"], 1)
            self.assertEqual(result["analyzed_count"], 1)
            self.assertEqual(result["status"], "PARTIAL")
            self.assertEqual(result["missing_sources"], ["market_context_0926_run_verification"])
            self.assertEqual(result["data_quality_status"], "FAIL")
            self.assertEqual(result["notification"], "NOT_SENT_SIMULATION")
            self.assertEqual(result["report_quality"], "PASS")
            self.assertEqual(result["archive_status"], "BLOCKED_MISSING_WRITE_TOKEN")
            self.assertTrue(Path(result["json_file"]).is_file())
            self.assertTrue(Path(result["csv_file"]).is_file())
            self.assertTrue(Path(result["manifest_file"]).is_file())
            report_manifest = json.loads(
                (Path(result["report_dir"]) / "manifest.json").read_text(encoding="utf-8")
            )
            self.assertEqual(
                report_manifest["archive"]["status"],
                "BLOCKED_MISSING_WRITE_TOKEN",
            )
            saved = pd.read_csv(result["csv_file"], encoding="utf-8-sig")
            self.assertEqual(saved.iloc[0]["strategy_input_status"], "READY_FOR_CONTEXTUAL_EVALUATION")
            self.assertFalse(bool(saved.iloc[0]["auction_change_is_hard_gate"]))


if __name__ == "__main__":
    unittest.main()
