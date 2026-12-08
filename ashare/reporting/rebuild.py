"""Regenerate report artifacts from persisted upstream results; never rerun analysis or strategies."""
from __future__ import annotations
import argparse, csv, json, shutil
from pathlib import Path

def _copy_matching(source: Path, target: Path, pattern: str):
    for path in source.glob(pattern):
        if path.is_file(): shutil.copy2(path, target / path.name)

def _finalize(report_type, report, target, required):
    from ashare.reporting.lifecycle import finalize_report
    quality = finalize_report(report_type, report, target, required)
    return quality

def rebuild_report(report_type: str, source_dir: Path, output_dir: Path):
    source, target = Path(source_dir), Path(output_dir)
    if source.resolve() == target.resolve(): raise ValueError("source and output directories must differ")
    if not source.is_dir(): raise FileNotFoundError(source)
    target.mkdir(parents=True, exist_ok=True)

    if report_type in {"intraday", "daily_1440"}:
        from ashare.reporting.afternoon_1440 import save_screening_csvs, write_reports, build_email_draft
        report = json.loads((source / "four_board_afternoon_report.json").read_text(encoding="utf-8"))
        for board in report.get("boards", []):
            for candidate in board.get("candidates", []):
                chart = candidate.get("chart_file")
                if chart and (source / chart).is_file():
                    dest = target / chart; dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(source / chart, dest)
        csv_paths = save_screening_csvs(report, target)
        write_reports(report, target)
        build_email_draft(report, csv_paths, target)
        quality = _finalize(report_type, report, target, [
            "four_board_afternoon_report.json", "four_board_afternoon_report.md",
            "全市场逐股筛选结果.csv", "候选股票明细.csv", "email_body.html", "email_body.txt"])
        return {"status": "REBUILT", "report_type": report_type, "quality": quality}

    if report_type == "daily_close":
        from ashare.reporting.daily_close import build_email_draft, write_report_markdown
        report = json.loads((source / "four_board_daily_close_report.json").read_text(encoding="utf-8"))
        for candidate in report.get("candidates", []):
            chart = source / f"close_{candidate.get('board')}_{candidate.get('code')}.png"
            if chart.is_file(): shutil.copy2(chart, target / chart.name)
        for name in ("沪深主板AB与收盘涨停交集.csv", "沪深主板全市场逐股筛选结果.csv",
                     "close_candidates.csv", "limit_up_candidates.csv"):
            if (source / name).is_file(): shutil.copy2(source / name, target / name)
        candidate_csv = target / "沪深主板AB与收盘涨停交集.csv"
        all_csv = target / "沪深主板全市场逐股筛选结果.csv"
        (target / "four_board_daily_close_report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        write_report_markdown(report, target)
        build_email_draft(report.get("trade_date"), report.get("candidates", []), {},
            [], candidate_csv, all_csv,
            {"main_sh": "沪市主板", "main_sz": "深市主板"}, ("main_sh", "main_sz"),
            target, report.get("market_context", {}))
        quality = _finalize(report_type, report, target, [
            "four_board_daily_close_report.json", "report.md",
            "沪深主板AB与收盘涨停交集.csv", "沪深主板全市场逐股筛选结果.csv",
            "close_candidates.csv", "limit_up_candidates.csv", "email_body.html", "email_body.txt"])
        return {"status": "REBUILT", "report_type": report_type, "quality": quality}

    if report_type == "auction":
        import pandas as pd
        from ashare.reporting.auction import build_auction_report
        summary = json.loads((source / "auction_analysis_report.json").read_text(encoding="utf-8"))
        rows = pd.read_csv(source / "auction_full_pool_analysis.csv", dtype={"code": str},
            encoding="utf-8-sig").fillna("").to_dict("records")
        report = build_auction_report(summary["trade_date"], rows, target, summary.get("market_context"))
        return {"status": "REBUILT", "report_type": report_type,
                "quality": report.get("report_quality"), "archive_status": report.get("archive_status")}

    if report_type == "replay":
        from ashare.reporting.replay import render_replay_markdown
        summary = json.loads((source / "hybrid_daily_v2_summary.json").read_text(encoding="utf-8"))
        _copy_matching(source, target, "hybrid_daily_v2_*")
        source_markdown = source / "hybrid_daily_v2_report.md"
        if not source_markdown.is_file():
            raise FileNotFoundError("Exact replay date window/counts require the saved original report markdown")
        import re
        original = source_markdown.read_text(encoding="utf-8")
        window = re.search(r"数据窗口：([0-9]{4}-[0-9]{2}-[0-9]{2}) 至 ([0-9]{4}-[0-9]{2}-[0-9]{2})", original)
        counts = re.search(r"候选事件：([0-9]+)；当日收盘参考可买：([0-9]+)；涨停次日观察：([0-9]+)；次日开盘假设可买：([0-9]+)", original)
        if not window or not counts:
            raise ValueError("Saved replay report is missing exact date-window/count provenance")
        dates = [window.group(1), window.group(2)]
        signal_dates = summary["signal_dates"]
        events_path = source / "hybrid_daily_v2_candidates.csv"
        with events_path.open(encoding="utf-8-sig", newline="") as stream:
            events = list(csv.DictReader(stream))
        total = len(events)
        close_n = sum(row.get("trade_path") == "same_day_close_reference" for row in events)
        obs_n = sum(row.get("trade_path") == "limit_up_next_day_open" for row in events)
        buy_n = sum(row.get("trade_path") == "limit_up_next_day_open" and
                    str(row.get("next_day_buy_eligible", "")).lower() in {"true", "1", "yes"} for row in events)
        expected_counts = [int(counts.group(i)) for i in range(1, 5)]
        if [total, close_n, obs_n, buy_n] != expected_counts:
            raise ValueError("Replay CSV event counts do not match the saved report snapshot")
        markdown = render_replay_markdown(dates, signal_dates, total, close_n, obs_n, buy_n, summary["performance"])
        (target / "hybrid_daily_v2_report.md").write_text(markdown, encoding="utf-8")
        manifest_input = {"trade_date": dates[-1], "data_window": dates,
                          "signal_dates": signal_dates, "event_count": total,
                          "source_audit": audit, "performance": summary["performance"]}
        quality = _finalize(report_type, manifest_input, target, [
            "hybrid_daily_v2_summary.json", "hybrid_daily_v2_report.md",
            "hybrid_daily_v2_candidates.csv"])
        return {"status": "REBUILT", "report_type": report_type, "quality": quality}

    if report_type == "optimization":
        from ashare.reporting.optimizer import render_optimizer_markdown
        summary = json.loads((source / "v3_summary.json").read_text(encoding="utf-8"))
        _copy_matching(source, target, "v3_*.csv")
        shutil.copy2(source / "v3_summary.json", target / "v3_summary.json")
        signal_dates = list(summary.get("train_dates", [])) + list(summary.get("test_dates", []))
        markdown = render_optimizer_markdown(summary["data_window"], signal_dates,
            len(summary.get("train_dates", [])), summary.get("parallel_workers", 0),
            summary.get("best_by_path", {}))
        (target / "v3_report.md").write_text(markdown, encoding="utf-8")
        manifest_input = {"trade_date": summary["data_window"][-1],
            "data_window": summary["data_window"], "signal_dates": signal_dates,
            "train_dates": summary.get("train_dates", []), "test_dates": summary.get("test_dates", []),
            "best_by_path": summary.get("best_by_path", {})}
        required = ["v3_summary.json", "v3_report.md"]
        required.extend(path.name for path in target.glob("v3_*.csv"))
        quality = _finalize(report_type, manifest_input, target, required)
        return {"status": "REBUILT", "report_type": report_type, "quality": quality}

    raise ValueError(f"unsupported report_type: {report_type}")

def main(argv=None):
    parser = argparse.ArgumentParser(description="Rebuild reports from saved outputs only; no upstream execution.")
    parser.add_argument("--type", required=True,
        choices=("intraday", "daily_1440", "daily_close", "auction", "replay", "optimization"))
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--archive", action="store_true", help="Append the rebuilt report to GitHub reports branch")
    parser.add_argument("--experiment-id", help="Required when archiving replay/optimization reports")
    args = parser.parse_args(argv)
    result = rebuild_report(args.type, args.source, args.output)
    if args.archive and args.type != "auction":
        from ashare.reporting.lifecycle import archive_report
        manifest = json.loads((args.output / "manifest.json").read_text(encoding="utf-8"))
        result["archive"] = archive_report(args.type, str(manifest["trade_date"]),
            str(manifest["run_id"]), args.output, experiment_id=args.experiment_id)
    elif args.archive and args.type == "auction":
        result["archive"] = {"status": result.get("archive_status", "handled_by_auction_report_builder")}
    print(json.dumps(result, ensure_ascii=False, indent=2))

if __name__ == "__main__": main()
