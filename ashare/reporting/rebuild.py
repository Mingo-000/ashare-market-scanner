"""Regenerate reports from saved upstream outputs; never rerun analysis or strategies."""
from __future__ import annotations
import argparse, json, shutil
from pathlib import Path

def rebuild_report(report_type: str, source_dir: Path, output_dir: Path):
    source, target = Path(source_dir), Path(output_dir)
    if source.resolve() == target.resolve(): raise ValueError("source and output directories must differ")
    target.mkdir(parents=True, exist_ok=True)
    if report_type == "daily_1440":
        from ashare.reporting.afternoon_1440 import save_screening_csvs, write_reports
        report = json.loads((source / "four_board_afternoon_report.json").read_text(encoding="utf-8"))
        for board in report.get("boards", []):
            for c in board.get("candidates", []):
                chart = c.get("chart_file")
                if chart and (source / chart).is_file():
                    dest = target / chart; dest.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(source / chart, dest)
        csv_paths = save_screening_csvs(report, target); write_reports(report, target)
        return {"status": "REBUILT", "report_type": report_type, "report": report, "csv_paths": csv_paths}
    if report_type == "daily_close":
        from ashare.reporting.templates.daily_close import render_markdown
        report = json.loads((source / "four_board_daily_close_report.json").read_text(encoding="utf-8"))
        for c in report.get("candidates", []):
            chart = source / f"close_{c.get('board')}_{c.get('code')}.png"
            if chart.is_file(): shutil.copy2(chart, target / chart.name)
        for name in ("沪深主板AB与收盘涨停交集.csv", "沪深主板全市场逐股筛选结果.csv", "close_candidates.csv", "limit_up_candidates.csv"):
            if (source / name).is_file(): shutil.copy2(source / name, target / name)
        (target / "report.md").write_text(render_markdown(report), encoding="utf-8")
        (target / "four_board_daily_close_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return {"status": "REBUILT", "report_type": report_type, "report": report}
    if report_type == "auction":
        import pandas as pd
        from ashare.reporting.auction import build_auction_report
        summary = json.loads((source / "auction_analysis_report.json").read_text(encoding="utf-8"))
        rows = pd.read_csv(source / "auction_full_pool_analysis.csv", dtype={"code": str}, encoding="utf-8-sig").fillna("").to_dict("records")
        return {"status": "REBUILT", "report_type": report_type, "report": build_auction_report(summary["trade_date"], rows, target, summary.get("market_context"))}
    raise ValueError(f"unsupported report_type: {report_type}")

def main(argv=None):
    parser = argparse.ArgumentParser(description="Rebuild report presentation from saved result files only.")
    parser.add_argument("--type", required=True, choices=("daily_1440", "daily_close", "auction"))
    parser.add_argument("--source", required=True, type=Path); parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv); result = rebuild_report(args.type, args.source, args.output)
    print(json.dumps({k: v for k, v in result.items() if k not in {"report", "csv_paths"}}, ensure_ascii=False, indent=2))
if __name__ == "__main__": main()
