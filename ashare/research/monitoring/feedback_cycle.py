"""Research-only orchestration for outcome evaluation and feedback proposals.

This is a callable library entry point, not a scheduled job. It reads supplied
snapshots/outcomes and emits structured evidence; it never writes Strategy config.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Iterable, Mapping

from ashare.research.evaluation.attribution import attribute_performance
from ashare.research.evaluation.performance import evaluate_performance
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
    attribution = attribute_performance(rows, return_field=return_field)
    drift = compare_metric_windows(baseline_values or [], current_values or [],
                                   tolerance=drift_tolerance)
    proposal_evidence = dict(evidence)
    proposal_evidence.update({
        "performance_summary_sha256": hashlib.sha256(
            json.dumps(performance, sort_keys=True, default=str).encode()).hexdigest(),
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
    return {
        "schema_version": 1, "performance": performance,
        "attribution": attribution, "drift": drift,
        "proposal": proposal,
        "governance": {
            "automatic_parameter_activation": False,
            "production_mutation_performed": False,
            "strategy_layer_write_allowed": False,
        },
    }
