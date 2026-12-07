"""Research-only orchestration for outcome evaluation and feedback proposals.

This is a callable library entry point, not a scheduled job. It reads supplied
snapshots/outcomes and emits structured evidence; it never writes Strategy config.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Iterable, Mapping

from ashare.storage.paths import research_root

from ashare.research.evaluation.attribution import attribute_performance
from ashare.research.evaluation.performance import (
    evaluate_performance, evaluate_fixed_horizons, summarize_signal_potential,
)
from ashare.research.governance.promotion_gate import evaluate_promotion_readiness
from ashare.research.monitoring.drift import compare_metric_windows, build_change_proposal


def build_performance_feedback(*, events: Iterable[Mapping[str, Any]],
                               evidence: Mapping[str, Any],
                               proposed_change: Mapping[str, Any] | None = None,
                               return_field: str = "net_return_pct",
                               baseline_values: list[float] | None = None,
                               current_values: list[float] | None = None,
                               drift_tolerance: float = 0.0,
                               approvals: tuple[str, ...] = ()) -> dict[str, Any]:
    rows = [dict(x) for x in events]
    performance = evaluate_performance(rows, return_field=return_field)
    fixed_horizons = evaluate_fixed_horizons(rows)
    signal_potential = summarize_signal_potential(rows)
    attribution = attribute_performance(rows, return_field=return_field)
    drift = compare_metric_windows(baseline_values or [], current_values or [],
                                   tolerance=drift_tolerance)
    proposal_evidence = dict(evidence)
    proposal_evidence.update({
        "performance_summary_sha256": hashlib.sha256(
            json.dumps({"overall": performance, "fixed_horizons": fixed_horizons,
                        "signal_potential": signal_potential},
                       sort_keys=True, default=str).encode()).hexdigest(),
        "attribution_summary_sha256": hashlib.sha256(
            json.dumps(attribution, sort_keys=True, default=str).encode()).hexdigest(),
        "drift_evidence": drift,
        "sample_count": performance["signal_event_view"]["count"],
        "cohort_accounting": performance["cohort_accounting"],
    })
    gate = evaluate_promotion_readiness(proposal_evidence, approvals=approvals)
    proposal = build_change_proposal(
        evidence=proposal_evidence,
        proposed_change=dict(proposed_change or {"recommendation": "NO_CHANGE"}),
    )
    proposal["status"] = gate["status"]
    proposal["gate"] = gate
    proposal["proposal_id"] = hashlib.sha256(
        json.dumps({"evidence": proposal_evidence, "change": dict(proposed_change or {"recommendation": "NO_CHANGE"})},
                   sort_keys=True, ensure_ascii=False, default=str).encode()
    ).hexdigest()
    return {
        "schema_version": 1, "performance": performance,
        "fixed_horizons": fixed_horizons, "signal_potential": signal_potential,
        "attribution": attribution, "drift": drift,
        "proposal": proposal,
        "governance": {
            "automatic_parameter_activation": False,
            "production_mutation_performed": False,
            "strategy_layer_write_allowed": False,
        },
    }


def save_feedback_proposal(proposal: Mapping[str, Any], *, store_id: str = "feedback_proposals") -> Path:
    """Persist one immutable proposal file; duplicate IDs never overwrite."""
    proposal_id = str(proposal.get("proposal_id") or "")
    if len(proposal_id) != 64 or any(ch not in "0123456789abcdef" for ch in proposal_id.lower()):
        raise ValueError("proposal_id must be a SHA256 hex digest")
    root = research_root(store_id) / "proposals"
    root.mkdir(parents=True, exist_ok=True)
    target = root / f"{proposal_id}.json"
    payload = json.dumps(dict(proposal), ensure_ascii=False, sort_keys=True, indent=2, default=str)
    with target.open("x", encoding="utf-8") as stream:
        stream.write(payload + "\n")
        stream.flush()
    return target
