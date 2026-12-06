import unittest
from ashare.analysis.contracts import (
    AuctionInput, DailyCloseInput, DataVersion, HistoricalReplayInput, Intraday1440Input,
)


class StrategyInputContractTests(unittest.TestCase):
    def version(self, time, snapshot):
        return DataVersion("2026-12-04", time, snapshot, "test-fixture", "AVAILABLE")

    def test_intraday_contract_requires_1440_snapshot(self):
        request = Intraday1440Input(self.version("14:40", "1440"), "main_sh", {}, [], [])
        self.assertEqual(request.version.decision_time, "14:40")
        with self.assertRaises(ValueError):
            Intraday1440Input(self.version("15:30", "1530"), "main_sh", {}, [], [])

    def test_daily_close_contract_requires_1530_snapshot(self):
        request = DailyCloseInput(self.version("15:30", "1530"), "main_sh", {}, [])
        self.assertEqual(request.version.snapshot_version, "1530")
        with self.assertRaises(ValueError):
            DailyCloseInput(self.version("14:40", "1440"), "main_sh", {}, [])

    def test_auction_contract_preserves_0926_source_time(self):
        request = AuctionInput(self.version("09:26", "0926"), [], [], [])
        self.assertEqual(request.version.decision_time, "09:26")
        with self.assertRaises(ValueError):
            AuctionInput(self.version("09:25", "0926"), [], [], [])

    def test_historical_contract_requires_decision_date_match_and_positive_horizons(self):
        request = HistoricalReplayInput(self.version("15:00", "daily"), "main_sh", "2026-12-04", [], (1, 3, 5))
        self.assertEqual(request.evaluation_horizons, (1, 3, 5))
        with self.assertRaises(ValueError):
            HistoricalReplayInput(self.version("15:00", "daily"), "main_sh", "2026-12-03", [])
        with self.assertRaises(ValueError):
            HistoricalReplayInput(self.version("15:00", "daily"), "main_sh", "2026-12-04", [], (0, 1))


if __name__ == "__main__":
    unittest.main()
