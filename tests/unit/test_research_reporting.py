import unittest

from ashare.reporting.optimizer import render_optimizer_markdown
from ashare.reporting.replay import render_replay_markdown


class ResearchReportingTests(unittest.TestCase):
    def test_replay_report_preserves_trade_path_statistics_and_limitations(self):
        summary = [{
            "trade_path": "same_day_close_reference",
            "holding_sessions_after_entry": 1,
            "event_weighted": {
                "n": 12, "win_rate_pct": 58.3, "mean_net_pct": 1.25,
            },
            "signal_day_equal_weighted": {
                "win_rate_pct": 60.0, "mean_net_pct": 1.1,
            },
        }]
        report = render_replay_markdown(
            ["2026-10-01", "2026-12-01"],
            ["2026-10-08", "2026-12-01"],
            12, 7, 5, 4, summary,
        )
        self.assertIn("候选事件：12", report)
        self.assertIn("same_day_close_reference", report)
        self.assertIn("58.3", report)
        self.assertIn("一字涨停次日按不可成交处理", report)
        self.assertIn("hybrid_daily_v2_cost_sensitivity.csv", report)

    def test_optimizer_report_keeps_train_and_oos_separation(self):
        best = {
            "same_day_close": {
                "train_objective": 1.5,
                "test_trade_days": 8,
                "test_trades": 24,
                "test_daily_win_rate_pct": 62.5,
                "test_mean_daily_net_pct": 0.8,
                "test_profit_factor": 1.4,
                "test_total_compound_return_pct": 6.2,
                "test_max_drawdown_pct": -3.1,
            }
        }
        report = render_optimizer_markdown(
            ["2026-06-01", "2026-12-02"],
            [f"2026-10-{day:02d}" for day in range(1, 11)],
            6, 2, best,
        )
        self.assertIn("训练集：前 6 个信号日", report)
        self.assertIn("最后 4 个信号日", report)
        self.assertIn("same_day_close", report)
        self.assertIn("62.5%", report)
        self.assertIn("6,000组搜索仍可能产生参数选择偏差", report)

    def test_optimizer_report_handles_no_eligible_best_parameters(self):
        report = render_optimizer_markdown(
            ["2026-06-01", "2026-12-02"], ["2026-12-01"], 0, 1, {}
        )
        self.assertIn("# A股动态参数优化 V3", report)
        self.assertNotIn("## same_day_close", report)


if __name__ == "__main__":
    unittest.main()
