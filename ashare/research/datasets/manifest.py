"""Immutable descriptors for existing research data; never copies source data."""
from __future__ import annotations
import hashlib, json
from dataclasses import asdict, dataclass, field
from typing import Any, Mapping, Sequence

@dataclass(frozen=True)
class DatasetManifest:
    dataset_id: str
    schema_version: int
    source_versions: Mapping[str, str]
    boards: tuple[str, ...]
    start_date: str
    end_date: str
    data_families: tuple[str, ...]
    point_in_time_policy: str
    coverage: Mapping[str, Any] = field(default_factory=dict)
    exclusions: tuple[str, ...] = ()
    created_at: str = ""
    def __post_init__(self):
        if not self.dataset_id.strip(): raise ValueError("dataset_id is required")
        if self.schema_version != 1: raise ValueError("Unsupported dataset manifest schema")
        if not self.boards or not self.data_families: raise ValueError("boards and data_families are required")
        if self.start_date and self.end_date and self.start_date > self.end_date: raise ValueError("Invalid date range")
        if not self.point_in_time_policy.strip(): raise ValueError("point_in_time_policy is required")
    def payload(self) -> dict[str, Any]:
        result = asdict(self)
        for key in ("boards", "data_families", "exclusions"): result[key] = list(result[key])
        return result
    def sha256(self) -> str:
        raw = json.dumps(self.payload(), sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str).encode()
        return hashlib.sha256(raw).hexdigest()

def build_dataset_manifest(*, dataset_id: str, source_versions: Mapping[str, str], boards: Sequence[str], start_date: str, end_date: str, data_families: Sequence[str], point_in_time_policy: str, coverage: Mapping[str, Any] | None = None, exclusions: Sequence[str] = (), created_at: str = "") -> DatasetManifest:
    return DatasetManifest(dataset_id, 1, dict(source_versions), tuple(boards), start_date, end_date, tuple(data_families), point_in_time_policy, dict(coverage or {}), tuple(exclusions), created_at)
