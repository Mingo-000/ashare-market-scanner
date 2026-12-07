import tempfile
import unittest
from pathlib import Path
from ashare.reporting.templates.afternoon_1440 import render_email
from ashare.reporting.templates.daily_close import render_email as render_close

class ReportingEmailTemplateTests(unittest.TestCase):
    def test_1440_template_preserves_candidate_scope_and_attachments(self):
        with tempfile.TemporaryDirectory() as temp:
            all_csv = Path(temp) / "全市场逐股筛选结果.csv"
            all_csv.write_text("code\n600001\n", encoding="utf-8")
            candidate_csv = Path(temp) / "候选股票明细.csv"
            candidate_csv.write_text("code\n600001\n", encoding="utf-8")
            report = {"trade_date": "2026-12-07", "candidate_total": 1, "limit_up_total": 1,
                "market_context": {"status": "PASS", "summary": {}},
                "boards": [{"board": "main_sh", "board_name": "沪市主板", "candidate_count": 1,
                    "ab_candidate_count": 1, "limit_up_count": 1,
                    "candidates": [{"code": "600001", "name": "样本", "types": ["A"], "score_total": 80}]}]}
            draft = render_email(report, Path(temp), [all_csv, candidate_csv])
        self.assertIn("涨停只作为附加标签", draft["plain_text"])
        self.assertIn("不单独纳入候选", draft["html_text"])
        self.assertEqual([name for name, _, _ in draft["attachments"]], ["候选股票明细.csv"])
        self.assertIn("全市场逐股筛选CSV保留在云端报告及GitHub归档中", draft["html_text"])

    def test_1530_template_keeps_intersection_wording(self):
        with tempfile.TemporaryDirectory() as temp:
            all_csv = Path(temp) / "all.csv"; all_csv.write_text("code\n", encoding="utf-8")
            cand_csv = Path(temp) / "candidate.csv"; cand_csv.write_text("code\n", encoding="utf-8")
            draft = render_close("2026-12-07", [], {}, {"main_sh": "沪市主板"}, ("main_sh",),
                                 Path(temp), cand_csv, all_csv, {})
        self.assertIn("交集；非并集", draft["plain_text"])
        self.assertIn("仅列交集", draft["html_text"])

if __name__ == "__main__":
    unittest.main()
