"""Evidence-only drift summaries; no automatic parameter updates."""
from __future__ import annotations
from typing import Any, Mapping, Sequence

def compare_metric_windows(reference: Sequence[float], current: Sequence[float], *, tolerance: float) -> dict[str,Any]:
    if tolerance < 0: raise ValueError("tolerance cannot be negative")
    if not reference or not current: return {"status":"INSUFFICIENT_DATA","reference_count":len(reference),"current_count":len(current),"mean_delta":None,"drift_detected":False}
    a=sum(map(float,reference))/len(reference); b=sum(map(float,current))/len(current); delta=b-a
    return {"status":"DRIFT_DETECTED" if abs(delta)>tolerance else "STABLE","reference_count":len(reference),"current_count":len(current),"reference_mean":a,"current_mean":b,"mean_delta":delta,"drift_detected":abs(delta)>tolerance,"automatic_action":"NONE"}

def build_change_proposal(*, evidence: Mapping[str,Any], proposed_change: Mapping[str,Any]) -> dict[str,Any]:
    return {"proposal_schema_version":1,"evidence":dict(evidence),"proposed_change":dict(proposed_change),"status":"PENDING_HUMAN_REVIEW","production_mutation_performed":False}
