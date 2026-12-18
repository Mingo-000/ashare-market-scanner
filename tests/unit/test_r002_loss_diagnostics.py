import unittest
import pandas as pd

from ashare.research.replay.r002_loss_diagnostics import _market_context


class R002LossDiagnosticsTests(unittest.TestCase):
    def test_market_context_is_asof_and_emits_regime(self):
        frame = pd.DataFrame([
            {"date":"2026-01-01","board":"main_sh","code":"000001","close":10,"is_limit_up":False},
            {"date":"2026-01-01","board":"main_sz","code":"000002","close":10,"is_limit_up":True},
            {"date":"2026-01-02","board":"main_sh","code":"000001","close":11,"is_limit_up":False},
            {"date":"2026-01-02","board":"main_sz","code":"000002","close":9,"is_limit_up":False},
        ])
        result = _market_context(frame, ["2026-01-01","2026-01-02"])
        self.assertEqual(len(result), 2)
        self.assertIn("market_regime", result.columns)
        self.assertEqual(int(result.iloc[0]["market_limit_up_count"]), 1)


if __name__ == "__main__":
    unittest.main()
