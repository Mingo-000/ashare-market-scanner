import tempfile
import unittest
from pathlib import Path
from ashare.reporting.opening_collection import build_opening_collection_report

class Opening0945ReportingTests(unittest.TestCase):
    def test_builds_report_and_email_with_both_csv_attachments(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            (root/"opening_bars.csv").write_text("code,bar_start,bar_end\n600001,09:30,09:35\n",encoding="utf-8")
            (root/"failed_codes.csv").write_text("code,status\n",encoding="utf-8")
            manifest={"trade_date":"2026-12-08","signal_date":"2026-12-07","pool_count":1,
                "complete_stock_count":1,"failed_stock_count":0,"saved_bar_count":3,
                "expected_intervals":["09:30-09:35","09:35-09:40","09:40-09:45"],
                "output_dir":"/tmp/opening_data"}
            report,draft=build_opening_collection_report(manifest,root)
            self.assertEqual(report["overall_status"],"PASS")
            self.assertEqual(len(draft["attachments"]),2)
            for name in ("opening_collection_report.json","report.md","email_body.html","email_body.txt"):
                self.assertTrue((root/name).is_file())

if __name__=="__main__": unittest.main()
