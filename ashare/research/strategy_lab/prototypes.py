"""In-memory registry for research-only prototypes; never touches Strategy registry."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Callable, Mapping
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
