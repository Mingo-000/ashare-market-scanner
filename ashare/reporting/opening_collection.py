"""09:45 opening-collection report artifacts and email draft."""
from __future__ import annotations
import html, json
from pathlib import Path
from ashare.reporting.lifecycle import save_email_draft
from ashare.reporting.files import write_csv_rows

def build_opening_collection_report(
    manifest: dict,
    output_dir: Path,
    *,
    analysis_rows: list[dict] | None = None,
    market_context: dict | None = None,
    data_quality_status: str = "UNASSESSED",
    failure_types: list[dict] | None = None,
    strategy_status: str = "NOT_CONFIGURED",
    collection_selection: dict | None = None,
    overall_status: str | None = None,
) -> tuple[dict, dict]:
    root = Path(output_dir)
    root.mkdir(parents=True, exist_ok=True)
    include_analysis = analysis_rows is not None
    analysis_rows = list(analysis_rows or [])
    analysis_csv = root / "opening_0945_analysis.csv" if include_analysis else None
    if include_analysis:
        if analysis_rows:
            write_csv_rows(analysis_csv, analysis_rows, exclude_nested=True)
        else:
            analysis_csv.write_text(
                "trade_date,signal_date,board,code,name,opening_price,opening_gap_pct,"
                "first_bar_return_pct,three_bar_return_pct,three_bar_high_pct,three_bar_low_pct,"
                "three_bar_range_pct,three_bar_volume,volume_vs_previous_day_pct,close_direction,"
                "prior_history_status,data_status,strategy_status,strategy_candidate\n",
                encoding="utf-8",
            )
    market_context = dict(market_context or {"status": "NOT_REQUESTED", "collection_status": "NOT_REQUESTED"})
    failure_types = list(failure_types or [])
    report = {
        "trade_date": manifest["trade_date"], "signal_date": manifest["signal_date"],
        "decision_time": "09:45",
        "overall_status": overall_status or ("PASS" if int(manifest["failed_stock_count"]) == 0 else "PARTIAL"),
        "pool_count": int(manifest["pool_count"]),
        "complete_stock_count": int(manifest["complete_stock_count"]),
        "failed_stock_count": int(manifest["failed_stock_count"]),
        "expected_bars_per_stock": 3, "saved_bar_count": int(manifest["saved_bar_count"]),
        "expected_intervals": manifest.get("expected_intervals", []), "source": "Tencent m5",
        "data_output_dir": manifest.get("output_dir"),
        "analysis_count": len(analysis_rows), "analysis_csv": str(analysis_csv) if analysis_csv else None,
        "strategy_status": strategy_status,
        "strategy_candidate_count": sum(bool(row.get("strategy_candidate")) for row in analysis_rows),
        "market_context": market_context,
        "market_collection_status": market_context.get("collection_status", market_context.get("status", "NOT_REQUESTED")),
        "data_quality_status": data_quality_status, "failure_types": failure_types,
        "collection_selection": dict(collection_selection or {}),
        "email_status": "PENDING", "archive_status": "PENDING",
    }
    (root / "opening_collection_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    lines = [
        "# 09:45 股票池前三根5分钟K线采集报告", "",
        f"- 交易日：{report['trade_date']}", f"- 股票池信号日：{report['signal_date']}",
        f"- 状态：{report['overall_status']}", f"- 股票池：{report['pool_count']}",
        f"- 完整股票：{report['complete_stock_count']}", f"- FAIL股票：{report['failed_stock_count']}",
        f"- 保存K线：{report['saved_bar_count']}（每只完整股票3根）",
        f"- 分析股票：{report['analysis_count']}", f"- 策略状态：{report['strategy_status']}（候选 {report['strategy_candidate_count']}）",
        f"- 数据质量：{report['data_quality_status']}",
        f"- 市场采集：{report['market_collection_status']}",
        f"- 时间区间：{', '.join(report['expected_intervals'])}", "- 数据源：Tencent m5", "",
        *[f"- 失败：{item.get('type')}｜状态 {item.get('status')}｜覆盖 {item.get('covered_count', '-')}/{item.get('expected_count', '-')}" for item in failure_types],
        "完整K线、分析特征和失败代码见CSV附件。",
    ]
    (root / "report.md").write_text("\n".join(lines)+"\n", encoding="utf-8")
    plain = (f"09:45股票池开盘分析｜{report['trade_date']}\n状态：{report['overall_status']}；数据质量：{report['data_quality_status']}\n"
        f"信号日：{report['signal_date']}\n股票池：{report['pool_count']}只；完整：{report['complete_stock_count']}只；"
        f"FAIL：{report['failed_stock_count']}只；保存K线：{report['saved_bar_count']}根；分析：{report['analysis_count']}只。\n"
        f"策略状态：{report['strategy_status']}；买入候选：{report['strategy_candidate_count']}只。\n"
        f"市场采集：{report['market_collection_status']}。\n"
        + "\n".join(f"数据失败：{item.get('type')}｜{item.get('status')}｜{item.get('missing_sources', item.get('missing_files', []))}" for item in failure_types)
        + "\n完整K线、分析特征和失败代码CSV见附件。")
    body = ("<html><body><h2>09:45股票池前三根5分钟K线采集</h2><ul>"
        f"<li>交易日：{html.escape(report['trade_date'])}</li><li>信号日：{html.escape(report['signal_date'])}</li>"
        f"<li>状态：{html.escape(report['overall_status'])}</li><li>股票池：{report['pool_count']}只</li>"
        f"<li>完整：{report['complete_stock_count']}只</li><li>FAIL：{report['failed_stock_count']}只</li>"
        f"<li>保存K线：{report['saved_bar_count']}根</li><li>分析股票：{report['analysis_count']}只</li>"
        f"<li>策略状态：{html.escape(report['strategy_status'])}；候选：{report['strategy_candidate_count']}只</li>"
        f"<li>数据质量：{html.escape(report['data_quality_status'])}</li>"
        f"<li>市场采集：{html.escape(report['market_collection_status'])}</li></ul>"
        + ("<h3>数据质量失败明细</h3><ul>" + "".join("<li>" + html.escape(f"{item.get('type')}｜{item.get('status')}｜{item.get('missing_sources', item.get('missing_files', []))}") + "</li>" for item in failure_types) + "</ul>" if failure_types else "")
        + "<p>完整K线、分析特征和失败代码CSV见附件。</p></body></html>")
    attachments = [
        ("opening_bars.csv",(root/"opening_bars.csv").read_bytes(),"csv"),
        ("failed_codes.csv",(root/"failed_codes.csv").read_bytes(),"csv"),
    ]
    if analysis_csv is not None:
        attachments.append(("opening_0945_analysis.csv",analysis_csv.read_bytes(),"csv"))
    draft = {"subject": f"A股09:45股票池前三根5分钟K线｜{report['trade_date']}｜{report['overall_status']}",
        "plain_text": plain, "html_text": body, "attachments": attachments}
    return report, save_email_draft(draft, root)
