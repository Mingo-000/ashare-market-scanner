import csv
import tempfile
import unittest
from pathlib import Path
from datetime import datetime

from ashare.analysis.auction_market_context_io import load_auction_market_context, _latest_snapshot_pair, _authoritative_trade_dates
from ashare.storage.availability import write_daily_availability_manifest, write_trade_calendar_manifest


class AuctionMarketContextIOTests(unittest.TestCase):
    def _write(self, path, rows):
        path.parent.mkdir(parents=True, exist_ok=True)
        if not rows:
            return
        with path.open("w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)

    def _write_other_board_calendar(self, root, dates):
        for board in ("main_sz", "chinext", "star"):
            folder = root / "boards" / board / "daily"
            folder.mkdir(parents=True, exist_ok=True)
            for day in dates:
                (folder / f"{day}.csv").write_text("date,code\\n", encoding="utf-8-sig")
        for board in ("main_sh", "main_sz", "chinext", "star"):
            write_trade_calendar_manifest(
                board, dates, data_dir=root,
                available_at="2026-12-04T16:30:00+08:00",
                collection_id="calendar-fixture",
            )

    def test_loads_only_point_in_time_rows_and_stock_bar_provenance(self):
        dates = ["2026-11-27", "2026-11-30", "2026-12-01",
                 "2026-12-02", "2026-12-03", "2026-12-04"]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sector_rows = []
            stock_rows = []
            other_stock_rows = []
            for i, day in enumerate(dates):
                sector_rows.append({
                    "trade_date": day, "source": "eastmoney", "sector_type": "industry",
                    "sector_code": "BK1001", "sector_name": "行业A",
                    "open": 10 + i * .1, "high": 10.5 + i * .1,
                    "low": 9.5 + i * .1, "close": 10.1 + i * .1,
                    "volume": 1000 + i * 100, "amount": 10000 + i * 1000,
                    "change_pct": 1 + i * .1, "collected_at": day + "T16:00:00+08:00",
                })
                stock_rows.append({
                    "date": day, "code": "600001", "name": "测试",
                    "open": 10 + i * .1, "high": 10.5 + i * .1,
                    "low": 9.5 + i * .1, "close": 10.1 + i * .1,
                    "preclose": 10, "volume": 2000 + i * 200,
                    "amount": 20000 + i * 2000, "tradestatus": 1,
                })
                other_stock_rows.append({
                    "date": day, "code": "600002", "name": "测试2",
                    "open": 10.2 - i * .05, "high": 10.5 - i * .05,
                    "low": 9.5 - i * .05, "close": 10.1 - i * .05,
                    "preclose": 10, "volume": 1500 + i * 100,
                    "amount": 15000 + i * 1000, "tradestatus": 1,
                })
                self._write(root / "market_context/eastmoney_sectors/daily" / f"{day}.csv",
                            [sector_rows[-1]])
                self._write(root / "boards/main_sh/daily" / f"{day}.csv", [stock_rows[-1], other_stock_rows[-1]])

            self._write_other_board_calendar(root, dates)
            self._write(
                root / "market_context/eastmoney_sectors/daily/2026-12-04_partial_162000000000.csv",
                [{"trade_date": "2026-12-04", "source": "eastmoney",
                  "sector_type": "industry", "sector_code": "BK1002", "sector_name": "行业B",
                  "open": 10, "high": 11, "low": 9, "close": 10.8,
                  "volume": 1200, "amount": 12000, "change_pct": 2.0,
                  "collected_at": "2026-12-04T16:20:00+08:00",
                  "snapshot_expected_count": "2", "snapshot_received_count": "1",
                  "snapshot_complete": "False", "collection_token": "162000000000"}],
            )
            self._write(
                root / "market_context/eastmoney_sectors/capital_flow/2026-12-04_partial_162100000000.csv",
                [{"trade_date": "2026-12-04", "sector_type": "industry",
                  "sector_code": "BK1002", "main_net_inflow": "250",
                  "flow_methodology": "eastmoney_vendor_estimate",
                  "collected_at": "2026-12-04T16:21:00+08:00",
                  "snapshot_expected_count": "2", "snapshot_received_count": "1",
                  "snapshot_complete": "False", "collection_token": "162100000000"}],
            )
            self._write(
                root / "market_context/eastmoney_sectors/members/current_2026-12-04_161000000000.csv",
                [{"snapshot_date": "2026-12-04", "source": "eastmoney_current_snapshot",
                  "sector_type": "industry", "sector_code": "BK1001", "stock_code": "600001",
                  "historical_membership": "False", "collected_at": "2026-12-04T16:10:00+08:00"},
                 {"snapshot_date": "2026-12-04", "source": "eastmoney_current_snapshot",
                  "sector_type": "industry", "sector_code": "BK1001", "stock_code": "600002",
                  "historical_membership": "False", "collected_at": "2026-12-04T16:10:00+08:00"}],
            )
            self._write(
                root / "market_context/eastmoney_sectors/sector_master_snapshot_2026-12-04_161000000000.csv",
                [{"snapshot_date": "2026-12-04", "sector_type": "industry",
                  "sector_code": "BK1001", "reported_total": "2", "snapshot_complete": "True",
                  "membership_reported_total": "3", "membership_complete": "False",
                  "collected_at": "2026-12-04T16:10:00+08:00"},
                 {"snapshot_date": "2026-12-04", "sector_type": "industry",
                  "sector_code": "BK1002", "reported_total": "2", "snapshot_complete": "True",
                  "membership_reported_total": "1", "membership_complete": "False",
                  "collected_at": "2026-12-04T16:10:00+08:00"}],
            )
            self._write(
                root / "market_context/eastmoney_sectors/members/current_2026-12-04_160000000000.csv",
                [{"snapshot_date": "2026-12-04", "source": "eastmoney_current_snapshot",
                  "sector_type": "industry", "sector_code": "BK1001", "stock_code": "600003",
                  "historical_membership": "False", "collected_at": "2026-12-04T16:00:00+08:00"}],
            )
            self._write(
                root / "market_context/eastmoney_sectors/members/current_2026-12-04_092700.csv",
                [{"snapshot_date": "2026-12-04", "source": "eastmoney_current_snapshot",
                  "sector_type": "industry", "sector_code": "BK1001", "stock_code": "600001",
                  "historical_membership": "False", "collected_at": "2026-12-05T09:27:00+08:00"},
                 {"snapshot_date": "2026-12-04", "source": "eastmoney_current_snapshot",
                  "sector_type": "industry", "sector_code": "BK1001", "stock_code": "600002",
                  "historical_membership": "False", "collected_at": "2026-12-05T09:27:00+08:00"},
                 {"snapshot_date": "2026-12-04", "source": "eastmoney_current_snapshot",
                  "sector_type": "industry", "sector_code": "BK1001", "stock_code": "600003",
                  "historical_membership": "False", "collected_at": "2026-12-05T09:27:00+08:00"}],
            )
            self._write(
                root / "market_context/eastmoney_sectors/capital_flow/2026-12-04.csv",
                [{"trade_date": "2026-12-04", "sector_type": "industry",
                  "sector_code": "BK1001", "main_net_inflow": "1234",
                  "flow_methodology": "eastmoney_vendor_estimate",
                  "collected_at": "2026-12-04T16:05:00+08:00"}],
            )
            manifest = write_daily_availability_manifest(
                "main_sh", stock_rows + other_stock_rows, data_dir=root,
                available_at="2026-12-04T16:30:00+08:00", collection_id="unit-test",
            )
            self.assertEqual(manifest["rows"], 12)

            result = load_auction_market_context(
                "2026-12-04", ["600001"],
                decision_at="2026-12-05T09:26:00+08:00", data_dir=root,
            )[0]
            self.assertEqual(result["market_context_status"], "AVAILABLE")
            self.assertEqual(result["industry_context"], "AVAILABLE")
            self.assertIsNotNone(result["stock_vs_industry_1d"])
            self.assertIsNotNone(result["stock_volume_vs_prev5_avg_pct"])
            self.assertEqual(result["available_at"], "2026-12-04T16:30:00+08:00")
            self.assertEqual(result["industry_breadth_up_count"], 1)
            self.assertEqual(result["industry_breadth_down_count"], 1)
            self.assertEqual(result["industry_breadth_flat_count"], 0)
            self.assertEqual(result["industry_breadth_sample_count"], 2)
            self.assertEqual(result["industry_breadth_member_count"], 3)
            self.assertEqual(result["industry_breadth_members_received_count"], 2)
            self.assertFalse(result["industry_breadth_membership_complete"])
            self.assertEqual(result["industry_rank_scope"], "FULL_UNIVERSE")
            self.assertEqual(result["industry_rank_universe_count"], 2)
            self.assertEqual(result["industry_rank_5d_scope"], "PROVIDED_ROWS_ONLY")
            self.assertEqual(result["industry_rank_5d_universe_count"], 1)
            self.assertEqual(result["industry_universe_expected_count"], 2)
            self.assertTrue(result["industry_universe_master_complete"])
            self.assertEqual(result["industry_daily_received_count"], 2)
            self.assertAlmostEqual(result["industry_daily_coverage_pct"], 100.0)
            self.assertEqual(result["industry_flow_received_count"], 2)
            self.assertAlmostEqual(result["industry_flow_coverage_pct"], 100.0)
            self.assertAlmostEqual(result["industry_breadth_coverage_pct"], 200.0 / 3.0)
            self.assertGreater(result["industry_top_constituent_change_pct"], 0)

    def test_excludes_stock_bars_collected_after_decision(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            day = "2026-12-04"
            self._write(root / "boards/main_sh/daily" / f"{day}.csv", [{
                "date": day, "code": "600001", "open": 10, "high": 11,
                "low": 9, "close": 10.5, "volume": 100, "amount": 1000,
            }])
            self._write_other_board_calendar(root, [day])
            write_daily_availability_manifest(
                "main_sh", [{"date": day, "code": "600001"}], data_dir=root,
                available_at="2026-12-05T09:27:00+08:00", collection_id="late",
            )
            result = load_auction_market_context(
                day, ["600001"], decision_at="2026-12-05T09:26:00+08:00",
                data_dir=root,
            )[0]
            self.assertIsNone(result["stock_vs_industry_1d"])
            self.assertEqual(result["market_context_status"], "NOT_AVAILABLE")

    def test_rejects_missing_or_mismatched_authoritative_board_calendars(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dates = ["2026-12-03", "2026-12-04"]
            for board in ("main_sh", "main_sz", "chinext"):
                write_trade_calendar_manifest(
                    board, dates, data_dir=root,
                    available_at="2026-12-04T16:30:00+08:00",
                    collection_id="same",
                )
            with self.assertRaisesRegex(ValueError, "calendar manifest for star"):
                load_auction_market_context(
                    "2026-12-04", ["600001"],
                    decision_at="2026-12-05T09:26:00+08:00", data_dir=root,
                )

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dates = ["2026-12-03", "2026-12-04"]
            for board in ("main_sh", "main_sz", "chinext", "star"):
                write_trade_calendar_manifest(
                    board, dates if board != "star" else ["2026-12-02", *dates],
                    data_dir=root, available_at="2026-12-04T16:30:00+08:00",
                    collection_id="same",
                )
            with self.assertRaisesRegex(ValueError, "calendar manifests do not match"):
                load_auction_market_context(
                    "2026-12-04", ["600001"],
                    decision_at="2026-12-05T09:26:00+08:00", data_dir=root,
                )

    def test_missing_common_daily_bar_does_not_shorten_authoritative_calendar(self):
        dates = ["2026-11-27", "2026-11-30", "2026-12-01",
                 "2026-12-02", "2026-12-03", "2026-12-04"]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for board in ("main_sh", "main_sz", "chinext", "star"):
                folder = root / "boards" / board / "daily"
                folder.mkdir(parents=True, exist_ok=True)
                for day in dates:
                    (folder / f"{day}.csv").write_text(
                        "date,code\\n", encoding="utf-8-sig"
                    )
            # The official calendar still contains this session, but every board's bar file is absent.
            for board in ("main_sh", "main_sz", "chinext", "star"):
                (root / "boards" / board / "daily" / "2026-12-01.csv").unlink()
                write_trade_calendar_manifest(
                    board, dates, data_dir=root,
                    available_at="2026-12-04T16:30:00+08:00",
                    collection_id="calendar",
                )
            # The missing bar date remains in the authoritative session window.
            self.assertEqual(
                _authoritative_trade_dates(
                    root, "2026-12-04",
                    datetime.fromisoformat("2026-12-05T09:26:00+08:00"),
                ),
                dates,
            )

    def test_master_without_same_batch_membership_is_not_accepted(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "market_context/eastmoney_sectors"
            self._write(root / "sector_master_snapshot_2026-12-04_batch.csv", [{
                "snapshot_date": "2026-12-04", "sector_type": "industry",
                "sector_code": "BK1001", "collected_at": "2026-12-04T16:00:00+08:00",
            }])
            master, members = _latest_snapshot_pair(
                root, "2026-12-04",
                datetime.fromisoformat("2026-12-05T09:26:00+08:00"),
            )
            self.assertEqual(master, [])
            self.assertEqual(members, [])

    def test_calendar_snapshot_after_decision_is_not_accepted(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for board in ("main_sh", "main_sz", "chinext", "star"):
                write_trade_calendar_manifest(
                    board, ["2026-12-04"], data_dir=root,
                    available_at="2026-12-05T09:27:00+08:00",
                    collection_id="late",
                )
            with self.assertRaisesRegex(ValueError, "calendar manifest for main_sh"):
                load_auction_market_context(
                    "2026-12-04", ["600001"],
                    decision_at="2026-12-05T09:26:00+08:00", data_dir=root,
                )

    def test_manifest_requires_timezone_and_deduplicates_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rows = [{"date": "2026-12-04", "code": "600001"},
                    {"date": "2026-12-04", "code": "600001"}]
            result = write_daily_availability_manifest(
                "main_sh", rows, data_dir=root,
                available_at="2026-12-04T16:30:00+08:00", collection_id="dedupe",
            )
            self.assertEqual(result["rows"], 1)
            with self.assertRaises(ValueError):
                write_daily_availability_manifest(
                    "main_sh", rows, data_dir=root,
                    available_at="2026-12-04T16:30:00", collection_id="bad-time",
                )


    def test_io_layer_excludes_late_sector_flow_and_membership_rows_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            day = "2026-12-04"
            decision = "2026-12-05T09:26:00+08:00"
            for board in ("main_sh", "main_sz", "chinext", "star"):
                write_trade_calendar_manifest(
                    board, [day], data_dir=root,
                    available_at="2026-12-04T16:30:00+08:00",
                    collection_id="calendar",
                )
            late = "2026-12-05T09:27:00+08:00"
            self._write(root / "market_context/eastmoney_sectors/daily" / f"{day}.csv", [{
                "trade_date": day, "sector_type": "industry", "sector_code": "BK1001",
                "sector_name": "行业A", "change_pct": 9.0, "open": 10, "high": 11,
                "low": 9, "close": 10.9, "volume": 100, "amount": 1000, "collected_at": late,
            }])
            self._write(root / "market_context/eastmoney_sectors/capital_flow" / f"{day}.csv", [{
                "trade_date": day, "sector_type": "industry", "sector_code": "BK1001",
                "main_net_inflow": 9999, "flow_methodology": "vendor", "collected_at": late,
            }])
            token = "late-batch"
            self._write(root / "market_context/eastmoney_sectors" / f"sector_master_snapshot_{day}_{token}.csv", [{
                "snapshot_date": day, "sector_type": "industry", "sector_code": "BK1001",
                "reported_total": 1, "snapshot_complete": "True",
                "membership_reported_total": 1, "membership_complete": "True", "collected_at": late,
            }])
            self._write(root / "market_context/eastmoney_sectors/members" / f"current_{day}_{token}.csv", [{
                "snapshot_date": day, "source": "eastmoney_current_snapshot",
                "sector_type": "industry", "sector_code": "BK1001", "stock_code": "600001",
                "historical_membership": "False", "collected_at": late,
            }])
            result = load_auction_market_context(
                day, ["600001"], decision_at=decision, data_dir=root,
            )[0]
            self.assertEqual(result["market_context_status"], "NOT_AVAILABLE")
            self.assertIsNone(result["industry_change_1d_pct"])
            self.assertIsNone(result["industry_main_net_inflow"])


if __name__ == "__main__":
    unittest.main()
