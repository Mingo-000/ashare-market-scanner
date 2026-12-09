import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ashare.reporting.lifecycle import _archive_payload, _select_archive_files, archive_report, validate_report, write_manifest


class ReportingLifecycleTests(unittest.TestCase):
    def test_opening_collection_report_validates_csv_accounting(self):
        import tempfile
        from pathlib import Path
        from ashare.reporting.lifecycle import finalize_report
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "opening_collection_report.json").write_text("{}", encoding="utf-8")
            (root / "report.md").write_text("# report", encoding="utf-8")
            (root / "opening_bars.csv").write_text("code,bar\n600001,1\n600001,2\n600001,3\n", encoding="utf-8")
            (root / "failed_codes.csv").write_text("code,status\n", encoding="utf-8")
            (root / "email_body.html").write_text("<html></html>", encoding="utf-8")
            (root / "email_body.txt").write_text("report", encoding="utf-8")
            report = {"trade_date":"2026-12-08","overall_status":"PASS","pool_count":1,
                      "complete_stock_count":1,"failed_stock_count":0,"saved_bar_count":3}
            quality = finalize_report("opening_collection", report, root, [
                "opening_collection_report.json","report.md","opening_bars.csv",
                "failed_codes.csv","email_body.html","email_body.txt"])
            self.assertEqual(quality["status"], "PASS", quality["errors"])

    def test_missing_artifact_fails_quality_gate(self):
        with tempfile.TemporaryDirectory() as temp:
            result = validate_report("intraday", {"trade_date": "2026-12-07", "boards": []},
                                     Path(temp), ["report.md"])
        self.assertEqual(result["status"], "FAIL")
        self.assertIn("missing_required_file:report.md", result["errors"])

    def test_manifest_records_versions_and_archive_target(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "report.md").write_text("# test", encoding="utf-8")
            quality = {"status": "PASS", "artifacts": [{"path": "report.md", "sha256": "abc"}]}
            path = write_manifest("intraday", {"trade_date": "2026-12-07"}, root, quality,
                                  run_id="run-123", code_sha="deadbeef")
            manifest = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(manifest["run_id"], "run-123")
            self.assertEqual(manifest["code_sha"], "deadbeef")
            self.assertEqual(manifest["archive"]["branch"], "reports")
            self.assertNotIn("SMTP_PASSWORD", json.dumps(manifest))

    def test_passing_test_report_manifest_is_not_marked_formal(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "report.md").write_text("# isolated test", encoding="utf-8")
            quality = {"status": "PASS", "artifacts": [{"path": "report.md", "sha256": "abc"}]}
            path = write_manifest("test", {"trade_date": "2026-12-07"}, root, quality,
                                  run_id="test-run-1", code_sha="deadbeef")
            manifest = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(manifest["status"], "TEST")
        self.assertEqual(manifest["archive"]["branch"], "reports")

    def test_large_json_is_gzipped_for_archive_without_changing_local_file(self):
        import gzip
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path = root / "large_report.json"
            original = b'{"rows":"' + (b"repeated-report-row," * 600000) + b'"}'
            path.write_bytes(original)
            archived_path, payload, metadata = _archive_payload(path, path.name)
            self.assertEqual(archived_path, "large_report.json.gz")
            self.assertEqual(gzip.decompress(payload), original)
            self.assertEqual(metadata["original_size_bytes"], len(original))
            self.assertEqual(metadata["compressed_size_bytes"], len(payload))
            self.assertEqual(path.read_bytes(), original)

    def test_auction_diagnostic_report_passes_artifact_gate_with_missing_market_data(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "auction_full_pool_analysis.csv").write_text("code,name\n", encoding="utf-8")
            report = {
                "trade_date": "2026-12-09",
                "pool_count": 0,
                "data_quality_status": "FAIL",
                "market_context": {
                    "status": "MISSING",
                    "input_completeness_status": "PARTIAL",
                },
            }
            result = validate_report("auction", report, root, [])
            manifest_path = write_manifest(
                "auction", report, root, result, run_id="auction-test",
            )
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(result["status"], "PASS", result["errors"])
        self.assertEqual(manifest["status"], "DIAGNOSTIC_NOT_FORMAL")

    def test_intraday_candidate_below_80_does_not_require_a_chart(self):
        with tempfile.TemporaryDirectory() as temp:
            report = {
                "trade_date": "2026-12-07",
                "overall_status": "PASS",
                "selected_boards": ["main_sh"],
                "market_context": {"status": "PASS"},
                "boards": [{
                    "board": "main_sh", "status": "PASS", "valid_target_bars": 1,
                    "candidates": [{"code": "600001", "score_total": 79, "chart_file": ""}],
                }],
            }
            result = validate_report("intraday", report, Path(temp), [])
        self.assertEqual(result["status"], "PASS")

    def test_intraday_image_requirement_is_capacity_not_score_threshold(self):
        with tempfile.TemporaryDirectory() as temp:
            report = {
                "trade_date": "2026-12-07",
                "overall_status": "PASS",
                "selected_boards": ["main_sh"],
                "chart_selection": {"generated_image_count": 0},
                "market_context": {"status": "PASS"},
                "boards": [{
                    "board": "main_sh", "status": "PASS", "valid_target_bars": 1,
                    "candidates": [
                        {"code": "600001", "score_total": 0, "chart_file": ""},
                        {"code": "600002", "score_total": 80, "chart_file": ""},
                        {"code": "600003", "score_total": 100, "chart_file": ""},
                    ],
                }],
            }
            result = validate_report("intraday", report, Path(temp), [])
        self.assertEqual(result["status"], "PASS")
        self.assertFalse(any("missing_candidate_chart" in item for item in result["errors"]))
        self.assertEqual(result["status"], "PASS")

    def test_partial_report_is_deliverable_when_market_context_is_missing(self):
        report = {
            "trade_date": "2026-12-07", "overall_status": "PARTIAL",
            "data_quality_status": "FAIL",
            "selected_boards": ["main_sh", "star"], "market_context": {"status": "MISSING"},
            "chart_selection": {"generated_image_count": 0},
            "boards": [
                {"board": "main_sh", "status": "PARTIAL", "universe_count": 2, "valid_target_bars": 1,
                 "collection_fail_count": 1, "analysis_fail_count": 0, "candidates": []},
                {"board": "star", "status": "FAILED", "universe_count": 1, "valid_target_bars": 0,
                 "collection_fail_count": 1, "analysis_fail_count": 0, "candidates": []},
            ],
        }
        with tempfile.TemporaryDirectory() as temp:
            result = validate_report("intraday", report, Path(temp), [])
        self.assertEqual(result["status"], "PASS", result["errors"])

    def test_all_market_csv_must_cover_every_selected_board_universe_member(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "全市场逐股筛选结果.csv").write_text(
                "code,name\n600001,测试股份\n", encoding="utf-8"
            )
            report = {
                "trade_date": "2026-12-07", "overall_status": "PARTIAL",
                "selected_boards": ["main_sh"], "csv_universe_rows": 1,
                "market_context": {"status": "PASS"},
                "boards": [{"board": "main_sh", "status": "PARTIAL",
                    "universe_count": 2, "valid_target_bars": 1, "candidates": []}],
            }
            result = validate_report("intraday", report, root, [])
        self.assertEqual(result["status"], "FAIL")
        self.assertTrue(any("all_market_universe_count_mismatch:1!=2" in e for e in result["errors"]))

    def test_single_board_report_does_not_require_unselected_boards(self):
        report = {
            "trade_date": "2026-12-07", "overall_status": "PASS",
            "selected_boards": ["main_sh"], "market_context": {"status": "PASS"},
            "chart_selection": {"generated_image_count": 0},
            "boards": [{"board": "main_sh", "status": "PASS", "universe_count": 1,
                        "valid_target_bars": 1, "candidates": []}],
        }
        with tempfile.TemporaryDirectory() as temp:
            result = validate_report("intraday", report, Path(temp), [])
        self.assertEqual(result["status"], "PASS", result["errors"])

    def test_all_four_board_report_passes_when_all_selected_boards_are_valid(self):
        boards = ["main_sh", "main_sz", "chinext", "star"]
        report = {
            "trade_date": "2026-12-07", "overall_status": "PASS",
            "selected_boards": boards, "market_context": {"status": "PASS"},
            "chart_selection": {"generated_image_count": 0},
            "boards": [{"board": board, "status": "PASS", "universe_count": 1,
                        "valid_target_bars": 1, "candidates": []} for board in boards],
        }
        with tempfile.TemporaryDirectory() as temp:
            result = validate_report("intraday", report, Path(temp), [])
        self.assertEqual(result["status"], "PASS", result["errors"])

    def test_intraday_github_archive_excludes_chart_images(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "report.json").write_text("{}", encoding="utf-8")
            (root / "charts").mkdir()
            (root / "charts" / "600001.png").write_bytes(b"chart")
            selected, excluded = _select_archive_files("intraday", root)
        self.assertEqual([p.name for p in selected], ["report.json"])
        self.assertEqual(excluded, ["charts/600001.png"])

    def test_other_archive_types_keep_chart_images(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "report.json").write_text("{}", encoding="utf-8")
            (root / "charts").mkdir()
            (root / "charts" / "600001.png").write_bytes(b"chart")
            selected, excluded = _select_archive_files("daily_close", root)
        self.assertEqual({p.relative_to(root).as_posix() for p in selected},
                         {"report.json", "charts/600001.png"})
        self.assertEqual(excluded, [])

    def test_archive_without_write_token_is_explicitly_blocked(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "manifest.json").write_text(json.dumps({
                "quality": {"status": "PASS"}, "archive": {"status": "PENDING"}
            }), encoding="utf-8")
            with patch.dict(os.environ, {}, clear=True):
                result = archive_report("intraday", "2026-12-07", "run-1", root)
            manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(result["status"], "BLOCKED_MISSING_WRITE_TOKEN")
        self.assertEqual(manifest["archive"]["status"], "BLOCKED_MISSING_WRITE_TOKEN")


if __name__ == "__main__":
    unittest.main()
