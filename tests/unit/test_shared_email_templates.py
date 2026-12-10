import tempfile,unittest
from pathlib import Path
from ashare.reporting.templates.common import render_email_document
from ashare.reporting.templates.auction import render_auction_html
from ashare.reporting.templates.daily_close import render_email as render_close
from ashare.reporting.opening_collection import build_opening_collection_report
class SharedEmailTemplateTests(unittest.TestCase):
 def test_shared_shell(self):
  body=render_email_document(title="任务",trade_date="2026-12-10",status="PARTIAL",data_quality="FAIL",overview_rows=[("采集股票","100只")],sections=[("采集情况","<p>业务内容</p>")],failures=[{"type":"市场行情","status":"FAIL","detail":"缺失文件"}])
  for x in ("运行概况","数据异常","市场行情","border-collapse:separate"): self.assertIn(x,body)
 def test_auction_rule_text(self):
  body=render_auction_html("2026-12-10",[],{"status":"PASS"},"NOT_CONFIGURED",20)
  self.assertIn("连续特征",body); self.assertIn("不设置固定涨幅门槛",body)
 def test_close_intersection_and_attachments(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d); a=root/"all.csv"; c=root/"intersection.csv"; a.write_text("code\n600001\n"); c.write_text("code\n600001\n")
   draft=render_close("2026-12-10",[],{},{"main_sh":"沪市主板"},("main_sh",),root,c,a,{})
  self.assertIn("交集；非并集",draft["plain_text"]); self.assertIn("A/B形态（A或B）与收盘涨停的交集",draft["html_text"])
  self.assertEqual([x[0] for x in draft["attachments"]],["all.csv","intersection.csv"])
 def test_opening_three_bar_contract(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d); (root/"opening_bars.csv").write_text("code\n"); (root/"failed_codes.csv").write_text("code\n")
   m={"trade_date":"2026-12-10","signal_date":"2026-12-09","pool_count":1,"complete_stock_count":1,"failed_stock_count":0,"saved_bar_count":3,"expected_intervals":["09:30-09:35","09:35-09:40","09:40-09:45"]}
   _,draft=build_opening_collection_report(m,root)
  self.assertIn("每股3根",draft["html_text"]); self.assertIn("运行概况",draft["html_text"])
  self.assertEqual([x[0] for x in draft["attachments"]],["opening_bars.csv","failed_codes.csv"])
if __name__=="__main__": unittest.main()
