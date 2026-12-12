import csv
import tempfile
import unittest
from io import StringIO
from pathlib import Path

from ashare.reporting.templates.afternoon_1440 import render_email
from ashare.reporting.templates.daily_close import render_email as render_close


class ReportingEmailTemplateTests(unittest.TestCase):
    def test_1440_template_preserves_candidate_scope_and_attachments(self):
        with tempfile.TemporaryDirectory() as temp:
            all_csv = Path(temp) / "全市场逐股筛选结果.csv"
            all_csv.write_text("code\n600001\n", encoding="utf-8")
            candidate_csv = Path(temp) / "候选股票名单.csv"
            candidate_csv.write_text("code\n600001\n", encoding="utf-8")
            report = {
                "trade_date": "2026-12-07",
                "candidate_total": 1,
                "limit_up_total": 1,
                "overall_status": "PASS",
                "market_context": {
                    "status": "PASS",
                    "snapshot_version": "1440",
                    "summary": {
                        "industry": {
                            "sector_count": 30,
                            "average_change_pct": 0.8,
                            "positive_change_ratio": 0.6,
                            "average_volume_change_pct": 4.2,
                            "top_gainers": [{"sector_name": "电力设备", "value": 3.5}],
                        },
                        "concept": {
                            "sector_count": 80,
                            "average_change_pct": 1.2,
                            "positive_change_ratio": 0.7,
                            "average_volume_change_pct": 5.1,
                            "top_gainers": [{"sector_name": "储能", "value": 4.1}],
                        },
                    },
                },
                "boards": [{
                    "board": "main_sh",
                    "board_name": "沪市主板",
                    "candidate_count": 1,
                    "ab_candidate_count": 1,
                    "limit_up_count": 1,
                    "coverage": 0.98,
                    "status": "PASS",
                    "failed_count": 2,
                    "candidates": [{
                        "code": "600001",
                        "name": "样本",
                        "types": ["A"],
                        "score_total": 80,
                    }],
                }],
            }
            draft = render_email(report, Path(temp), [all_csv, candidate_csv])

        self.assertIn("涨停只作为附加标签", draft["plain_text"])
        self.assertIn("不单独纳入候选", draft["html_text"])
        self.assertEqual([name for name, _, _ in draft["attachments"]], ["候选股票名单.csv"])
        self.assertIn("全市场逐股筛选结果保留在现有报告归档中", draft["html_text"])
        attachment_rows = list(csv.DictReader(StringIO(draft["attachments"][0][1].decode("utf-8-sig"))))
        self.assertEqual(attachment_rows[0]["股票代码"], "600001")
        self.assertIn("cid:overview-1440", draft["html_text"])
        self.assertEqual(draft["inline_images"][0][0], "overview-1440")
        self.assertIn("采集情况", draft["html_text"])
        self.assertIn("市场行情", draft["html_text"])
        self.assertIn("电力设备", draft["html_text"])
        self.assertIn("候选 1只", draft["plain_text"])

    def test_1440_data_anomalies_render_as_table_and_empty_state_is_explicit(self):
        with tempfile.TemporaryDirectory() as temp:
            report = {
                "trade_date": "2026-12-09",
                "overall_status": "PARTIAL",
                "market_context": {"status": "MISSING"},
                "boards": [],
                "failure_types": [{
                    "type": "SINA_MARKET_CONTEXT",
                    "status": "MISSING",
                    "industry_sector_daily_coverage": "0/30",
                    "concept_sector_daily_coverage": "0/80",
                    "membership_sector_coverage": "0/110",
                    "missing_files": ["industry_daily.csv", "concept_daily.csv"],
                }],
            }
            draft = render_email(report, Path(temp), [])
            html = draft["html_text"]
            self.assertIn("三、数据异常", html)
            self.assertIn("cid:anomalies-1440", html)
            self.assertNotIn("SINA_MARKET_CONTEXT", html)
            self.assertNotIn("<table", html[html.index("三、数据异常"):])
            anomaly_image = next(item for item in draft["inline_images"] if item[0] == "anomalies-1440")
            self.assertEqual(anomaly_image[1], "1440-data-anomalies.png")
            self.assertTrue(anomaly_image[2].startswith(b"\\x89PNG"))

            report["failure_types"] = []
            report["market_context"] = {"status": "PASS"}
            empty_draft = render_email(report, Path(temp), [])
            self.assertIn("本次未发现数据异常", empty_draft["html_text"])
            self.assertIn("本次未发现数据异常", empty_draft["plain_text"])

    def test_1530_template_keeps_intersection_wording(self):
        with tempfile.TemporaryDirectory() as temp:
            all_csv = Path(temp) / "all.csv"
            all_csv.write_text("code\n", encoding="utf-8")
            cand_csv = Path(temp) / "candidate.csv"
            cand_csv.write_text("code\n", encoding="utf-8")
            draft = render_close(
                "2026-12-07", [], {}, {"main_sh": "沪市主板"}, ("main_sh",),
                Path(temp), cand_csv, all_csv, {}
            )
        self.assertIn("交集；非并集", draft["plain_text"])
        self.assertIn("仅列交集", draft["html_text"])


if __name__ == "__main__":
    unittest.main()
