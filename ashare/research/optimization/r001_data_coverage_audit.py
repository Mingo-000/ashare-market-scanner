"""Read-only inventory of canonical daily-bar and universe coverage for R001."""
from __future__ import annotations
import csv, json, os
from collections import defaultdict
from pathlib import Path
import pandas as pd

ROOT = Path(os.environ["ASHARE_DATA_ROOT"]).resolve()
BOARDS = ("main_sh", "main_sz", "chinext", "star")

def audit_board(board):
    folder = ROOT / "boards" / board / "daily"
    files = sorted(folder.glob("*.csv")) if folder.is_dir() else []
    code_dates = defaultdict(set)
    file_ranges = []
    total_rows = 0
    duplicate_rows = 0
    schemas = defaultdict(int)
    for path in files:
        try:
            frame = pd.read_csv(path, usecols=lambda c: c in {"date", "code"}, dtype={"code": str}, encoding="utf-8-sig")
        except Exception as exc:
            file_ranges.append({"file": path.name, "error": f"{type(exc).__name__}: {exc}"})
            continue
        schemas[",".join(sorted(frame.columns))] += 1
        if not {"date", "code"}.issubset(frame.columns):
            file_ranges.append({"file": path.name, "error": "missing date/code"})
            continue
        frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
        frame["code"] = frame["code"].astype(str).str.strip()
        frame = frame.dropna(subset=["date"])
        frame = frame[frame["code"].ne("")]
        total_rows += len(frame)
        duplicate_rows += int(frame.duplicated(["code", "date"]).sum())
        if not frame.empty:
            file_ranges.append({"file": path.name, "rows": len(frame),
                                "min_date": str(frame["date"].min().date()),
                                "max_date": str(frame["date"].max().date()),
                                "codes": int(frame["code"].nunique())})
            for code, dates in frame.groupby("code")["date"]:
                code_dates[code].update(dates.dt.strftime("%Y-%m-%d").tolist())
    ranges = []
    for code, dates in code_dates.items():
        ordered = sorted(dates)
        ranges.append((code, ordered[0], ordered[-1], len(ordered)))
    ranges.sort(key=lambda x: (x[1], x[0]))
    universe_path = ROOT / "boards" / board / "universe.csv"
    universe = {"exists": universe_path.is_file()}
    if universe_path.is_file():
        with universe_path.open("r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            fields = reader.fieldnames or []
            sample = []
            count = 0
            for row in reader:
                count += 1
                if len(sample) < 5:
                    sample.append(row)
        universe.update({"rows": count, "columns": fields, "sample_rows": sample})
    else:
        universe.update({"rows": 0, "columns": [], "sample_rows": []})
    per_stock_counts = sorted((x[3] for x in ranges))
    def quantile(p):
        if not per_stock_counts: return None
        return per_stock_counts[min(len(per_stock_counts)-1, int((len(per_stock_counts)-1)*p))]
    return {
        "board": board, "daily_folder_exists": folder.is_dir(), "csv_file_count": len(files),
        "valid_rows": total_rows, "duplicate_code_date_rows_within_files": duplicate_rows,
        "distinct_codes": len(ranges),
        "global_min_date": min((x[1] for x in ranges), default=None),
        "global_max_date": max((x[2] for x in ranges), default=None),
        "per_stock_session_count_quantiles": {str(p): quantile(p) for p in (0,.1,.25,.5,.75,.9,1)},
        "stocks_with_at_least_500_sessions": sum(x[3] >= 500 for x in ranges),
        "stocks_with_at_least_1000_sessions": sum(x[3] >= 1000 for x in ranges),
        "shortest_histories": [{"code":c,"start":s,"end":e,"sessions":n} for c,s,e,n in sorted(ranges,key=lambda x:(x[3],x[0]))[:15]],
        "longest_histories": [{"code":c,"start":s,"end":e,"sessions":n} for c,s,e,n in sorted(ranges,key=lambda x:(-x[3],x[0]))[:10]],
        "universe": universe,
        "file_schema_counts": dict(schemas),
        "file_ranges_sample": file_ranges[:12],
    }

report = {
    "data_root": str(ROOT),
    "read_only": True,
    "board_reports": [audit_board(board) for board in BOARDS],
    "interpretation_limits": [
        "Static universe.csv is not proof of point-in-time historical membership.",
        "Daily-bar history length does not establish survivorship-bias-free coverage.",
        "File names and rows are inventoried; no source data is modified."
    ]
}
print("R001_DATA_COVERAGE_AUDIT=" + json.dumps(report, ensure_ascii=False))
