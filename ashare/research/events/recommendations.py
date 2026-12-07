"""Immutable point-in-time recommendation event contract (Research-owned).

This API accepts an already-produced recommendation payload. It does not call
or alter the production Strategy layer. Persistence is append-only.
"""
from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping
from zoneinfo import ZoneInfo

from ashare.storage.paths import research_root

BEIJING = ZoneInfo("Asia/Shanghai")
REQUIRED = ("code", "board", "signal_date", "recommendation_type")
LINEAGE_EXPECTED = ("code_sha", "dataset_manifest_id", "analysis_contract_version", "source_run_id")
CONTEXT_EXPECTED = ("market_regime", "board_context", "industry_membership", "concept_membership")


def _canonical(value: Mapping[str, Any]) -> bytes:
    return json.dumps(dict(value), sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), default=str).encode("utf-8")


def _finite_or_none(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None

def _positive_or_none(value: Any) -> float | None:
    number = _finite_or_none(value)
    return number if number is not None and number > 0 else None


def build_recommendation_snapshot(
    recommendation: Mapping[str, Any], *,
    strategy: Mapping[str, Any], parameters: Mapping[str, Any],
    score_profile: Mapping[str, Any] | None = None,
    context: Mapping[str, Any] | None = None,
    lineage: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a stable event snapshot; missing historical facts stay explicitly missing."""
    source = dict(recommendation)
    missing = [key for key in REQUIRED if source.get(key) in (None, "")]
    if missing:
        raise ValueError(f"recommendation snapshot missing required fields: {missing}")
    strategy_payload = dict(strategy)
    parameter_payload = dict(parameters)
    score_payload = dict(score_profile or {})
    strategy_hash = hashlib.sha256(_canonical(strategy_payload)).hexdigest()
    parameter_hash = hashlib.sha256(_canonical(parameter_payload)).hexdigest()
    score_hash = hashlib.sha256(_canonical(score_payload)).hexdigest()
    track = str(source.get("track", "FORMAL")).upper()
    if track not in {"FORMAL", "CANDIDATE", "SHADOW"}:
        raise ValueError("track must be FORMAL, CANDIDATE or SHADOW")
    signal_timestamp = str(source.get("signal_timestamp") or "")
    explicit_occurrence_id = str(source.get("event_occurrence_id") or "")
    occurrence_id = explicit_occurrence_id or signal_timestamp or f"{source['signal_date']}:DATE_LEVEL"
    identity_quality = (
        "EXACT_SIGNAL_TIMESTAMP" if signal_timestamp else
        "EXPLICIT_OCCURRENCE_ID" if explicit_occurrence_id else "DATE_LEVEL_ONLY"
    )
    strategy_id = str(strategy_payload.get("strategy_id") or strategy_payload.get("id") or "UNKNOWN")
    strategy_version = str(strategy_payload.get("version") or "UNKNOWN")
    decision_date = str(source.get("decision_date") or source.get("trade_date") or source["signal_date"])
    identity = {
        "code": str(source["code"]), "board": str(source["board"]),
        "signal_date": str(source["signal_date"]), "decision_date": decision_date,
        "signal_timestamp": signal_timestamp, "event_occurrence_id": occurrence_id,
        "recommendation_type": str(source["recommendation_type"]),
        "strategy_id": strategy_id, "strategy_version": strategy_version,
        "track": track, "parameter_sha256": parameter_hash,
        "score_profile_sha256": score_hash,
    }
    event_id = hashlib.sha256(_canonical(identity)).hexdigest()
    opportunity_series_id = hashlib.sha256(_canonical({
        "code": str(source["code"]), "board": str(source["board"]),
        "strategy_id": strategy_id, "track": track,
    })).hexdigest()
    created = datetime.now(timezone.utc).astimezone(BEIJING).isoformat(timespec="seconds")
    snapshot = {
        "schema_version": 1, "event_id": event_id, **identity,
        "name": source.get("name"),
        "decision_date": decision_date,
        "decision_timestamp": source.get("decision_timestamp"),
        "event_occurrence_id": occurrence_id,
        "event_identity_quality": identity_quality,
        "opportunity_series_id": opportunity_series_id,
        "opportunity_grouping_policy": "STOCK_STRATEGY_EPISODE_GAP_V1_PENDING_PHASE_4",
        "decision_price": _positive_or_none(source.get("decision_price")),
        "decision_price_status": "AVAILABLE" if _positive_or_none(source.get("decision_price")) is not None else "MISSING",
        "decision_price_definition": source.get("decision_price_definition"),
        "decision_price_source": source.get("decision_price_source"),
        "decision_price_timestamp": source.get("decision_price_timestamp"),
        "assumed_entry_price": _positive_or_none(source.get("assumed_entry_price")),
        "hard_filter_result": source.get("hard_filter_result"),
        "triggered_conditions": list(source.get("triggered_conditions") or []),
        "rejected_conditions": list(source.get("rejected_conditions") or []),
        "score_components": dict(source.get("score_components") or {}),
        "score": _finite_or_none(source.get("score")),
        "rank": source.get("rank"), "top_n": source.get("top_n"),
        "strategy": strategy_payload, "strategy_sha256": strategy_hash, "track": track,
        "parameters": parameter_payload, "parameter_sha256": parameter_hash,
        "reported_parameter_sha256": strategy_payload.get("parameter_sha256"),
        "parameter_hash_consistency": (
            "NOT_REPORTED" if not strategy_payload.get("parameter_sha256") else
            "MATCH" if strategy_payload.get("parameter_sha256") == parameter_hash else "MISMATCH"
        ),
        "score_profile": score_payload, "score_profile_sha256": score_hash,
        "context": dict(context or {}), "lineage": dict(lineage or {}),
        "context_missing_fields": [key for key in CONTEXT_EXPECTED if key not in (context or {})],
        "lineage_missing_fields": [key for key in LINEAGE_EXPECTED if key not in (lineage or {})],
        "score_profile_status": "AVAILABLE" if score_payload else "MISSING",
        "data_readiness": source.get("data_readiness", "UNKNOWN"),
        "snapshot_kind": source.get("snapshot_kind", "FORMAL_CAPTURE"),
        "historical_reconstruction": bool(source.get("historical_reconstruction", False)),
        "created_at_beijing": created,
    }
    snapshot["snapshot_sha256"] = hashlib.sha256(_canonical(snapshot)).hexdigest()
    return snapshot


def _validate_snapshot_integrity(snapshot: Mapping[str, Any]) -> None:
    identity_fields = [
        "code", "board", "signal_date", "signal_timestamp", "recommendation_type",
        "strategy_id", "strategy_version", "track", "parameter_sha256",
        "score_profile_sha256",
    ]
    # Preserve integrity verification for pre-extension snapshots while including
    # the richer decision/occurrence identity fields in newly built snapshots.
    for key in ("decision_date", "event_occurrence_id"):
        if key in snapshot:
            identity_fields.append(key)
    identity = {key: snapshot.get(key) for key in identity_fields}
    expected_event_id = hashlib.sha256(_canonical(identity)).hexdigest()
    if snapshot.get("event_id") != expected_event_id:
        raise ValueError("snapshot event_id does not match its identity fields")
    unsigned = dict(snapshot)
    supplied_hash = unsigned.pop("snapshot_sha256", None)
    expected_hash = hashlib.sha256(_canonical(unsigned)).hexdigest()
    if supplied_hash != expected_hash:
        raise ValueError("snapshot_sha256 does not match snapshot content")


def append_recommendation_snapshot(snapshot: Mapping[str, Any], *, store_id: str = "recommendation_events") -> Path:
    """Persist one integrity-checked immutable event JSON file; duplicate IDs are rejected."""
    _validate_snapshot_integrity(snapshot)
    root = research_root(store_id) / "events"
    root.mkdir(parents=True, exist_ok=True)
    event_id = str(snapshot.get("event_id") or "")
    if not event_id or any(ch not in "0123456789abcdef" for ch in event_id.lower()):
        raise ValueError("event_id must be a hexadecimal digest")
    target = root / f"{event_id}.json"
    payload = json.dumps(dict(snapshot), ensure_ascii=False, sort_keys=True, indent=2, default=str)
    # Exclusive creation makes duplicate writes fail closed, including concurrent writers.
    with target.open("x", encoding="utf-8") as stream:
        stream.write(payload + "\n")
        stream.flush()
    return target


def load_recommendation_snapshots(path: str | Path) -> list[dict[str, Any]]:
    """Read snapshots only; never repairs or rewrites the source."""
    source = Path(path)
    if source.is_dir():
        return [json.loads(item.read_text(encoding="utf-8")) for item in sorted(source.glob("*.json"))]
    rows = []
    with source.open("r", encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(f"invalid snapshot JSON at line {line_number}") from exc
    return rows


def snapshot_from_strategy_result(
    result: Mapping[str, Any], *, board: str,
    recommendation_type: str, parameters: Mapping[str, Any],
    score_profile: Mapping[str, Any] | None = None,
    context: Mapping[str, Any] | None = None,
    lineage: Mapping[str, Any] | None = None,
    track: str = "FORMAL",
    signal_timestamp: str | None = None,
    decision_price: float | None = None,
    decision_price_definition: str | None = None,
    decision_price_source: str | None = None,
    rank: int | None = None,
    top_n: int | None = None,
    decision_timestamp: str | None = None,
    event_occurrence_id: str | None = None,
) -> dict[str, Any]:
    """Adapt the current strategy_result_v1 envelope without changing Strategies.

    The caller must supply point-in-time board/context and the exact effective
    parameter snapshot. Rejected results are not recommendation events.
    """
    if result.get("result_contract") != "strategy_result_v1":
        raise ValueError("unsupported Strategy result contract")
    if result.get("passed") is not True or result.get("candidate") is not True:
        raise ValueError("only passed candidate results can be recommendation snapshots")
    payload = result.get("payload")
    if not isinstance(payload, Mapping):
        raise ValueError("strategy result payload is missing")
    recommendation = {
        **dict(payload),
        "code": result.get("stock_code") or payload.get("code"),
        "board": board,
        "signal_date": payload.get("signal_date") or payload.get("source_signal_date") or result.get("trade_date"),
        "decision_date": result.get("trade_date"),
        "signal_timestamp": signal_timestamp or payload.get("signal_timestamp"),
        "decision_timestamp": decision_timestamp or payload.get("decision_timestamp"),
        "event_occurrence_id": event_occurrence_id or payload.get("event_occurrence_id"),
        "decision_price": decision_price if decision_price is not None else payload.get("decision_price"),
        "decision_price_definition": decision_price_definition or payload.get("decision_price_definition"),
        "decision_price_source": decision_price_source or payload.get("decision_price_source"),
        "recommendation_type": recommendation_type, "track": track,
        "score": result.get("score"),
        "score_components": result.get("score_details") or {},
        "rank": rank if rank is not None else result.get("rank"),
        "top_n": top_n,
        "hard_filter_result": {"passed": result.get("passed"),
                               "reject_reasons": result.get("reject_reasons") or []},
        "data_readiness": result.get("data_status", "UNKNOWN"),
    }
    strategy = {
        "strategy_id": result.get("strategy_id"),
        "version": result.get("strategy_version"),
        "parameter_version": result.get("parameter_version"),
        "parameter_sha256": result.get("parameter_sha256"),
    }
    return build_recommendation_snapshot(
        recommendation, strategy=strategy, parameters=parameters,
        score_profile=score_profile, context=context, lineage=lineage,
    )
