"""Pure approval gate; never activates production parameters."""
from __future__ import annotations
from typing import Any, Mapping, Sequence
REQUIRED_EVIDENCE = ("dataset_manifest_sha256", "repository_commit_sha", "strategy_id", "strategy_version", "parameter_sha256", "execution_model_version", "out_of_sample_metrics", "walk_forward_summary", "stress_test_summary")
def evaluate_promotion_readiness(evidence: Mapping[str, Any], *, approvals: Sequence[str] = ()) -> dict[str, Any]:
    missing = [key for key in REQUIRED_EVIDENCE if evidence.get(key) in (None, "", {})]
    return {"status": "BLOCKED" if missing or not approvals else "READY_FOR_HUMAN_REVIEW", "missing_evidence": missing, "approvals_recorded": list(approvals), "production_mutation_performed": False, "automatic_parameter_activation": False}
