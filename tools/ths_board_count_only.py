#!/usr/bin/env python3
"""Count-only diagnostic for Tonghuashun industry and concept boards via AKShare.
This script MUST NOT request historical bars, constituents, or capital-flow data.
"""
import json
from datetime import datetime, timezone, timedelta

import akshare as ak

BJ = timezone(timedelta(hours=8))

def inspect(label, fn):
    df = fn()
    if df is None:
        raise RuntimeError(f"{label}: API returned None")
    columns = list(df.columns)
    name_col = next((c for c in ("name", "板块名称", "名称", "行业名称", "概念名称") if c in columns), None)
    code_col = next((c for c in ("code", "板块代码", "代码", "指数代码") if c in columns), None)
    if name_col is None:
        raise RuntimeError(f"{label}: cannot identify name column; columns={columns}")
    rows = []
    for _, row in df.iterrows():
        name = str(row[name_col]).strip()
        code = str(row[code_col]).strip() if code_col else ""
        if name and name.lower() != "nan":
            rows.append({"name": name, "code": "" if code.lower() == "nan" else code})
    unique = {}
    for row in rows:
        unique[(row["code"] or row["name"])] = row
    return {
        "raw_rows": len(df),
        "valid_rows": len(rows),
        "unique_count": len(unique),
        "name_column": str(name_col),
        "code_column": str(code_col) if code_col else None,
        "boards": list(unique.values()),
    }

def main():
    result = {
        "checked_at_beijing": datetime.now(BJ).isoformat(),
        "source": "AKShare / Tonghuashun",
        "mode": "COUNT_ONLY_NO_COLLECTION",
        "industry": inspect("industry", ak.stock_board_industry_name_ths),
        "concept": inspect("concept", ak.stock_board_concept_name_ths),
    }
    result["total_unique_boards"] = result["industry"]["unique_count"] + result["concept"]["unique_count"]
    print("THS_BOARD_COUNT_RESULT=" + json.dumps(result, ensure_ascii=False), flush=True)

if __name__ == "__main__":
    main()
