"""Candidate parameter evaluation with strict chronological data partitions."""
from __future__ import annotations
from typing import Any, Callable, Iterable, Mapping, Sequence
from ashare.research.evaluation.robustness import walk_forward_windows

def evaluate_walk_forward(dates: Sequence[str], candidates: Iterable[Mapping[str,Any]], evaluator: Callable[[Mapping[str,Any],Sequence[str]],Mapping[str,Any]], *, train_size: int, validation_size: int, test_size: int, step: int | None = None, embargo: int = 0) -> list[dict[str,Any]]:
    windows=walk_forward_windows(dates,train_size=train_size,validation_size=validation_size,test_size=test_size,step=step,embargo=embargo)
    candidates=list(candidates)
    results=[]
    for wi,window in enumerate(windows):
        for ci,candidate in enumerate(candidates):
            train=dict(evaluator(candidate,window["train"])); validation=dict(evaluator(candidate,window["validation"])); test=dict(evaluator(candidate,window["test"]))
            results.append({"window_index":wi,"candidate_index":ci,"candidate":dict(candidate),"train":train,"validation":validation,"test":test,"selection_scope":"train_and_validation_only","test_used_for_selection":False})
    return results
