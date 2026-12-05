import tempfile
import json
import unittest
from pathlib import Path
from datetime import datetime
from unittest.mock import patch

from collect_daily_market_context import common_daily_dates, main
from ashare.storage.availability import write_trade_calendar_manifest


class DailyMarketContextEntryTests(unittest.TestCase):
    def test_uses_only_common_dates_across_all_four_boards(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for board in ("main_sh", "main_sz", "chinext", "star"):
                folder = root / "boards" / board / "daily"
                folder.mkdir(parents=True)
                (folder / "2026-12-03.csv").write_text("date,code\n", encoding="utf-8")
                (folder / "2026-12-04.csv").write_text("date,code\n", encoding="utf-8")
            (root / "boards" / "star" / "daily" / "2026-12-04.csv").unlink()
            self.assertEqual(common_daily_dates(root), ["2026-12-03"])

    @patch("collect_daily_market_context.results_root")
    @patch("collect_daily_market_context.data_root")
    def test_main_records_skip_when_four_board_calendar_is_incomplete(self, data_root_mock, results_root_mock):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "boards/main_sh/daily").mkdir(parents=True)
            (root / "boards/main_sh/daily/2026-12-04.csv").write_text("date,code\\n", encoding="utf-8")
            output = root / "results"
            output.mkdir(parents=True)
            data_root_mock.return_value = root
            results_root_mock.return_value = output
            self.assertEqual(main(), 0)
            report = json.loads((output / "collection_status.json").read_text(encoding="utf-8"))
            self.assertEqual(report["status"], "SKIPPED_INCOMPLETE_FOUR_BOARD_CALENDAR")

    @patch("collect_daily_market_context.MarketContextCollector")
    @patch("collect_daily_market_context.datetime")
    @patch("collect_daily_market_context.results_root")
    @patch("collect_daily_market_context.data_root")
    def test_main_uses_authoritative_sessions_even_when_old_daily_files_are_missing(
        self, data_root_mock, results_root_mock, datetime_mock, collector_class
    ):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            output = root / "results"
            output.mkdir(parents=True)
            today = "2026-12-05"
            sessions = ["2026-11-27", "2026-11-30", "2026-12-01",
                        "2026-12-02", "2026-12-03", today]
            for board in ("main_sh", "main_sz", "chinext", "star"):
                folder = root / "boards" / board / "daily"
                folder.mkdir(parents=True)
                # Only today's daily file is present; older missing sessions must not be skipped.
                (folder / f"{today}.csv").write_text("date,code\\n", encoding="utf-8")
                write_trade_calendar_manifest(
                    board, sessions, data_dir=root,
                    available_at="2026-12-05T15:30:00+08:00",
                    collection_id="daily-context-test",
                )
            data_root_mock.return_value = root
            results_root_mock.return_value = output
            datetime_mock.now.return_value = datetime.fromisoformat("2026-12-05T15:40:00+08:00")
            collector_class.return_value.collect.return_value = {
                "sector_master": {"status": "PASS"},
                "sector_daily": {"status": "PASS"},
                "sector_capital_flow": {"status": "PASS"},
                "sector_membership": {"status": "PASS"},
            }

            self.assertEqual(main(), 0)
            kwargs = collector_class.return_value.collect.call_args.kwargs
            self.assertEqual(kwargs["trade_dates"], sessions)
            report = json.loads((output / "collection_status.json").read_text(encoding="utf-8"))
            self.assertEqual(report["trade_dates_requested"], sessions)

    @patch("collect_daily_market_context.MarketContextCollector")
    @patch("collect_daily_market_context.datetime")
    @patch("collect_daily_market_context.results_root")
    @patch("collect_daily_market_context.data_root")
    def test_partial_capital_flow_cannot_be_reported_as_full_pass(
        self, data_root_mock, results_root_mock, datetime_mock, collector_class
    ):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            output = root / "results"
            output.mkdir(parents=True)
            today = "2026-12-05"
            sessions = ["2026-11-27", "2026-11-30", "2026-12-01",
                        "2026-12-02", "2026-12-03", today]
            for board in ("main_sh", "main_sz", "chinext", "star"):
                folder = root / "boards" / board / "daily"
                folder.mkdir(parents=True)
                (folder / f"{today}.csv").write_text("date,code\\n", encoding="utf-8")
                write_trade_calendar_manifest(
                    board, sessions, data_dir=root,
                    available_at="2026-12-05T15:30:00+08:00",
                    collection_id="daily-context-flow-partial-test",
                )
            data_root_mock.return_value = root
            results_root_mock.return_value = output
            datetime_mock.now.return_value = datetime.fromisoformat("2026-12-05T15:40:00+08:00")
            collector_class.return_value.collect.return_value = {
                "sector_master": {"status": "PASS"},
                "sector_daily": {"status": "PASS"},
                "sector_capital_flow": {"status": "PARTIAL"},
                "sector_membership": {"status": "PASS"},
            }

            self.assertEqual(main(), 1)
            report = json.loads((output / "collection_status.json").read_text(encoding="utf-8"))
            self.assertEqual(report["status"], "PARTIAL")
            self.assertEqual(report["sector_capital_flow"]["status"], "PARTIAL")

    def test_fails_when_a_board_has_no_canonical_daily_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for board in ("main_sh", "main_sz", "chinext", "star"):
                (root / "boards" / board / "daily").mkdir(parents=True)
            with self.assertRaises(RuntimeError):
                common_daily_dates(root)


if __name__ == "__main__":
    unittest.main()
