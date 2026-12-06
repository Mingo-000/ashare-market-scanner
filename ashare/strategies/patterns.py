"""Compatibility re-export; shared A/B feature calculation lives in analysis."""
from ashare.analysis.patterns import evaluate_ab_patterns

__all__ = ["evaluate_ab_patterns"]
