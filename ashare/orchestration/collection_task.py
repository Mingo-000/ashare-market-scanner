"""Independent market-data and four-board collection entry points."""
from __future__ import annotations

import argparse
import json
import os
from datetime import date, datetime, timedelta, timezone

from ashare.storage.paths import data_root, results_root, universe_data_root

BJ = timezone(timedelta(hours=8))
BOARDS = ("main_sh", "main_sz", "chinext", "star")


def _record_receipt(component: str, trade_date: str, status: str, details: dict) -> None:
    from ashare.orchestration.run_receipts import record_collection_receipt, file_sha256
    payload = dict(details or {})
    for key in ("snapshot_path", "report_path"):
        value = payload.get(key)
        if value:
            payload[key + "_sha256"] = file_sha256(value)
    workflow = os.getenv("ASHARE_RECEIPT_WORKFLOW", "").strip()
    if workflow:
        record_collection_receipt(workflow, trade_date, component, status, payload)


def normalize_trade_date(value: str | None) -> str:
    """Normalize workflow dates to ISO Beijing trading dates."""
    raw = (value or "").strip()
    today = datetime.now(BJ).date()
    if not raw:
        return today.isoformat()
    try:
        parsed = date.fromisoformat(raw)
    except ValueError:
        parsed = None
        for fmt in ("%m/%d", "%m-%d"):
            try:
                short_date = datetime.strptime(raw, fmt).date()
                parsed = date(today.year, short_date.month, short_date.day)
                break
            except ValueError:
                continue
        if parsed is None:
            raise SystemExit("Invalid trade_date. Use YYYY-MM-DD, or M/D for the current year.")
    if parsed > today:
        raise SystemExit(f"Future trade_date is not allowed: {parsed.isoformat()}")
    return parsed.isoformat()


def main(task: str | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run one isolated collection component.")
    parser.add_argument("--board", choices=BOARDS, default=os.getenv("BOARD"))
    parser.add_argument("--trade-date", default=os.getenv("TRADE_DATE"))
    args, _ = parser.parse_known_args()
    raw_trade_date = (args.trade_date or os.getenv("TRADE_DATE", "")).strip()
    if task == "daily-board" and not raw_trade_date:
        manifest_path = universe_data_root() / "universe" / "current_manifest.json"
        if not manifest_path.is_file():
            raise SystemExit("No explicit trade_date and no current universe manifest is available")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        trade_date = normalize_trade_date(str(manifest.get("as_of_date") or ""))
        if not manifest.get("as_of_date"):
            raise SystemExit("Current universe manifest has no as_of_date")
    else:
        trade_date = normalize_trade_date(raw_trade_date)
    os.environ["TRADE_DATE"] = trade_date

    if task in ("market-constituents-baseline", "market-constituents-weekly"):
        from ashare.collectors.preparation.board_pool import BoardPoolCollector
        from ashare.collectors.preparation.concept_pool import ConceptPoolCollector
        mode = "baseline" if task == "market-constituents-baseline" else "weekly"
        results = {
            "industry": BoardPoolCollector().collect(trade_date, mode=mode),
            "concept": ConceptPoolCollector().collect(trade_date, mode=mode),
        }
        print(json.dumps(results, ensure_ascii=False, indent=2), flush=True)
        accepted = {"PASS", "SKIPPED_ALREADY_COLLECTED", "ALREADY_INITIALIZED", "SKIPPED_NOT_LAST_TRADING_DAY"}
        return 0 if all(item.get("status") in accepted for item in results.values()) else 2

    if task in ("market-context-0926", "market-context-1030", "market-context-1045", "market-context-1110", "market-context-1420", "market-context-1440", "market-context-1530"):
        from ashare.collectors.market_context_sina import MarketIndexCollector
        collector = MarketIndexCollector()
        if task == "market-context-1440":
            result = collector.collect_live_snapshot(trade_date=trade_date)
            version = str(result["snapshot_version"])
            collected_at = str(result.get("market_snapshot_time_bj") or "")
            os.environ["MARKET_CONTEXT_VERSION"] = version
            os.environ["MARKET_CONTEXT_COLLECTED_AT_BJ"] = collected_at
            github_env = os.getenv("GITHUB_ENV")
            if github_env:
                with open(github_env, "a", encoding="utf-8") as stream:
                    stream.write(f"MARKET_CONTEXT_VERSION={version}\n")
                    stream.write(f"MARKET_CONTEXT_COLLECTED_AT_BJ={collected_at}\n")
        else:
            version = os.getenv("MARKET_CONTEXT_VERSION", task.rsplit("-", 1)[1]).strip()
            result = collector.collect_snapshot(version, trade_date=trade_date)
        print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
        sector = result.get("sector_daily", {})
        status = sector.get("status")
        normalized = ("PASS" if status == "PASS" or
                      (status == "ALREADY_COLLECTED" and sector.get("reuse_verified")) else
                      "PARTIAL" if status == "PARTIAL" else
                      "MISSING" if status == "MISSING" and result.get("report_path") else
                      "SKIPPED_NOT_TRADING_DAY" if status == "SKIPPED_NOT_TRADING_DAY" else "FAIL")
        _record_receipt(
            "market_context_" + version, trade_date, normalized,
            {"snapshot_path": sector.get("file"), "report_path": result.get("report_path"),
             "source_status": status, "reuse_verified": bool(sector.get("reuse_verified")),
             "snapshot_version": version,
             "snapshot_mode": result.get("snapshot_mode") or sector.get("snapshot_mode"),
             "market_snapshot_time_bj": result.get("market_snapshot_time_bj") or sector.get("collected_at_bj"),
             "collected_at_bj": sector.get("collected_at_bj"),
             "coverage": sector.get("coverage"),
             "expected_sectors": sector.get("expected_sectors"),
             "rows_total": sector.get("rows_total")},
        )
        return 0 if (
            status == "PASS"
            or (status == "ALREADY_COLLECTED" and sector.get("reuse_verified"))
            or status == "SKIPPED_NOT_TRADING_DAY"
            or (status == "MISSING" and bool(result.get("report_path")))
        ) else 2

    if task == "daily-board":
        if args.board not in BOARDS:
            raise SystemExit("--board must be one of: " + ", ".join(BOARDS))
        from ashare.collectors.tencent_daily import main as collect_daily_board
        result = collect_daily_board(args.board, as_of_date=trade_date)
        verdict = result.get("verdict")
        _record_receipt(
            "daily_bars_" + args.board, trade_date,
            "PASS" if verdict == "PASS_100_PERCENT_COVERAGE" else
            "PARTIAL" if int(result.get("valid_rows", 0) or 0) > 0 else "FAIL",
            {"snapshot_path": str(data_root() / "boards" / args.board / "daily" / (trade_date + ".csv")),
             "report_path": str(results_root("board-daily-collection") / (args.board + "_tencent_report.json")),
             "source_status": verdict, "expected_stocks": result.get("universe_count"),
             "processed_stocks": result.get("processed_stocks"),
             "successful_stocks": result.get("successful_stocks"),
             "valid_rows": result.get("valid_rows")},
        )
        print(json.dumps({
            key: value for key, value in result.items()
            if key not in ("errors_sample", "invalid_examples")
        }, ensure_ascii=False, indent=2), flush=True)
        return 0 if result.get("verdict") == "PASS_100_PERCENT_COVERAGE" else 2

    raise SystemExit("Unsupported collection task: " + str(task))


if __name__ == "__main__":
    raise SystemExit(main())
