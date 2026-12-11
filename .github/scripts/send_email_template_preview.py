from __future__ import annotations

import tempfile
import csv
from io import StringIO
from pathlib import Path
import pandas as pd
from PIL import Image, ImageDraw

from ashare.reporting.afternoon_1440 import save_screening_csvs, build_email_draft as build_1440_email_draft
from ashare.notifications.afternoon_1440 import send_email as send_1440_email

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


def require_market_hidden(label: str, draft: dict) -> None:
    forbidden = ("市场行情", "市场环境", "市场采集", "市场数据", "行业涨幅", "概念涨幅", "新浪实时行情")
    content = f"{draft.get('plain_text', '')}\n{draft.get('html_text', '')}"
    leaked = [term for term in forbidden if term in content]
    if leaked:
        raise RuntimeError(f"{label} market-off email contains hidden market content: {leaked}")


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
        require_market_hidden("09:26", auction_draft)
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
        require_market_hidden("09:45", opening_draft)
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
        require_market_hidden("15:30", draft)
        require_accepted("15:30", send_close_email(draft))

        # 14:40: 350 synthetic candidates, 40 real inline chart files, no collectors or archives.
        afternoon_dir = root / "afternoon_1440"
        afternoon_dir.mkdir()
        chart_dir = afternoon_dir / "charts"
        chart_dir.mkdir()
        board_defs = [
            ("main_sh", "沪市主板", "SH"),
            ("main_sz", "深市主板", "SZ"),
            ("chinext", "创业板", "CY"),
            ("star", "科创板", "STAR"),
        ]
        boards = []
        for board_code, board_name, prefix in board_defs:
            candidates = []
            all_rows = []
            for index in range(1, 89 if prefix in ("SH", "CY") else 88):
                code = f"{index:06d}"
                candidate = {
                    "board": board_code, "code": code, "name": f"测试{prefix}{index:03d}",
                    "types": ["A"], "final_candidate": True, "score_total": 95 - (index % 30),
                    "score_shape": 27, "score_volume": 22, "score_ma5": 18,
                    "score_candle": 15, "score_price": 10,
                    "chart_file": "", "chart_status": "NOT_SELECTED_CAPACITY",
                    "pattern": "合成测试形态", "session_close": 10.5, "ma5": 10.2,
                    "ma5_deviation_pct": 2.9, "today_vs_previous_day_volume_multiple": 1.8,
                    "yesterday_vs_previous_3day_avg_multiple": 0.8,
                    "lower_shadow_ratio": 0.1, "upper_shadow_ratio": 0.2,
                    "close_position": 0.8,
                }
                if index <= 10:
                    filename = f"{board_code}_{code}_daily_3m.png"
                    image = Image.new("RGB", (900, 420), "white")
                    draw = ImageDraw.Draw(image)
                    draw.text((30, 24), f"{board_name} {candidate['name']} score {candidate['score_total']}", fill="black")
                    for x in range(50, 850, 18):
                        top = 120 + ((x // 18) % 7) * 18
                        draw.line((x, top, x, top + 90), fill="red" if x % 36 else "green", width=3)
                    image.save(chart_dir / filename, format="PNG")
                    candidate["chart_file"] = f"charts/{filename}"
                    candidate["chart_status"] = "GENERATED"
                candidates.append(candidate)
                all_rows.append({"code": code, "name": candidate["name"], "screening_result": "candidate"})
            boards.append({
                "board": board_code, "board_name": board_name, "status": "PASS",
                "coverage": 1.0, "candidate_count": len(candidates), "failed_count": 0,
                "collection_fail_count": 0, "analysis_fail_count": 0,
                "strategy_evaluated_count": len(candidates), "strategy_excluded_history_count": 0,
                "filter_stages": [{"filter": "合成数据", "passed": len(candidates), "eliminated": 0}],
                "all_stock_rows": all_rows, "candidates": candidates,
                "valid_target_bars": 1, "universe_count": len(all_rows),
            })
        report_1440 = {
            "trade_date": trade_date, "decision_time": "14:40", "target_interval": "14:35-14:40",
            "candidate_total": sum(len(item["candidates"]) for item in boards),
            "overall_status": "PASS", "data_quality_status": "PASS", "email_status": "PENDING",
            "failed_total": 0, "collection_fail_count": 0, "analysis_fail_count": 0,
            "limit_up_total": 0, "board_selection": "ALL", "selected_boards": [item["board"] for item in boards],
            "collection_selection": {"collect_market": False, "collect_intraday": True, "market_context_version": "NOT_REQUESTED"},
            "market_context": {"status": "NOT_REQUESTED", "collection_status": "NOT_REQUESTED", "summary": {}},
            "chart_selection": {"selected_candidate_count": 40, "selected_capacity": 40, "generated_image_count": 40},
            "boards": boards, "failure_types": [],
        }
        csv_paths_1440 = save_screening_csvs(report_1440, afternoon_dir)
        draft_1440 = build_1440_email_draft(report_1440, csv_paths_1440, afternoon_dir)
        draft_1440["subject"] = "[模板测试14:40] " + draft_1440["subject"]
        require_market_hidden("14:40", draft_1440)
        if len(draft_1440.get("inline_images", [])) != 42:
            raise RuntimeError(f"14:40 expected 42 inline images including 2 summaries; got {len(draft_1440.get('inline_images', []))}")
        if "图表股票名单（40只）" not in draft_1440["html_text"]:
            raise RuntimeError("14:40 chart-stock list heading/count mismatch")
        attachment = draft_1440.get("attachments", [])
        if len(attachment) != 1 or attachment[0][0] != "候选股票名单.csv":
            raise RuntimeError("14:40 compact candidate CSV attachment missing")
        csv_rows = list(csv.reader(StringIO(attachment[0][1].decode("utf-8-sig"))))
        if len(csv_rows) != 89 or any(len(row) != 4 for row in csv_rows):
            raise RuntimeError(f"14:40 compact CSV expected 4 columns and 88 data rows (maximum board count); got {len(csv_rows)-1} rows")
        require_accepted("14:40", send_1440_email(draft_1440))


if __name__ == "__main__":
    main()
