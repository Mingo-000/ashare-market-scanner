import unittest

from ashare.analysis.auction_market_context import build_auction_market_context


class AuctionMarketContextTests(unittest.TestCase):
    def setUp(self):
        self.signal_date = "2026-12-04"
        dates = ["2026-11-27", "2026-11-30", "2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04"]
        self.sectors = []
        for kind, code, base in (
            ("industry", "BK1001", 1.0),
            ("industry", "BK1002", -1.0),
            ("concept", "BK2001", 2.0),
        ):
            for i, day in enumerate(dates):
                self.sectors.append({
                    "trade_date": day, "sector_type": kind, "sector_code": code,
                    "change_pct": str(base + i * 0.1), "amount": str(100 + i * 10),
                    "volume": str(1000 + i * 200),
                    "open": "10.2" if i == 4 and code == "BK1001" else "10.0",
                    "high": "10.5", "low": "9.5",
                    "close": "10.0" if i == 4 and code == "BK1001" else ("10.3" if i == 5 and code == "BK1001" else "10.1"),
                    "main_net_inflow": str(1000 + i), "leader_stock_change_pct": str(base + i),
                    "collected_at": day + "T16:00:00+08:00",
                })
        self.flows = [
            {"trade_date": self.signal_date, "sector_type": "industry", "sector_code": "BK1001",
             "main_net_inflow": "12345", "flow_methodology": "vendor_estimate",
             "collected_at": "2026-12-04T16:05:00+08:00"},
            {"trade_date": self.signal_date, "sector_type": "concept", "sector_code": "BK2001",
             "main_net_inflow": "23456", "flow_methodology": "vendor_estimate",
             "collected_at": "2026-12-04T16:05:00+08:00"},
        ]
        self.members = [
            {"snapshot_date": self.signal_date, "stock_code": "600001",
             "sector_type": "industry", "sector_code": "BK1001",
             "historical_membership": False, "collected_at": "2026-12-04T16:10:00+08:00"},
            {"snapshot_date": self.signal_date, "stock_code": "600001",
             "sector_type": "concept", "sector_code": "BK2001",
             "historical_membership": False, "collected_at": "2026-12-04T16:10:00+08:00"},
        ]

    def build(self, **kwargs):
        args = {
            "signal_date": self.signal_date,
            "stock_codes": ["600001"],
            "sector_daily_rows": self.sectors,
            "membership_rows": self.members,
            "sector_flow_rows": self.flows,
            "decision_at": "2026-12-05T09:26:00+08:00",
        }
        args.update(kwargs)
        return build_auction_market_context(**args)[0]

    def test_builds_industry_concept_strength_and_ranks(self):
        row = self.build()
        self.assertEqual(row["market_context_status"], "AVAILABLE")
        self.assertEqual(row["industry_context"], "AVAILABLE")
        self.assertEqual(row["concept_context"], "AVAILABLE")
        self.assertAlmostEqual(row["industry_change_1d_pct"], 1.5)
        self.assertAlmostEqual(row["concept_change_1d_pct"], 2.5)
        self.assertEqual(row["industry_rank"], 1)
        self.assertEqual(row["concept_rank"], 1)
        self.assertEqual(row["industry_rank_universe_count"], 2)
        self.assertEqual(row["industry_rank_scope"], "PROVIDED_ROWS_ONLY")
        self.assertIsNone(row["industry_breadth_up_count"])
        self.assertEqual(row["industry_main_net_inflow"], 12345.0)
        self.assertEqual(row["concept_main_net_inflow"], 23456.0)
        self.assertEqual(row["industry_flow_methodology"], "vendor_estimate")
        self.assertEqual(row["industry_reversal_signal"], "BULLISH_REVERSAL")
        self.assertEqual(row["industry_volume_price_confirmation"], "PRICE_VOLUME_CONFIRMED")
        self.assertIsNotNone(row["industry_volume_change_1d_pct"])
        self.assertIsNotNone(row["industry_volume_vs_prev5_avg_pct"])
        self.assertIsNotNone(row["industry_amount_vs_prev5_avg_pct"])
        self.assertEqual(row["available_at"], "2026-12-04T16:10:00+08:00")
        # Stock-vs-sector features remain null until stock-bar provenance is supplied.
        self.assertIsNone(row["stock_vs_industry_1d"])
        self.assertIsNone(row["stock_vs_concept_5d"])


    def test_calculates_stock_relative_strength_only_with_dated_stock_source(self):
        stock_daily_context = {
            "600001": {
                "available_at": "2026-12-04T16:20:00+08:00",
                "rows": [
                    {"date": day, "close": close, "open": op, "high": high, "low": low,
                     "volume": volume, "amount": amount}
                    for day, close, op, high, low, volume, amount in zip(
                        ["2026-11-27", "2026-11-30", "2026-12-01", "2026-12-02",
                         "2026-12-03", "2026-12-04"],
                        [9.8, 10, 10.1, 10.2, 10.0, 10.6],
                        [10.0, 9.9, 10.0, 10.1, 10.2, 9.9],
                        [10.1, 10.2, 10.3, 10.4, 10.3, 10.7],
                        [9.7, 9.8, 9.9, 10.0, 9.8, 9.8],
                        [800, 900, 950, 1000, 1100, 1800],
                        [8000, 9000, 9500, 10000, 11000, 18000],
                    )
                ],
            }
        }
        row = self.build(stock_daily_context=stock_daily_context)
        self.assertIsNotNone(row["stock_vs_industry_5d"])
        self.assertIsNotNone(row["stock_vs_concept_5d"])
        self.assertAlmostEqual(row["stock_vs_industry_1d"], (10.6 / 10.0 - 1) * 100 - 1.5)
        self.assertAlmostEqual(row["stock_vs_concept_1d"], (10.6 / 10.0 - 1) * 100 - 2.5)
        self.assertEqual(row["stock_reversal_signal"], "BULLISH_REVERSAL")
        self.assertEqual(row["stock_volume_price_confirmation"], "PRICE_VOLUME_CONFIRMED")
        self.assertGreater(row["stock_volume_vs_prev5_avg_pct"], 0)
        self.assertGreater(row["stock_amount_vs_prev5_avg_pct"], 0)
        self.assertEqual(row["available_at"], "2026-12-04T16:20:00+08:00")

    def test_context_available_at_includes_latest_constituent_bar_used_for_breadth(self):
        dates = ["2026-11-27", "2026-11-30", "2026-12-01",
                 "2026-12-02", "2026-12-03", "2026-12-04"]
        self.members.append({
            "snapshot_date": self.signal_date, "stock_code": "600002",
            "sector_type": "industry", "sector_code": "BK1001",
            "historical_membership": False,
            "collected_at": "2026-12-04T16:15:00+08:00",
        })
        rows_a = [
            {"date": day, "close": close, "open": close - 0.1,
             "high": close + 0.2, "low": close - 0.2,
             "volume": 1000 + i * 100, "amount": 10000 + i * 1000}
            for i, (day, close) in enumerate(zip(dates, [9.8, 10, 10.1, 10.2, 10.0, 10.6]))
        ]
        rows_b = [
            {"date": day, "close": close, "open": close + 0.1,
             "high": close + 0.2, "low": close - 0.2,
             "volume": 900 + i * 50, "amount": 9000 + i * 500}
            for i, (day, close) in enumerate(zip(dates, [10.4, 10.3, 10.2, 10.1, 10.0, 9.9]))
        ]
        context = {
            "600001": {"available_at": "2026-12-04T16:20:00+08:00", "rows": rows_a},
            "600002": {"available_at": "2026-12-04T16:45:00+08:00", "rows": rows_b},
        }
        row = self.build(stock_daily_context=context)
        self.assertEqual(row["available_at"], "2026-12-04T16:45:00+08:00")
        self.assertEqual(row["industry_breadth_sample_count"], 2)

    def test_full_universe_rank_requires_complete_master_and_all_sector_rows(self):
        master = [
            {"snapshot_date": self.signal_date, "sector_type": "industry",
             "sector_code": code, "reported_total": "2", "snapshot_complete": "True",
             "collected_at": "2026-12-04T16:20:00+08:00"}
            for code in ("BK1001", "BK1002")
        ] + [
            {"snapshot_date": self.signal_date, "sector_type": "concept",
             "sector_code": "BK2001", "reported_total": "1", "snapshot_complete": "True",
             "collected_at": "2026-12-04T16:20:00+08:00"}
        ]
        row = self.build(sector_master_rows=master)
        self.assertEqual(row["industry_rank_scope"], "FULL_UNIVERSE")
        self.assertEqual(row["industry_rank_universe_count"], 2)
        self.assertEqual(row["industry_rank_5d_scope"], "FULL_UNIVERSE")
        self.assertEqual(row["concept_rank_scope"], "FULL_UNIVERSE")
        self.assertEqual(row["concept_rank_5d_scope"], "FULL_UNIVERSE")

        incomplete = [item for item in self.sectors if item["sector_code"] != "BK1002"]
        partial = self.build(sector_daily_rows=incomplete, sector_master_rows=master)
        self.assertEqual(partial["industry_rank_scope"], "PROVIDED_ROWS_ONLY")
        self.assertEqual(partial["industry_rank_universe_count"], 1)
        self.assertEqual(partial["industry_universe_expected_count"], 2)
        self.assertEqual(partial["industry_daily_received_count"], 1)
        self.assertAlmostEqual(partial["industry_daily_coverage_pct"], 50.0)

        incomplete_master = [
            {**item, "snapshot_complete": "False"} if item["sector_code"] == "BK1002" else item
            for item in master
        ]
        unverified = self.build(sector_master_rows=incomplete_master)
        self.assertEqual(unverified["industry_rank_scope"], "PROVIDED_ROWS_ONLY")

    def test_duplicate_sector_rows_prevent_full_universe_rank_claim(self):
        master = [
            {"snapshot_date": self.signal_date, "sector_type": "industry",
             "sector_code": code, "reported_total": "2", "snapshot_complete": "True",
             "collected_at": "2026-12-04T16:20:00+08:00"}
            for code in ("BK1001", "BK1002")
        ]
        duplicate = [
            {**row} for row in self.sectors
            if row["sector_type"] == "industry" and row["sector_code"] == "BK1001"
            and row["trade_date"] == self.signal_date
        ]
        row = self.build(sector_master_rows=master, sector_daily_rows=self.sectors + duplicate)
        self.assertEqual(row["industry_rank_scope"], "PROVIDED_ROWS_ONLY")
        self.assertEqual(row["industry_daily_received_count"], 2)

    def test_missing_intermediate_session_disables_five_day_features(self):
        dates = ["2026-11-27", "2026-11-30", "2026-12-01",
                 "2026-12-02", "2026-12-03", "2026-12-04"]
        missing_day = "2026-12-02"
        sectors = [row for row in self.sectors if row["trade_date"] != missing_day]
        stock_rows = [
            {"date": day, "close": close, "open": close - 0.1,
             "high": close + 0.1, "low": close - 0.2,
             "volume": 1000 + i * 100, "amount": 10000 + i * 1000}
            for i, (day, close) in enumerate(zip(
                [d for d in dates if d != missing_day],
                [9.8, 10.0, 10.1, 10.0, 10.6],
            ))
        ]
        row = self.build(
            sector_daily_rows=sectors,
            expected_trade_dates=dates,
            stock_daily_context={"600001": {
                "available_at": "2026-12-04T16:20:00+08:00",
                "rows": stock_rows,
            }},
        )
        self.assertIsNone(row["industry_change_5d_pct"])
        self.assertIsNone(row["industry_volume_vs_prev5_avg_pct"])
        self.assertIsNone(row["stock_vs_industry_5d"])
        self.assertIsNotNone(row["stock_vs_industry_1d"])

    def test_current_membership_snapshot_is_not_backfilled(self):
        members = [{**self.members[0], "snapshot_date": "2026-12-05"}]
        row = self.build(membership_rows=members)
        self.assertEqual(row["market_context_status"], "NOT_AVAILABLE")
        self.assertIsNone(row["industry_change_1d_pct"])

    def test_membership_collected_after_decision_is_excluded(self):
        members = [{**self.members[0], "collected_at": "2026-12-05T09:27:00+08:00"}]
        row = self.build(membership_rows=members)
        self.assertEqual(row["market_context_status"], "NOT_AVAILABLE")

    def test_sector_rows_collected_after_decision_are_excluded(self):
        sectors = [
            {**item, "collected_at": "2026-12-05T09:27:00+08:00"}
            if item["trade_date"] == self.signal_date else item
            for item in self.sectors
        ]
        row = self.build(sector_daily_rows=sectors)
        self.assertEqual(row["market_context_status"], "NOT_AVAILABLE")

    def test_decision_time_must_be_timezone_aware_and_after_0926(self):
        with self.assertRaises(ValueError):
            self.build(decision_at="2026-12-05T09:25:00+08:00")
        with self.assertRaises(ValueError):
            self.build(decision_at="2026-12-05T09:26:00")
        with self.assertRaises(ValueError):
            self.build(decision_at="2026-12-04T09:26:00+08:00")


if __name__ == "__main__":
    unittest.main()
