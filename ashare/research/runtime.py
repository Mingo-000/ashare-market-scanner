"""Shared run preparation for isolated research experiments."""
from __future__ import annotations
from typing import Any, Mapping, Sequence
from ashare.research.datasets.manifest import build_dataset_manifest
from ashare.research.diagnostics.data_quality import inspect_daily_records
from ashare.research.diagnostics.readiness import assess_readiness

def prepare_dataset(*, dataset_id: str, board_records: Mapping[str,Sequence[Mapping[str,Any]]], source_versions: Mapping[str,str], start_date: str, end_date: str, data_families: Sequence[str] = ("daily_bars",), point_in_time_policy: str = "signal-date-only") -> dict[str,Any]:
    if not board_records: raise ValueError("at least one board dataset is required")
    if not start_date or not end_date or start_date > end_date: raise ValueError("valid ordered dataset dates are required")
    diagnostics=[]; coverage={}
    for board,records in sorted(board_records.items()):
        report=inspect_daily_records(records)
        diagnostics.append({"board":board,**report})
        coverage[board]={"record_count":report["record_count"],"stock_count":report["stock_count"],"date_min":report["date_min"],"date_max":report["date_max"]}
    readiness=assess_readiness(diagnostics,required_boards=sorted(board_records),minimum_records=1)
    manifest=build_dataset_manifest(dataset_id=dataset_id,source_versions=source_versions,boards=sorted(board_records),start_date=start_date,end_date=end_date,data_families=data_families,point_in_time_policy=point_in_time_policy,coverage=coverage)
    return {"manifest":manifest,"manifest_sha256":manifest.sha256(),"diagnostics":diagnostics,"readiness":readiness}
