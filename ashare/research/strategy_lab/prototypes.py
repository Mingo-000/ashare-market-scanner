
"""In-memory registry for research-only prototypes; never touches Strategy registry."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Callable, Iterable, Mapping

@dataclass(frozen=True)
class Prototype:
    prototype_id: str
    version: str
    description: str
    evaluator: Callable[[Mapping[str,Any]],Any]
    research_only: bool = True

def validate_prototype(prototype: Prototype) -> None:
    if not prototype.prototype_id.strip() or not prototype.version.strip(): raise ValueError("prototype id and version are required")
    if not prototype.research_only: raise ValueError("research prototypes must remain research_only")
    if not callable(prototype.evaluator): raise ValueError("prototype evaluator must be callable")

def run_prototype(prototype: Prototype, rows: Iterable[Mapping[str,Any]]) -> dict[str,Any]:
    """Run an isolated in-memory hypothesis; no registration, orders or persistence."""
    validate_prototype(prototype)
    results=[prototype.evaluator(dict(row)) for row in rows]
    return {"prototype_id":prototype.prototype_id,"version":prototype.version,"research_only":True,"input_count":len(results),"results":results,"production_mutation_performed":False}
