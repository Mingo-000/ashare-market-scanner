import unittest

from ashare.analysis.auction import analyze_auction_input
from ashare.analysis.contracts import AuctionInput, DataVersion
from ashare.strategies.auction import evaluate_auction_input


def auction_row(change):
    return {
        "trade_date": "2026-12-04", "signal_date": "2026-12-03",
        "board": "main_sh", "code": "600001", "name": "测试股票",
        "row_status": "COMPLETE",
        "record_type": "auction_final_result_source_0926",
        "source_timestamp": "2026-12-04 09:26:00",
        "business_signal_time": "09:25",
        "auction_price": 10.2, "previous_close": 10.0,
        "auction_change_pct": change, "auction_volume_to_prevday_pct": 5.0,
    }


class AuctionInputContractTests(unittest.TestCase):
    def make_request(self):
        version = DataVersion(
            trade_date="2026-12-04", decision_time="09:26",
            snapshot_version="0926", source="AKShare final result",
            completeness_status="AVAILABLE",
        )
        prior = [
            {"open": 10-i*.1, "high": 10.2-i*.1, "low": 9.8-i*.1,
             "close": 10-i*.1, "volume": 1000-i*50}
            for i in range(6)
        ]
        pool = [{
            "signal_date": "2026-12-03", "board": "main_sh",
            "code": "600001", "limit_up_close": True,
        }]
        ab = [{**pool[0], "pattern_A": True, "pattern_B": False}]
        return AuctionInput(
            version=version, auction_records=[auction_row(2.0)],
            prior_limit_up_pool=pool, prior_ab_candidates=ab,
            prior_daily_history_by_code={"sh.600001": prior},
        )

    def test_analysis_builds_prior_day_metrics_with_source_metadata(self):
        result = analyze_auction_input(self.make_request())
        self.assertEqual(result["snapshot_version"], "0926")
        self.assertIn("sh.600001", result["prior_day_metrics"])
        self.assertEqual(result["rejected_prior_history"], {})

    def test_strategy_adapter_keeps_two_strategy_states_separate(self):
        result = evaluate_auction_input(self.make_request())
        self.assertEqual(len(result), 1)
        self.assertTrue(result[0]["ab_pattern_eligible"])
        self.assertEqual(result[0]["ab_pattern_strategy_status"], "PENDING_RULES")
        self.assertEqual(result[0]["ordinary_limit_up_strategy_status"], "PENDING_RULES")
        self.assertEqual(result[0]["buy_decision"], "NOT_EVALUATED_RULES_UNCONFIRMED")

    def test_future_dated_prior_history_is_rejected(self):
        request = self.make_request()
        future = [{"date": "2026-12-04", "open": 10, "high": 11, "low": 9, "close": 10, "volume": 100}]
        bad = AuctionInput(
            version=request.version,
            auction_records=request.auction_records,
            prior_limit_up_pool=request.prior_limit_up_pool,
            prior_ab_candidates=request.prior_ab_candidates,
            prior_daily_history_by_code={"sh.600001": future},
        )
        result = analyze_auction_input(bad)
        self.assertIn("sh.600001", result["rejected_prior_history"])

    def test_future_signal_pool_is_rejected_by_strategy_adapter(self):
        request = self.make_request()
        future_pool = [{**request.prior_limit_up_pool[0], "signal_date": "2026-12-04"}]
        bad = AuctionInput(
            version=request.version,
            auction_records=request.auction_records,
            prior_limit_up_pool=future_pool,
            prior_ab_candidates=request.prior_ab_candidates,
        )
        with self.assertRaises(ValueError):
            evaluate_auction_input(bad)


if __name__ == "__main__":
    unittest.main()
