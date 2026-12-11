import json
import os
import tempfile
import unittest
from pathlib import Path

import pandas as pd
from unittest.mock import patch

from email import policy
from email.parser import BytesParser

from ashare.reporting.afternoon_1440 import save_screening_csvs, write_reports, build_email_draft, save_candidate_chart
from ashare.notifications.afternoon_1440 import send_email
from ashare.reporting.templates.afternoon_1440 import _optimize_inline_chart
from PIL import Image, ImageDraw
from io import BytesIO


class Afternoon1440ReportingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def sample_report(self):
        return {
            "trade_date": "2026-12-04",
            "candidate_total": 1,
            "overall_status": "PASS",
            "email_status": "PENDING",
            "collection_selection": {"collect_market": False, "collect_intraday": True},
            "market_context": {"status": "FAIL", "collection_status": "FAIL",
                               "summary": {"industry": {"average_change_pct": 2.0}},
                               "failure_types": [{"type": "SINA_MARKET_CONTEXT", "status": "FAIL"}]},
            "failure_types": [{"type": "SINA_MARKET_CONTEXT", "status": "FAIL"}],
            "boards": [{
                "board": "main_sh",
                "board_name": "沪市主板",
                "status": "PASS",
                "coverage": 1.0,
                "candidate_count": 1,
                "filter_stages": [{"filter": "A/B", "passed": 1, "eliminated": 0}],
                "validation_rows": [{"private": "omit from JSON"}],
                "all_stock_rows": [{"code": "600001", "screening_result": "candidate"}],
                "candidates": [{
                    "code": "600001", "name": "测试股份", "types": ["A", "B"],
                    "final_candidate": True, "score_total": 82,
                    "score_shape": 27, "score_volume": 21, "score_ma5": 17,
                    "score_candle": 9, "score_price": 8,
                    "chart_file": None, "pattern": "缩量整理后转强",
                    "session_close": 10.2, "ma5": 10.0, "ma5_deviation_pct": 2.0,
                    "today_vs_previous_day_volume_multiple": 1.8,
                    "yesterday_vs_previous_3day_avg_multiple": 0.8,
                    "lower_shadow_ratio": 0.1, "upper_shadow_ratio": 0.2,
                    "close_position": 0.8,
                }],
            }],
        }

    def test_csv_contract_keeps_full_market_and_candidate_outputs_separate(self):
        report = self.sample_report()
        paths = save_screening_csvs(report, self.out)
        self.assertEqual([p.name for p in paths], ["全市场逐股筛选结果.csv", "候选股票明细.csv"])
        self.assertIn("600001", paths[0].read_text(encoding="utf-8-sig"))
        self.assertIn("600001", paths[1].read_text(encoding="utf-8-sig"))
        self.assertEqual(report["csv_attachments"]["all_market"]["rows"], 1)
        self.assertEqual(report["csv_attachments"]["candidates"]["rows"], 1)

    def test_report_json_and_markdown_preserve_business_summary(self):
        report = self.sample_report()
        write_reports(report, self.out)
        saved = json.loads((self.out / "four_board_afternoon_report.json").read_text(encoding="utf-8"))
        markdown = (self.out / "four_board_afternoon_report.md").read_text(encoding="utf-8")
        self.assertNotIn("validation_rows", saved["boards"][0])
        self.assertIn("候选总数：1", markdown)
        self.assertIn("沪市主板", markdown)
        self.assertIn("初始100分排序", markdown)

    def test_candidate_chart_uses_persisted_daily_history_and_excludes_future_bars(self):
        dates = pd.bdate_range("2026-09-01", "2026-12-08")
        history = pd.DataFrame({
            "date": dates,
            "open": [10.0] * len(dates),
            "high": [10.5] * len(dates),
            "low": [9.8] * len(dates),
            "close": [10.2] * len(dates),
            "volume": [1000] * len(dates),
        })
        stock = {"board": "main_sh", "code": "600001", "name": "测试股份"}
        rec = {
            "session_open": 10.1, "session_high": 10.4, "session_low": 10.0,
            "session_close": 10.3, "today_cum_volume_to_cutoff": 1500,
            "types": ["A"], "pattern": "缩量整理后转强",
        }
        captured = {}

        def capture_rows(ax, volume_ax, rows, **kwargs):
            rows = list(rows)
            captured["dates"] = [row.date for row in rows]
            return list(range(len(rows)))

        with patch(
            "ashare.reporting.afternoon_1440.draw_candlesticks_and_volume",
            side_effect=capture_rows,
        ):
            chart = save_candidate_chart(stock, rec, "2026-12-04", history, self.out)

        self.assertTrue((self.out / chart).is_file())
        self.assertEqual(max(captured["dates"]), pd.Timestamp("2026-12-04"))
        self.assertNotIn(pd.Timestamp("2026-12-05"), captured["dates"])
        self.assertGreaterEqual(len(captured["dates"]), 30)

    def test_email_body_attaches_candidate_csv_only_and_keeps_full_market_csv_on_disk(self):
        report = self.sample_report()
        chart_dir = self.out / "charts"
        chart_dir.mkdir()
        chart_path = chart_dir / "main_sh_600001_daily_3m.png"
        Image.new("RGB", (32, 24), "white").save(chart_path, format="PNG")
        report["boards"][0]["candidates"][0]["chart_file"] = "charts/main_sh_600001_daily_3m.png"
        csv_paths = save_screening_csvs(report, self.out)
        env = {
            "SMTP_HOST": "smtp.invalid", "SMTP_PORT": "465",
            "SMTP_USER": "sender@example.com", "SMTP_PASSWORD": "not-used",
            "EMAIL_TO": "receiver@example.com",
        }
        with patch.dict(os.environ, env, clear=True), patch(
            "ashare.notifications.afternoon_1440.send_mime_message"
        ) as send:
            draft = build_email_draft(report, csv_paths, self.out)
            status = send_email(draft)
        self.assertEqual(status, "SMTP_ACCEPTED_INLINE_DAILY_CHARTS:1")
        self.assertEqual(send.call_count, 1)
        self.assertEqual(send.call_args.kwargs["timeout"], 120)
        message = BytesParser(policy=policy.default).parsebytes(send.call_args.args[0].as_bytes())
        parts = message.get_payload()
        html = parts[0].get_payload()[0].get_payload()[1].get_content()
        start = html.index("四、图表股票名单")
        end = html.index("五、个股图表")
        stock_list_table = html[start:end]
        self.assertIn("测试股份", stock_list_table)
        self.assertNotIn("600001", stock_list_table)
        self.assertIn("82", stock_list_table)
        self.assertEqual([p.get_filename() for p in parts[1:]], ["候选股票名单.csv"])
        self.assertTrue((self.out / "全市场逐股筛选结果.csv").is_file())
        self.assertIn("全市场逐股筛选结果保留在现有报告归档中", html)
        self.assertNotIn("市场行情", html)
        self.assertNotIn("市场环境", html)
        self.assertNotIn("市场行情", draft["plain_text"])

    def test_candidate_without_selected_chart_remains_listed_without_inline_image(self):
        report = self.sample_report()
        candidate = report["boards"][0]["candidates"][0]
        candidate["score_total"] = 79
        candidate["chart_file"] = ""
        csv_paths = save_screening_csvs(report, self.out)
        draft = build_email_draft(report, csv_paths, self.out)
        self.assertEqual([item[0] for item in draft["inline_images"]], ["overview-1440", "anomalies-1440"])
        self.assertNotIn("80分", draft["html_text"])
        self.assertIn("图表股票名单（0只）", draft["html_text"])
        self.assertIn("本次没有实际生成并附带的个股图表", draft["html_text"])
        self.assertNotIn("测试股份", draft["html_text"])
        self.assertNotIn("600001", draft["html_text"])
        self.assertIn("cid:overview-1440", draft["html_text"])
        self.assertEqual([name for name, _, _ in draft["attachments"]], ["候选股票名单.csv"])

    def test_email_lists_only_candidates_with_existing_inline_charts_before_stock_sections(self):
        report = self.sample_report()
        board = report["boards"][0]
        candidate = board["candidates"][0]
        chart_dir = self.out / "charts"
        chart_dir.mkdir()
        chart_path = chart_dir / "main_sh_600001_daily_3m.png"
        Image.new("RGB", (32, 24), "white").save(chart_path, format="PNG")
        candidate["chart_file"] = "charts/main_sh_600001_daily_3m.png"

        without_image = dict(candidate)
        without_image.update({
            "code": "600002", "name": "无图股份",
            "chart_file": "charts/600002_missing.png",
        })
        board["candidates"].append(without_image)

        csv_paths = save_screening_csvs(report, self.out)
        draft = build_email_draft(report, csv_paths, self.out)
        html = draft["html_text"]
        start = html.index("四、图表股票名单")
        end = html.index("五、个股图表")
        stock_list_table = html[start:end]

        self.assertNotIn("600001", stock_list_table)
        self.assertIn("测试股份", stock_list_table)
        self.assertNotIn("600002", stock_list_table)
        self.assertNotIn("无图股份", stock_list_table)
        self.assertLess(end, html.index("<h3 style='font-size:16px;margin:18px 0 6px'>沪市主板</h3>"))
        self.assertIn("图表股票名单（1只）", stock_list_table)
        self.assertEqual(
            [draft["inline_images"][0][0], draft["inline_images"][1][0], draft["inline_images"][2][1]],
            ["overview-1440", "anomalies-1440", "main_sh_600001_daily_3m.png"],
        )

    def test_inline_chart_is_downsampled_and_palette_optimized(self):
        image = Image.new("RGB", (1885, 1160), "white")
        draw = ImageDraw.Draw(image)
        for x in range(0, 1885, 12):
            draw.line((x, 120, x, 900), fill=(220, 0, 0) if x % 24 else (0, 150, 40), width=2)
        source = BytesIO()
        image.save(source, format="PNG")
        optimized = _optimize_inline_chart(source.getvalue())
        with Image.open(BytesIO(optimized)) as result:
            self.assertEqual(result.format, "PNG")
            self.assertEqual(result.width, 1400)
            self.assertLessEqual(len(optimized), len(source.getvalue()))

    def test_missing_secrets_does_not_attempt_smtp(self):
        report = self.sample_report()
        paths = save_screening_csvs(report, self.out)
        with patch.dict(os.environ, {}, clear=True), patch(
            "ashare.notifications.afternoon_1440.send_mime_message"
        ) as send:
            draft = build_email_draft(report, paths, self.out)
            status = send_email(draft)
        self.assertTrue(status.startswith("NOT_SENT_MISSING_SECRETS:"))
        send.assert_not_called()


if __name__ == "__main__":
    unittest.main()
