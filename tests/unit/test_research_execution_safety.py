import unittest

from ashare.research.replay.execution import assess_daily_fill
from ashare.research.replay.exit_policies import ExitPolicy, simulate_daily_exit


class ResearchExecutionSafetyTests(unittest.TestCase):
    def setUp(self):
        self.row = {
            "open": 10, "high": 11, "low": 9, "close": 10,
            "volume": 10000, "previous_close": 10,
        }

    def test_daily_fill_handles_t_plus_one_without_undefined_state(self):
        result = assess_daily_fill("d1", "d1", self.row, board="main_sh", side="SELL")
        self.assertEqual(result["status"], "NO_FILL")
        self.assertEqual(result["reason"], "T_PLUS_ONE_RESTRICTION")

    def test_daily_fill_blocks_delisted_and_corporate_action_rows(self):
        delisted = {**self.row, "is_delisted": "1"}
        corporate = {**self.row, "corporate_action": "true"}
        self.assertEqual(assess_daily_fill("d1", "d2", delisted, board="main_sh")["reason"], "delisted")
        self.assertEqual(assess_daily_fill("d1", "d2", corporate, board="main_sh")["reason"], "corporate_action_review_required")

    def test_daily_exit_handles_normal_and_special_outcome_rows(self):
        normal = [
            {"date": "d1", **self.row},
            {"date": "d2", "open": 10, "high": 11, "low": 9, "close": 10.5},
        ]
        result = simulate_daily_exit(10, 0, normal, policy=ExitPolicy("test", max_holding_days=1))
        self.assertEqual(result["status"], "TIME_EXIT")
        delisted = [normal[0], {**normal[1], "status": "DELISTED"}]
        result = simulate_daily_exit(10, 0, delisted, policy=ExitPolicy("test", max_holding_days=1))
        self.assertEqual(result["reason"], "delisted_during_holding_period")
        corporate = [normal[0], {**normal[1], "has_corporate_action": 1}]
        result = simulate_daily_exit(10, 0, corporate, policy=ExitPolicy("test", max_holding_days=1))
        self.assertEqual(result["reason"], "corporate_action_review_required")


if __name__ == "__main__":
    unittest.main()
