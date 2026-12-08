import unittest
from ashare.analysis.contracts import (
    AuctionInput, DailyCloseInput, DataVersion, HistoricalReplayInput, Intraday1440Input,
)


class StrategyInputContractTests(unittest.TestCase):
    def version(self, time, snapshot):
        return DataVersion("2026-12-04", time, snapshot, "test-fixture", "AVAILABLE")

    def test_intraday_contract_accepts_collection_defined_time(self):
        request = Intraday1440Input(self.version("10:45", "1045"), "main_sh", {}, [], [])
        self.assertEqual(request.version.decision_time, "10:45")
        self.assertEqual(request.version.snapshot_version, "1045")

    def test_daily_close_contract_does_not_enforce_clock_time(self):
        request = DailyCloseInput(self.version("14:12", "1412"), "main_sh", {}, [])
        self.assertEqual(request.version.snapshot_version, "1412")

    def test_auction_contract_preserves_collection_provenance_without_time_gate(self):
        request = AuctionInput(self.version("09:20", "0920"), [], [], [])
        self.assertEqual(request.version.decision_time, "09:20")
        self.assertEqual(request.version.snapshot_version, "0920")

    def test_historical_contract_requires_decision_date_match_and_positive_horizons(self):
        request = HistoricalReplayInput(self.version("15:00", "daily"), "main_sh", "2026-12-04", [], (1, 3, 5))
        self.assertEqual(request.evaluation_horizons, (1, 3, 5))
        with self.assertRaises(ValueError):
            HistoricalReplayInput(self.version("15:00", "daily"), "main_sh", "2026-12-03", [])
        with self.assertRaises(ValueError):
            HistoricalReplayInput(self.version("15:00", "daily"), "main_sh", "2026-12-04", [], (0, 1))


if __name__ == "__main__":
    unittest.main()
