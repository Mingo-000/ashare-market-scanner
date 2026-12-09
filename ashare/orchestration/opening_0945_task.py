"""09:45 opening-bar collection, report, email and append-only archive orchestration."""
from __future__ import annotations
import argparse, json, os, shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path
from ashare.collectors.historical_opening_data import run_backfill
from ashare.reporting.opening_collection import build_opening_collection_report
from ashare.reporting.files import write_json_report
from ashare.reporting.lifecycle import archive_report, finalize_report, record_archive_status
from ashare.storage.paths import results_root
BJ=timezone(timedelta(hours=8))
REQUIRED_FILES=["opening_collection_report.json","report.md","opening_bars.csv","failed_codes.csv","email_body.html","email_body.txt"]

def run_opening_0945(trade_date: str | None = None) -> dict:
    trade_date=trade_date or datetime.now(BJ).strftime("%Y-%m-%d")
    run_id=str(os.getenv("ASHARE_RUN_ID") or os.getenv("GITHUB_RUN_ID") or "manual")
    collected=run_backfill(trade_date,run_id)
    output=results_root("opening-0945")/trade_date
    output.mkdir(parents=True,exist_ok=False)
    for name in ("opening_bars","failed_codes"):
        source=Path(collected["files"][name]); shutil.copy2(source,output/source.name)
    report,draft=build_opening_collection_report(collected,output)
    quality=finalize_report("opening_collection",report,output,REQUIRED_FILES)
    if quality["status"]!="PASS":
        record_archive_status(output,"BLOCKED_QUALITY_FAILED")
        raise RuntimeError("09:45 report quality gate failed: "+repr(quality["errors"]))
    try:
        from ashare.notifications.opening_collection import send_email
        email_status=send_email(draft)
    except Exception as exc: email_status="ERROR:"+repr(exc)
    report["email_status"]=email_status
    write_json_report(output/"opening_collection_report.json",report)
    (output/"report.md").write_text((output/"report.md").read_text(encoding="utf-8")+f"\n- 邮件状态：{email_status}\n",encoding="utf-8")
    quality=finalize_report("opening_collection",report,output,REQUIRED_FILES)
    try:
        archive=archive_report("opening_collection",trade_date,run_id,output)
        archive_status=archive.get("status","FAILED")
        record_archive_status(output,archive_status,archive.get("error"),archive)
    except Exception as exc:
        archive_status="FAILED"; record_archive_status(output,archive_status,repr(exc))
    summary={"trade_date":trade_date,"signal_date":collected["signal_date"],"overall_status":report["overall_status"],
        "pool_count":collected["pool_count"],"complete_stock_count":collected["complete_stock_count"],
        "failed_stock_count":collected["failed_stock_count"],"saved_bar_count":collected["saved_bar_count"],
        "report_quality_status":quality["status"],"email_status":email_status,"archive_status":archive_status,
        "report_dir":str(output),"data_output_dir":collected["output_dir"]}
    print(json.dumps(summary,ensure_ascii=False,indent=2),flush=True)
    return {**summary,"exit_code":0 if not collected["failed_stock_count"] and email_status.startswith("SMTP_ACCEPTED") and archive_status=="ARCHIVED" else 2}

def main(argv: list[str] | None = None) -> int:
    from ashare.orchestration.collection_task import normalize_trade_date
    parser=argparse.ArgumentParser(description="Run the complete 09:45 opening-bar collection and delivery.")
    parser.add_argument("--trade-date",default=os.getenv("TRADE_DATE"))
    args=parser.parse_args(argv)
    return int(run_opening_0945(normalize_trade_date(args.trade_date))["exit_code"])

if __name__=="__main__": raise SystemExit(main())
