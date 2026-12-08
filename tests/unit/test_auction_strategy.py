"""Offline tests: auction percentage is contextual evidence, never a hard gate."""
import unittest
from ashare.strategies.auction import evaluate_auction_batch, evaluate_auction_record

POOL_ROW={"signal_date":"2026-12-02","board":"main_sh","code":"600001","name":"测试股票","limit_up_close":True}
AB_ROW={**POOL_ROW,"pattern_A":True,"pattern_B":False}

def complete(change):
    return {"trade_date":"2026-12-03","signal_date":"2026-12-02","board":"main_sh","code":"600001","name":"测试股票",
            "row_status":"COMPLETE","record_type":"auction_final_result_source_0926",
            "source_timestamp":"2026-12-03 09:26:00","business_signal_time":"09:25",
            "auction_price":(10*(1+change/100)) if isinstance(change,(int,float)) else None,"previous_close":10,
            "auction_change_pct":change,"auction_volume_to_prevday_pct":12.5}

class AuctionStrategyQualificationTests(unittest.TestCase):
    def test_research_bands_are_all_retained_without_a_fixed_gate(self):
        for change in (-2.0,0.0,2.0,3.0,5.0,7.0,9.0,12.0):
            with self.subTest(change=change):
                result=evaluate_auction_record(complete(change),prior_signal={**POOL_ROW,"pattern_A":True})
                self.assertEqual(result["strategy_input_status"],"READY_FOR_CONTEXTUAL_EVALUATION")
                self.assertEqual(result["auction_change_pct"],change)
                self.assertFalse(result["auction_change_is_hard_gate"])
                self.assertEqual(result["ab_pattern_strategy_status"],"PENDING_RULES")
                self.assertEqual(result["ordinary_limit_up_strategy_status"],"PENDING_RULES")

    def test_ordinary_strategy_does_not_require_ab_signal(self):
        result=evaluate_auction_record(complete(1.2),prior_signal={**POOL_ROW,"pattern_A":False,"pattern_B":False})
        self.assertEqual(result["ab_pattern_strategy_status"],"NOT_APPLICABLE_NO_PRIOR_AB_SIGNAL")
        self.assertEqual(result["ordinary_limit_up_strategy_status"],"PENDING_RULES")

    def test_ab_strategy_accepts_either_prior_pattern(self):
        result=evaluate_auction_record(complete(5.2),prior_signal={**POOL_ROW,"pattern_A":False,"pattern_B":True})
        self.assertTrue(result["ab_pattern_eligible"])
        self.assertEqual(result["ab_pattern_strategy_status"],"PENDING_RULES")

    def test_incomplete_source_is_not_a_strategy_failure_or_buy_signal(self):
        record=complete(1.0); record["row_status"]="SOURCE_ERROR"
        result=evaluate_auction_record(record,prior_signal={**POOL_ROW,"pattern_A":True})
        self.assertEqual(result["strategy_input_status"],"NOT_EVALUATED_DATA_INCOMPLETE")

    def test_source_type_is_checked_but_clock_labels_are_not_strategy_gates(self):
        record=complete(1.0); record["record_type"]="raw_intraday_snapshot"
        self.assertEqual(evaluate_auction_record(record,prior_signal=POOL_ROW)["strategy_input_status"],"NOT_EVALUATED_SOURCE_CONTRACT_MISMATCH")
        record=complete(1.0); record["business_signal_time"]="10:45"
        record["source_timestamp"]="2026-12-03 10:45:00"
        self.assertEqual(
            evaluate_auction_record(record,prior_signal=POOL_ROW)["strategy_input_status"],
            "READY_FOR_CONTEXTUAL_EVALUATION",
        )

    def test_missing_prior_pool_membership_is_not_evaluated(self):
        self.assertEqual(evaluate_auction_record(complete(1.0),prior_signal=None)["strategy_input_status"],"NOT_EVALUATED_PRIOR_POOL_MISSING")

    def test_non_limit_up_stock_is_not_applicable(self):
        prior={**POOL_ROW,"limit_up_close":False}
        self.assertEqual(evaluate_auction_record(complete(1.0),prior_signal=prior)["strategy_input_status"],"NOT_APPLICABLE_NOT_PRIOR_LIMIT_UP")

    def test_invalid_change_is_not_evaluated(self):
        self.assertEqual(evaluate_auction_record(complete("invalid"),prior_signal=POOL_ROW)["strategy_input_status"],"NOT_EVALUATED_INVALID_CHANGE")

    def test_batch_join_marks_both_strategy_overlap(self):
        results=evaluate_auction_batch([complete(9.5)],prior_limit_up_pool=[POOL_ROW],ab_pattern_candidates=[AB_ROW])
        self.assertEqual(len(results),1); self.assertTrue(results[0]["ab_pattern_eligible"])
        self.assertEqual(results[0]["strategy_input_status"],"READY_FOR_CONTEXTUAL_EVALUATION")

    def test_batch_join_keeps_ordinary_limit_up_only_candidate(self):
        results=evaluate_auction_batch([complete(7.5)],prior_limit_up_pool=[POOL_ROW],ab_pattern_candidates=[])
        self.assertFalse(results[0]["ab_pattern_eligible"])
        self.assertEqual(results[0]["ab_pattern_strategy_status"],"NOT_APPLICABLE_NO_PRIOR_AB_SIGNAL")
        self.assertEqual(results[0]["ordinary_limit_up_strategy_status"],"PENDING_RULES")

    def test_batch_rejects_record_missing_from_prior_limit_up_pool(self):
        results=evaluate_auction_batch([complete(1.0)],prior_limit_up_pool=[],ab_pattern_candidates=[])
        self.assertEqual(results[0]["strategy_input_status"],"NOT_EVALUATED_PRIOR_POOL_MISMATCH")

    def test_duplicate_pool_keys_are_rejected(self):
        with self.assertRaises(ValueError):
            evaluate_auction_batch([complete(1.0)],prior_limit_up_pool=[POOL_ROW,POOL_ROW],ab_pattern_candidates=[])

if __name__=="__main__": unittest.main()
