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
                          return_field: str = "net_return_pct") -> dict[str, Any]:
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
    for key in common:
        try:
            delta = float(candidate[key][return_field]) - float(formal[key][return_field])
        except (TypeError, ValueError, KeyError):
            continue
        pairs.append({"key": list(key), "formal_return": formal[key][return_field],
                      "candidate_return": candidate[key][return_field], "delta": delta})
    return {"paired_count": len(pairs), "formal_only_count": len(set(formal)-set(candidate)),
            "candidate_only_count": len(set(candidate)-set(formal)),
            "mean_candidate_minus_formal": sum(x["delta"] for x in pairs)/len(pairs) if pairs else None,
            "pairs": pairs, "production_mutation_performed": False}
