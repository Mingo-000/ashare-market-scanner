import json
import tempfile
import unittest
from pathlib import Path

from ashare.reporting.rebuild import rebuild_report


class ReportingRebuildTests(unittest.TestCase):
    def test_rebuild_intraday_from_saved_json_without_upstream_execution(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); source = root / "source"; output = root / "rebuilt"
            source.mkdir()
            report = {"trade_date": "2026-12-07", "candidate_total": 0,
                "overall_status": "PASS", "email_status": "NOT_SENT_SIMULATION", "csv_universe_rows": 1,
                "limit_up_total": 0, "ab_candidate_total": 0, "overlap_total": 0,
                "selected_boards": ["main_sh"], "board_selection": "SH",
                "market_context": {"status": "PASS", "summary": {}},
                "boards": [{"board":"main_sh","board_name":"沪市主板","status":"PASS",
                    "universe_count":1,"valid_target_bars":1,"coverage":1.0,"candidate_count":0,
                    "filter_stages":[],"candidates":[],"all_stock_rows":[{"code":"600001","name":"测试股","data_status":"AVAILABLE","strategy_status":"NOT_EVALUATED","final_candidate":False}]}]}
            (source / "four_board_afternoon_report.json").write_text(
                json.dumps(report, ensure_ascii=False), encoding="utf-8")
            result = rebuild_report("intraday", source, output)
            manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
            self.assertTrue((output / "email_body.html").is_file())
        self.assertEqual(result["status"], "REBUILT")
        self.assertEqual(manifest["quality"]["status"], "PASS")

    def test_rebuild_daily_close_from_saved_json_and_csv_only(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); source = root / "source"; output = root / "rebuilt"
            source.mkdir()
            report = {"trade_date": "2026-12-07", "candidate_count": 0,
                "limit_up_pool_count": 0, "main_board_universe_rows": 0,
                "board_status": {"main_sh": {"status": "OK"}, "main_sz": {"status": "OK"}},
                "market_context": {"status": "PASS", "summary": {}}, "candidates": []}
            (source / "four_board_daily_close_report.json").write_text(
                json.dumps(report, ensure_ascii=False), encoding="utf-8")
            for name in ("沪深主板AB与收盘涨停交集.csv", "沪深主板全市场逐股筛选结果.csv",
                         "close_candidates.csv", "limit_up_candidates.csv"):
                (source / name).write_text("message\n", encoding="utf-8")
            result = rebuild_report("daily_close", source, output)
            manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
            self.assertTrue((output / "email_body.txt").is_file())
        self.assertEqual(result["status"], "REBUILT")
        self.assertEqual(manifest["quality"]["status"], "PASS")


if __name__ == "__main__":
    unittest.main()
