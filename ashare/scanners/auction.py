"""09:25 auction analysis orchestration over the existing collector and strategy layers.

The command consumes already-collected cloud data. It never calls AKShare,
sends email, schedules itself, or treats the shared 3% gate as a buy signal.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

from ashare.analysis.daily_close import evaluate_daily_close
from ashare.reporting.auction import build_auction_report
from ashare.analysis.market_context import analyze_market_context, attach_stock_context
from ashare.storage.paths import data_root, results_root
from ashare.strategies.auction import evaluate_auction_batch

BJ = timezone(timedelta(hours=8))
ROOT = Path(__file__).resolve().parents[2]
CONFIG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
PARAMS = CONFIG["params"]
BOARDS = {
    "main_sh": "沪市主板",
    "main_sz": "深市主板",
    "chinext": "创业板",
    "star": "科创板",
}
AUCTION_DIR = "auction_daily"


def _read_csv(path: Path, *, dtype: dict | None = None) -> pd.DataFrame:
    if not path.is_file():
        raise FileNotFoundError(f"Required auction input is missing: {path}")
    return pd.read_csv(path, dtype=dtype or {"code": str}, encoding="utf-8-sig").fillna("")


def _key(row: dict) -> tuple[str, str, str]:
    return (
        str(row.get("signal_date", "")).strip(),
        str(row.get("board", "")).strip(),
        str(row.get("code", "")).strip().split(".")[0].zfill(6),
    )


def _load_pool_histories(pool: list[dict], root: Path) -> dict[str, pd.DataFrame]:
    histories: dict[str, pd.DataFrame] = {}
    for board in sorted({str(row["board"]) for row in pool}):
        if board not in ("main_sh", "main_sz"):
            raise ValueError(f"Unsupported auction pool board: {board}")
        daily_dir = root / "boards" / board / "daily"
        files = sorted(daily_dir.glob("*.csv"))
        if not files:
            raise RuntimeError(f"No daily bars available for auction analysis: {daily_dir}")
        frame = pd.concat(
            [pd.read_csv(path, dtype={"code": str}, encoding="utf-8-sig") for path in files],
            ignore_index=True,
        )
        frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
        for column in ("open", "high", "low", "close", "volume"):
            frame[column] = pd.to_numeric(frame[column], errors="coerce")
        frame = frame.dropna(subset=["date", "open", "high", "low", "close", "volume"])
        frame = frame.sort_values(["code", "date"]).drop_duplicates(
            ["code", "date"], keep="last"
        )
        wanted = {str(row.get("full_code") or row.get("code")) for row in pool
                  if row["board"] == board}
        for code, group in frame[frame["code"].isin(wanted)].groupby("code"):
            histories[str(code)] = group.reset_index(drop=True)
    return histories


def run_auction_analysis(trade_date: str | None = None) -> dict:
    trade_date = trade_date or os.getenv(
        "TRADE_DATE", datetime.now(BJ).strftime("%Y-%m-%d")
    )
    root = data_root()
    auction_dir = root / AUCTION_DIR
    pool_frame = _read_csv(auction_dir / f"{trade_date}_pool.csv")
    final_path = auction_dir / f"{trade_date}_final.csv"
    if pool_frame.empty:
        pool_rows: list[dict] = []
        final_rows: list[dict] = []
    else:
        pool_rows = pool_frame.to_dict("records")
        final_frame = _read_csv(final_path)
        final_rows = final_frame.to_dict("records")

    pool_index: dict[tuple[str, str, str], dict] = {}
    for row in pool_rows:
        key = _key(row)
        if key in pool_index:
            raise ValueError(f"Duplicate auction pool key: {key}")
        pool_index[key] = row
    final_index: dict[tuple[str, str, str], dict] = {}
    for row in final_rows:
        key = _key(row)
        if key in final_index:
            raise ValueError(f"Duplicate standardized auction result key: {key}")
        final_index[key] = row

    histories = _load_pool_histories(pool_rows, root) if pool_rows else {}
    ab_candidates = []
    prior_analysis_status = {}
    for key, stock in pool_index.items():
        code = str(stock.get("full_code") or stock.get("code"))
        history = histories.get(code)
        signal, reason = evaluate_daily_close(
            str(stock["board"]),
            {"code": code, "name": str(stock.get("name", ""))},
            history,
            str(stock["signal_date"]),
            PARAMS,
            BOARDS,
        )
        prior_analysis_status[key] = reason
        if signal and (signal.get("pattern_A") or signal.get("pattern_B")):
            ab_candidates.append({
                **stock,
                "pattern_A": bool(signal.get("pattern_A")),
                "pattern_B": bool(signal.get("pattern_B")),
                "prior_day_analysis_status": reason,
            })

    auction_records = []
    for key, stock in pool_index.items():
        record = final_index.get(key)
        if record is None:
            record = {
                **stock,
                "trade_date": trade_date,
                "row_status": "MISSING",
                "record_type": "auction_final_result_source_0926",
                "business_signal_time": "09:25",
                "source_timestamp": "",
                "error": "No standardized final-result row found for pool member",
            }
        auction_records.append(record)

    results = evaluate_auction_batch(
        auction_records,
        prior_limit_up_pool=pool_rows,
        ab_pattern_candidates=ab_candidates,
        max_auction_change_pct=3.0,
    )
    market_context = analyze_market_context(trade_date, "0926")
    for row in results:
        key = _key(row)
        row["prior_day_analysis_status"] = prior_analysis_status.get(
            key, "NOT_AVAILABLE"
        )
        attach_stock_context(row, market_context)
    market_context_summary = {
        "status": market_context["status"],
        "snapshot_version": market_context["snapshot_version"],
        "summary": market_context["summary"],
        "missing_files": market_context.get("missing_files", []),
    }
    output_dir = results_root("auction-analysis")
    report = build_auction_report(trade_date, results, output_dir, market_context=market_context_summary)
    report.update({
        "prior_pool_count": len(pool_rows),
        "standardized_result_count": len(final_rows),
        "ab_pattern_candidate_count": len(ab_candidates),
        "input_pool_file": str(auction_dir / f"{trade_date}_pool.csv"),
        "input_final_file": str(final_path),
        "buy_rules_status": "NOT_CONFIGURED",
        "score_status": "NOT_CONFIGURED",
    })
    report_path = Path(report["json_report"])
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def main() -> int:
    report = run_auction_analysis()
    print(json.dumps({
        key: value for key, value in report.items()
        if key not in ("recommendations",)
    }, ensure_ascii=False, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
