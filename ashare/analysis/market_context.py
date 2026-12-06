"""Market-wide industry/concept breadth and stock membership context.

Reads the exact 09:26/14:40/15:30 Sina snapshot plus the latest completed
weekly membership snapshot. It never changes strategy eligibility or weights.
"""
from __future__ import annotations

from pathlib import Path
import json
import math

import pandas as pd

from ashare.storage.paths import data_root

VERSIONS = ("0926", "1440", "1530")
SECTOR_KEY = ["sector_type", "sector_code"]


def _number(value):
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (TypeError, ValueError):
        return None


def _stock_code(value):
    raw = str(value or "").strip().split(".")[-1]
    return raw.zfill(6) if raw.isdigit() else ""


def _read(path: Path) -> pd.DataFrame:
    if not path.is_file():
        raise FileNotFoundError(str(path))
    return pd.read_csv(path, dtype={"sector_code": str, "stock_code": str}, encoding="utf-8-sig")


def _latest_sina_membership(base: Path):
    root = base / "members" / "snapshots"
    if not root.is_dir():
        return None, None, {}
    candidates = [
        path for path in root.iterdir()
        if path.is_dir() and (path / "manifest.json").is_file()
        and (path / "sector_master.csv").is_file()
        and (path / "members.csv").is_file()
    ]
    if not candidates:
        return None, None, {}
    selected = sorted(candidates, key=lambda path: path.name)[-1]
    manifest = json.loads((selected / "manifest.json").read_text(encoding="utf-8"))
    return selected / "sector_master.csv", selected / "members.csv", manifest


def _sector_summary(frame: pd.DataFrame) -> dict:
    if frame.empty:
        return {
            "sector_count": 0, "average_change_pct": None,
            "positive_change_ratio": None, "top_gainers": [],
        }
    change = pd.to_numeric(frame.get("change_pct"), errors="coerce")
    valid_change = change.dropna()

    def top_rows(column):
        if column not in frame.columns:
            return []
        selected = frame.assign(_rank=pd.to_numeric(frame[column], errors="coerce"))
        selected = selected.dropna(subset=["_rank"]).sort_values("_rank", ascending=False).head(5)
        return [
            {
                "sector_name": str(row.get("sector_name", "")),
                "sector_code": str(row.get("sector_code", "")),
                "value": _number(row.get("_rank")),
            }
            for row in selected.to_dict("records")
        ]

    return {
        "sector_count": int(valid_change.count()),
        "average_change_pct": _number(valid_change.mean()) if not valid_change.empty else None,
        "positive_change_ratio": _number((valid_change > 0).mean()) if not valid_change.empty else None,
        "average_volume_change_pct": _number(pd.to_numeric(frame.get("volume_change_pct"), errors="coerce").mean())
        if "volume_change_pct" in frame.columns and pd.to_numeric(frame["volume_change_pct"], errors="coerce").notna().any() else None,
        "volume_increase_ratio": _number((pd.to_numeric(frame["volume_change_pct"], errors="coerce") > 0).mean())
        if "volume_change_pct" in frame.columns and pd.to_numeric(frame["volume_change_pct"], errors="coerce").notna().any() else None,
        "top_gainers": top_rows("change_pct"),
    }


def analyze_market_context(
    trade_date: str,
    snapshot_version: str,
    context_root: Path | None = None,
) -> dict:
    if snapshot_version not in VERSIONS:
        raise ValueError(f"snapshot_version must be one of {VERSIONS}")
    base = Path(context_root) if context_root is not None else (
        data_root() / "market_context" / "sina_sectors"
    )
    master_path, members_path, membership_manifest = _latest_sina_membership(base)
    # Legacy THS files are read-only fallback for old historical replay folders.
    if master_path is None:
        legacy_master = base / f"sector_master_snapshot_{trade_date}.csv"
        legacy_members = base / "members" / f"current_{trade_date}.csv"
        master_path = legacy_master if legacy_master.is_file() else (
            base / f"sector_master_snapshot_{trade_date}_{snapshot_version}.csv"
        )
        members_path = legacy_members if legacy_members.is_file() else (
            base / "members" / f"current_{trade_date}_{snapshot_version}.csv"
        )

    daily_path = base / "daily" / f"{trade_date}_{snapshot_version}.csv"
    files = {"sector_master": master_path, "sector_daily": daily_path, "members": members_path}
    missing = [str(path) for path in files.values() if path is None or not path.is_file()]
    if missing:
        return {
            "trade_date": trade_date, "snapshot_version": snapshot_version,
            "status": "MISSING", "missing_files": missing,
            "summary": {"status": "MISSING", "snapshot_version": snapshot_version},
            "stock_context": {},
        }

    master, daily, members = _read(master_path), _read(daily_path), _read(members_path)
    master = master.drop_duplicates(SECTOR_KEY, keep="last")
    daily_columns = [column for column in (
        "sector_type", "sector_code", "change_pct", "turnover_rate",
        "volume", "amount", "open", "close", "high", "low",
        "average_price", "company_count",
    ) if column in daily.columns]
    sectors = master[[column for column in (
        "sector_type", "sector_code", "sector_name"
    ) if column in master.columns]].copy()
    if daily_columns:
        sectors = sectors.merge(
            daily[daily_columns].drop_duplicates(SECTOR_KEY, keep="last"),
            on=SECTOR_KEY, how="left",
        )
    previous_files = sorted(
        path for path in (base / "daily").glob(f"*_{snapshot_version}.csv")
        if len(path.stem) >= 13 and path.stem[:10] < trade_date
    )
    if previous_files and "volume" in daily.columns:
        previous = _read(previous_files[-1])
        if "volume" in previous.columns:
            previous = previous[SECTOR_KEY + ["volume"]].drop_duplicates(SECTOR_KEY, keep="last")
            previous = previous.rename(columns={"volume": "previous_volume"})
            sectors = sectors.merge(previous, on=SECTOR_KEY, how="left")
            current_volume = pd.to_numeric(sectors.get("volume"), errors="coerce")
            previous_volume = pd.to_numeric(sectors.get("previous_volume"), errors="coerce")
            sectors["volume_change_pct"] = (
                (current_volume / previous_volume - 1.0) * 100.0
            ).where(previous_volume > 0)

    if "member_count_actual" in master.columns:
        counts = master[SECTOR_KEY + ["member_count_actual"]].rename(
            columns={"member_count_actual": "member_count"}
        )
        sectors = sectors.merge(counts, on=SECTOR_KEY, how="left")
    elif not members.empty and all(column in members.columns for column in SECTOR_KEY):
        counts = members.groupby(SECTOR_KEY)["stock_code"].count().rename("member_count").reset_index()
        sectors = sectors.merge(counts, on=SECTOR_KEY, how="left")
    else:
        sectors["member_count"] = 0

    for column in ("change_pct", "member_count"):
        if column in sectors.columns:
            sectors[column] = pd.to_numeric(sectors[column], errors="coerce")
    industry = sectors[sectors.get("sector_type", pd.Series(dtype=str)).eq("industry")]
    concept = sectors[sectors.get("sector_type", pd.Series(dtype=str)).eq("concept")]
    if "index_available" in master.columns:
        index_mask = master["index_available"].astype(str).str.strip().str.lower().isin(["true", "1", "yes"])
        expected_index_sectors = int(index_mask.sum())
        if expected_index_sectors == 0:
            expected_index_sectors = len(master)
    else:
        expected_index_sectors = len(master)
    expected_sectors = max(len(master), 1)
    daily_coverage = len(daily.drop_duplicates(SECTOR_KEY)) / max(expected_index_sectors, 1)
    if "membership_status" in master.columns:
        covered = master["membership_status"].isin(["COMPLETE", "EMPTY_VALID"]).sum()
        membership_coverage = covered / expected_sectors
    else:
        membership_coverage = (
            len(members.drop_duplicates(SECTOR_KEY)) / expected_sectors
            if all(column in members.columns for column in SECTOR_KEY) else 0.0
        )
    context_status = (
        "PASS" if not master.empty and daily_coverage >= 1.0
        and membership_coverage >= 1.0 else "PARTIAL"
    )
    summary = {
        "status": context_status, "snapshot_version": snapshot_version,
        "sector_count": int(len(sectors)),
        "index_available_sector_count": int(expected_index_sectors),
        "membership_only_sector_count": int(max(len(master) - expected_index_sectors, 0)),
        "sector_daily_coverage": _number(daily_coverage),
        "membership_sector_coverage": _number(membership_coverage),
        "membership_snapshot_id": membership_manifest.get("snapshot_id"),
        "industry": _sector_summary(industry), "concept": _sector_summary(concept),
        "member_snapshot_rows": int(len(members)),
        "unique_member_stocks": int(members["stock_code"].dropna().map(_stock_code).replace("", pd.NA).nunique())
        if "stock_code" in members.columns else 0,
    }

    sector_index = {}
    for row in sectors.to_dict("records"):
        sector_index[(str(row.get("sector_type", "")), str(row.get("sector_code", "")))] = {
            "sector_type": str(row.get("sector_type", "")),
            "sector_code": str(row.get("sector_code", "")),
            "sector_name": str(row.get("sector_name", "")),
            "change_pct": _number(row.get("change_pct")),
            "volume_change_pct": _number(row.get("volume_change_pct")),
            "member_count": _number(row.get("member_count")),
        }
    stock_context = {}
    if not members.empty and all(column in members.columns for column in (
        "stock_code", "sector_type", "sector_code"
    )):
        for row in members.to_dict("records"):
            code = _stock_code(row.get("stock_code"))
            if not code:
                continue
            key = (str(row.get("sector_type", "")), str(row.get("sector_code", "")))
            sector = sector_index.get(key)
            if sector is not None:
                stock_context.setdefault(code, []).append(sector)

    for code, related in stock_context.items():
        item = {}
        for sector_type, prefix in (("industry", "industry"), ("concept", "concept")):
            group = [sector for sector in related if sector["sector_type"] == sector_type]
            changes = [sector["change_pct"] for sector in group if sector["change_pct"] is not None]
            volume_changes = [sector["volume_change_pct"] for sector in group if sector["volume_change_pct"] is not None]
            item[f"{prefix}_names"] = [sector["sector_name"] for sector in group]
            item[f"{prefix}_avg_change_pct"] = _number(sum(changes) / len(changes)) if changes else None
            item[f"{prefix}_avg_volume_change_pct"] = _number(sum(volume_changes) / len(volume_changes)) if volume_changes else None
            item[f"{prefix}_positive_change_ratio"] = (
                _number(sum(value > 0 for value in changes) / len(changes)) if changes else None
            )
        item["sectors"] = related
        stock_context[code] = item

    return {
        "trade_date": trade_date, "snapshot_version": snapshot_version,
        "status": summary["status"], "missing_files": [],
        "files": {key: str(path) for key, path in files.items()},
        "summary": summary, "stock_context": stock_context,
    }


def attach_stock_context(record: dict, analysis: dict) -> dict:
    code = _stock_code(record.get("code") or record.get("full_code"))
    context = analysis.get("stock_context", {}).get(code, {})
    record.update({
        "market_context_status": analysis.get("status", "MISSING"),
        "market_context_snapshot_version": analysis.get("snapshot_version", ""),
        "market_context_industry_names": "、".join(context.get("industry_names", [])),
        "market_context_concept_names": "、".join(context.get("concept_names", [])),
        "market_context_industry_avg_change_pct": context.get("industry_avg_change_pct"),
        "market_context_concept_avg_change_pct": context.get("concept_avg_change_pct"),
        "market_context_industry_avg_volume_change_pct": context.get("industry_avg_volume_change_pct"),
        "market_context_concept_avg_volume_change_pct": context.get("concept_avg_volume_change_pct"),
        "market_context_industry_positive_change_ratio": context.get("industry_positive_change_ratio"),
        "market_context_concept_positive_change_ratio": context.get("concept_positive_change_ratio"),
        "market_context_sector_details": context.get("sectors", []),
    })
    return record
