"""09:45 opening-collection report artifacts and email draft."""
from __future__ import annotations
import html, json
from pathlib import Path
from ashare.reporting.lifecycle import save_email_draft

def build_opening_collection_report(manifest: dict, output_dir: Path) -> tuple[dict, dict]:
    root = Path(output_dir)
    root.mkdir(parents=True, exist_ok=True)
    report = {
        "trade_date": manifest["trade_date"], "signal_date": manifest["signal_date"],
        "decision_time": "09:45",
        "overall_status": "PASS" if int(manifest["failed_stock_count"]) == 0 else "PARTIAL",
        "pool_count": int(manifest["pool_count"]),
        "complete_stock_count": int(manifest["complete_stock_count"]),
        "failed_stock_count": int(manifest["failed_stock_count"]),
        "expected_bars_per_stock": 3, "saved_bar_count": int(manifest["saved_bar_count"]),
        "expected_intervals": manifest["expected_intervals"], "source": "Tencent m5",
        "data_output_dir": manifest["output_dir"], "email_status": "PENDING", "archive_status": "PENDING",
    }
    (root / "opening_collection_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    lines = [
        "# 09:45 股票池前三根5分钟K线采集报告", "",
        f"- 交易日：{report['trade_date']}", f"- 股票池信号日：{report['signal_date']}",
        f"- 状态：{report['overall_status']}", f"- 股票池：{report['pool_count']}",
        f"- 完整股票：{report['complete_stock_count']}", f"- FAIL股票：{report['failed_stock_count']}",
        f"- 保存K线：{report['saved_bar_count']}（每只完整股票3根）",
        f"- 时间区间：{', '.join(report['expected_intervals'])}", "- 数据源：Tencent m5", "",
        "完整K线与失败代码见随报告归档的CSV。",
    ]
    (root / "report.md").write_text("\n".join(lines)+"\n", encoding="utf-8")
    plain = (f"09:45股票池前三根5分钟K线采集｜{report['trade_date']}\n状态：{report['overall_status']}\n"
        f"信号日：{report['signal_date']}\n股票池：{report['pool_count']}只；完整：{report['complete_stock_count']}只；"
        f"FAIL：{report['failed_stock_count']}只；保存K线：{report['saved_bar_count']}根。\n完整K线及失败代码CSV见附件。")
    body = ("<html><body><h2>09:45股票池前三根5分钟K线采集</h2><ul>"
        f"<li>交易日：{html.escape(report['trade_date'])}</li><li>信号日：{html.escape(report['signal_date'])}</li>"
        f"<li>状态：{html.escape(report['overall_status'])}</li><li>股票池：{report['pool_count']}只</li>"
        f"<li>完整：{report['complete_stock_count']}只</li><li>FAIL：{report['failed_stock_count']}只</li>"
        f"<li>保存K线：{report['saved_bar_count']}根</li></ul><p>完整K线及失败代码CSV见附件。</p></body></html>")
    draft = {"subject": f"A股09:45股票池前三根5分钟K线｜{report['trade_date']}｜{report['overall_status']}",
        "plain_text": plain, "html_text": body,
        "attachments": [("opening_bars.csv",(root/"opening_bars.csv").read_bytes(),"csv"),
                        ("failed_codes.csv",(root/"failed_codes.csv").read_bytes(),"csv")]}
    return report, save_email_draft(draft, root)
