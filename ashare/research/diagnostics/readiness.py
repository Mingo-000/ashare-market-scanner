"""Research task readiness decisions; diagnostics never repair source data."""
from __future__ import annotations
from typing import Any, Mapping, Sequence

def assess_readiness(diagnostics: Sequence[Mapping[str, Any]], *, required_boards: Sequence[str], minimum_records: int = 1) -> dict[str, Any]:
    findings = []; by_board = {str(item.get("board", "")): item for item in diagnostics}
    for board in required_boards:
        item = by_board.get(board)
        if item is None:
            findings.append({"severity": "CRITICAL", "board": board, "reason": "missing_board_diagnostic"}); continue
        if int(item.get("record_count", 0)) < minimum_records: findings.append({"severity": "CRITICAL", "board": board, "reason": "insufficient_records"})
        for key in ("invalid_date_rows", "blank_code_or_date_rows", "duplicate_code_date_rows", "invalid_ohlc_rows"):
            if int(item.get(key, 0)) > 0: findings.append({"severity": "CRITICAL", "board": board, "reason": key, "count": int(item[key])})
        if item.get("missing_required_fields"): findings.append({"severity": "CRITICAL", "board": board, "reason": "missing_required_fields", "fields": list(item["missing_required_fields"])})
        bad = {key: value for key, value in item.get("invalid_numeric_counts", {}).items() if int(value) > 0}
        if bad: findings.append({"severity": "CRITICAL", "board": board, "reason": "invalid_numeric_values", "counts": bad})
    critical = sum(row["severity"] == "CRITICAL" for row in findings)
    return {"status": "BLOCKED" if critical else ("READY_WITH_WARNINGS" if findings else "READY"), "required_boards": list(required_boards), "critical_findings": critical, "findings": findings, "source_mutated": False}
