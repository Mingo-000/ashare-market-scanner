"""Market-wide industry/concept breadth and stock membership context.

Reads the exact 09:26/10:30/10:45/14:40/15:30 Sina snapshot plus the latest completed
weekly membership snapshot. It never changes strategy eligibility or weights.
"""
from __future__ import annotations

from pathlib import Path
import math

import pandas as pd

from ashare.analysis.data_access.market_snapshots import resolve_market_context_files, read_market_context_csv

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
    if not snapshot_version or not str(snapshot_version).replace("_", "").replace("-", "").isalnum():
        raise ValueError("snapshot_version must be a non-empty collection identifier")
    resolved = resolve_market_context_files(
        trade_date, snapshot_version, context_root=context_root
    )
    master_path = resolved["sector_master"]
    members_path = resolved["members"]
    daily_path = resolved["sector_daily"]
    membership_manifest = resolved["membership_manifest"]
    files = {"sector_master": master_path, "sector_daily": daily_path, "members": members_path}
    missing = [
        f"{key}:{path if path is not None else 'NOT_FOUND'}"
        for key, path in files.items()
        if path is None or not path.is_file()
    ]
    master = (
        read_market_context_csv(master_path)
        if master_path is not None and master_path.is_file()
        else pd.DataFrame(columns=SECTOR_KEY + ["sector_name", "index_available", "membership_status", "member_count_actual"])
    )
    daily = (
        read_market_context_csv(daily_path)
        if daily_path is not None and daily_path.is_file()
        else pd.DataFrame(columns=SECTOR_KEY + [
            "change_pct", "turnover_rate", "volume", "amount", "open", "close",
            "high", "low", "average_price", "company_count",
        ])
    )
    members = (
        read_market_context_csv(members_path)
        if members_path is not None and members_path.is_file()
        else pd.DataFrame(columns=["stock_code", "sector_type", "sector_code"])
    )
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
    if resolved["previous_sector_daily"] is not None and "volume" in daily.columns:
        previous = read_market_context_csv(resolved["previous_sector_daily"])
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
    expected_sectors = len(master)
    daily_coverage = (
        len(daily.drop_duplicates(SECTOR_KEY)) / expected_index_sectors
        if expected_index_sectors else None
    )
    membership_count_discrepancy_count = 0
    if "membership_status" in master.columns:
        membership_status = master["membership_status"].fillna("").astype(str)
        # Count discrepancies are still complete when the source's full
        # membership snapshot committed successfully after paginated retrieval.
        complete_statuses = {"COMPLETE", "EMPTY_VALID", "COMPLETE_COUNT_DISCREPANCY"}
        covered = membership_status.isin(complete_statuses).sum()
        membership_count_discrepancy_count = int(
            membership_status.eq("COMPLETE_COUNT_DISCREPANCY").sum()
        )
        membership_coverage = covered / expected_sectors if expected_sectors else None
    else:
        membership_coverage = (
            len(members.drop_duplicates(SECTOR_KEY)) / expected_sectors
            if expected_sectors and all(column in members.columns for column in SECTOR_KEY) else None
        )
    if members_path is None or not members_path.is_file():
        membership_coverage = 0.0 if expected_sectors else None
    if daily_path is None or not daily_path.is_file():
        daily_coverage = 0.0 if expected_index_sectors else None
    membership_snapshot_status = str(membership_manifest.get("status", "")).upper()
    context_status = (
        "MISSING" if master.empty else
        "PASS" if not missing and daily_coverage is not None and daily_coverage >= 1.0
        and membership_coverage is not None and membership_coverage >= 1.0
        and membership_snapshot_status == "PASS" else "PARTIAL"
    )
    sector_daily_breakdown = {}
    for sector_type in ("industry", "concept"):
        expected_rows = master[master["sector_type"].astype(str).eq(sector_type)] if "sector_type" in master.columns else master
        if "index_available" in expected_rows.columns:
            available = expected_rows["index_available"].astype(str).str.strip().str.lower().isin(["true", "1", "yes"])
            expected_rows = expected_rows[available]
        actual_rows = daily[daily["sector_type"].astype(str).eq(sector_type)] if "sector_type" in daily.columns else daily.iloc[0:0]
        expected_count = int(len(expected_rows.drop_duplicates(SECTOR_KEY)))
        actual_count = int(len(actual_rows.drop_duplicates(SECTOR_KEY)))
        sector_daily_breakdown[sector_type] = {
            "expected_sector_count": expected_count,
            "collected_sector_count": actual_count,
            "coverage_ratio": actual_count / expected_count if expected_count else None,
        }

    summary = {
        "status": context_status, "snapshot_version": snapshot_version,
        "industry_expected_sector_count": sector_daily_breakdown["industry"]["expected_sector_count"],
        "industry_collected_sector_count": sector_daily_breakdown["industry"]["collected_sector_count"],
        "industry_sector_daily_coverage": _number(sector_daily_breakdown["industry"]["coverage_ratio"]),
        "concept_expected_sector_count": sector_daily_breakdown["concept"]["expected_sector_count"],
        "concept_collected_sector_count": sector_daily_breakdown["concept"]["collected_sector_count"],
        "concept_sector_daily_coverage": _number(sector_daily_breakdown["concept"]["coverage_ratio"]),
        "sector_count": int(len(sectors)),
        "index_available_sector_count": int(expected_index_sectors),
        "membership_only_sector_count": int(max(len(master) - expected_index_sectors, 0)),
        "sector_daily_coverage": _number(daily_coverage),
        "membership_sector_coverage": _number(membership_coverage),
        "membership_count_discrepancy_sector_count": membership_count_discrepancy_count,
        "membership_snapshot_status": membership_snapshot_status,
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
        "status": summary["status"], "missing_files": missing,
        "files": {key: str(path) if path is not None else None for key, path in files.items()},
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
