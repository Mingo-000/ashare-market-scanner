from __future__ import annotations

import tempfile
from pathlib import Path
import pandas as pd

from ashare.reporting.auction import build_auction_report
from ashare.notifications.auction import notify_auction_report
from ashare.reporting.opening_collection import build_opening_collection_report
from ashare.notifications.opening_collection import send_email as send_opening_email
from ashare.reporting.daily_close import build_email_draft
from ashare.notifications.daily_close import send_email as send_close_email


def require_accepted(label: str, status: str) -> None:
    print(f"{label}: {status}", flush=True)
    if not status.startswith("SMTP_ACCEPTED"):
        raise RuntimeError(f"{label} email was not accepted by SMTP: {status}")


def main() -> None:
    # Synthetic records only. No collector, market-data API, archive or
    # production workflow is invoked. Each email is explicitly marked as test.
    trade_date = "2026-12-10"
    with tempfile.TemporaryDirectory(prefix="ashare-email-template-preview-") as temp:
        root = Path(temp)

        auction_rows = [
            {"code": code, "name": name, "board": board, "buy_decision": "BUY",
             "auction_score": score, "auction_change_pct": 2.1,
             "ab_pattern_strategy_status": "PASS",
             "ordinary_limit_up_strategy_status": "PASS",
             "score_status": "SCORED"}
            for code, name, board, score in [
                ("600001", "测试沪市", "main_sh", 91.2),
                ("000001", "测试深市", "main_sz", 88.6),
                ("300001", "测试创业", "chinext", 86.4),
                ("688001", "测试科创", "star", 84.8),
            ]
        ]
        auction = build_auction_report(
            trade_date, auction_rows, root / "auction",
            market_context={"status": "PASS", "collection_status": "PASS",
                            "data_quality_status": "PASS", "input_completeness_status": "AVAILABLE", "failure_types": []},
        )
        auction_draft = auction["email_draft"]
        auction_draft["subject"] = "[模板测试09:26] " + auction_draft["subject"]
        require_accepted("09:26", notify_auction_report(auction_draft, enabled=True))

        opening_dir = root / "opening"
        opening_dir.mkdir()
        (opening_dir / "opening_bars.csv").write_text(
            "code,bar_start,bar_end\n600001,09:30,09:35\n", encoding="utf-8")
        (opening_dir / "failed_codes.csv").write_text("code,status\n", encoding="utf-8")
        manifest = {
            "trade_date": trade_date, "signal_date": "2026-12-09",
            "pool_count": 1, "complete_stock_count": 1, "failed_stock_count": 0,
            "saved_bar_count": 3,
            "expected_intervals": ["09:30-09:35", "09:35-09:40", "09:40-09:45"],
            "output_dir": str(opening_dir),
        }
        _, opening_draft = build_opening_collection_report(
            manifest, opening_dir,
            analysis_rows=[{"code": "600001", "name": "测试沪市",
                            "strategy_status": "PENDING_RULES",
                            "strategy_candidate": False}],
            market_context={"status": "PASS", "collection_status": "PASS"},
            data_quality_status="PASS", strategy_status="PENDING_RULES",
            overall_status="PASS",
        )
        opening_draft["subject"] = "[模板测试09:45] " + opening_draft["subject"]
        require_accepted("09:45", send_opening_email(opening_draft))

        close_dir = root / "close"
        close_dir.mkdir()
        all_csv = close_dir / "全市场筛选结果.csv"
        candidate_csv = close_dir / "交集候选股票.csv"
        all_csv.write_text("code,name\n600001,测试沪市\n000001,测试深市\n", encoding="utf-8-sig")
        candidate_csv.write_text("code,name,score_total\n600001,测试沪市,92\n000001,测试深市,89\n", encoding="utf-8-sig")
        dates = pd.date_range("2026-11-20", periods=8, freq="B")
        history = pd.DataFrame({
            "date": dates, "open": [10, 10.1, 10.2, 10.1, 10.3, 10.4, 10.5, 10.6],
            "high": [10.2, 10.3, 10.4, 10.3, 10.5, 10.6, 10.7, 10.8],
            "low": [9.9, 10.0, 10.1, 10.0, 10.2, 10.3, 10.4, 10.5],
            "close": [10.1, 10.2, 10.1, 10.2, 10.4, 10.5, 10.6, 10.7],
            "volume": [1000, 1100, 1050, 1200, 1300, 1250, 1400, 1500],
        })
        candidates = [
            {"board": "main_sh", "full_code": "sh.600001", "code": "600001",
             "name": "测试沪市", "types": ["A"], "signal_date": trade_date,
             "close": 10.7, "limit_price": 10.7, "volume_ratio": 1.5,
             "ma5_deviation_pct": 2.0, "score_total": 92},
            {"board": "main_sz", "full_code": "sz.000001", "code": "000001",
             "name": "测试深市", "types": ["B"], "signal_date": trade_date,
             "close": 10.7, "limit_price": 10.7, "volume_ratio": 1.3,
             "ma5_deviation_pct": 1.8, "score_total": 89},
        ]
        boards = {
            "main_sh": {"history": {"sh.600001": history}},
            "main_sz": {"history": {"sz.000001": history}},
        }
        draft = build_email_draft(
            trade_date, candidates, boards,
            [{"code": r["code"], "name": r["name"]} for r in candidates],
            candidate_csv, all_csv,
            {"main_sh": "沪市主板", "main_sz": "深市主板"},
            ("main_sh", "main_sz"), close_dir,
            market_context={"status": "PASS", "collection_status": "PASS",
                            "data_quality_status": "PASS"},
        )
        draft["subject"] = "[模板测试15:30] " + draft["subject"]
        require_accepted("15:30", send_close_email(draft))


if __name__ == "__main__":
    main()
