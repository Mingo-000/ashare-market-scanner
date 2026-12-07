"""Formal, Candidate and Shadow track identity and paired-comparison contracts."""
from __future__ import annotations

import hashlib
import json
from typing import Any, Iterable, Mapping


TRACKS = {"FORMAL", "CANDIDATE", "SHADOW"}


def build_track_descriptor(*, track: str, strategy_id: str, version: str,
                           parameters: Mapping[str, Any], score_profile: Mapping[str, Any] | None = None,
                           source_commit: str | None = None) -> dict[str, Any]:
    normalized = track.upper()
    if normalized not in TRACKS:
        raise ValueError(f"track must be one of {sorted(TRACKS)}")
    payload = {"track": normalized, "strategy_id": strategy_id, "version": version,
               "parameters": dict(parameters), "score_profile": dict(score_profile or {}),
               "source_commit": source_commit}
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str).encode()
    payload["track_sha256"] = hashlib.sha256(raw).hexdigest()
    payload["production_eligible"] = normalized == "FORMAL"
    return payload


def compare_paired_tracks(formal_events: Iterable[Mapping[str, Any]],
                          candidate_events: Iterable[Mapping[str, Any]], *,
                          key_fields: tuple[str, ...] = ("signal_date", "board", "code"),
                          return_field: str = "net_return_pct",
                          maturity_field: str | None = "outcome_status") -> dict[str, Any]:
    def index(rows):
        result = {}
        for row in rows:
            key = tuple(str(row.get(k, "")) for k in key_fields)
            if key in result:
                raise ValueError(f"duplicate paired track key: {key}")
            result[key] = dict(row)
        return result
    formal, candidate = index(formal_events), index(candidate_events)
    common = sorted(set(formal) & set(candidate))
    pairs = []
    immature_pairs = invalid_return_pairs = 0
    for key in common:
        left, right = formal[key], candidate[key]
        if maturity_field and (
            left.get(maturity_field) != "MATURED" or right.get(maturity_field) != "MATURED"
        ):
            immature_pairs += 1
            continue
        try:
            formal_value = float(left[return_field])
            candidate_value = float(right[return_field])
        except (TypeError, ValueError, KeyError):
            invalid_return_pairs += 1
            continue
        import math
        if not math.isfinite(formal_value) or not math.isfinite(candidate_value):
            invalid_return_pairs += 1
            continue
        delta = candidate_value - formal_value
        pairs.append({"key": list(key), "formal_return": formal_value,
                      "candidate_return": candidate_value, "delta": delta})
    return {"paired_count": len(pairs), "formal_only_count": len(set(formal)-set(candidate)),
            "candidate_only_count": len(set(candidate)-set(formal)),
            "unmatured_pair_count": immature_pairs,
            "invalid_return_pair_count": invalid_return_pairs,
            "mean_candidate_minus_formal": sum(x["delta"] for x in pairs)/len(pairs) if pairs else None,
            "pairs": pairs, "production_mutation_performed": False}
