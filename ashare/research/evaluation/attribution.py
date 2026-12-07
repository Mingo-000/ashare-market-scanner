"""Evidence-based descriptive attribution; no causal labels are invented."""
from __future__ import annotations

from collections import defaultdict
from typing import Any, Iterable, Mapping


def attribute_performance(events: Iterable[Mapping[str, Any]], *,
                          dimensions: tuple[str, ...] = (
                              "market_regime", "board", "industry", "concept",
                              "liquidity_band", "signal_family", "recommendation_type",
                              "score_band", "horizon",
                          ), return_field: str = "net_return_pct") -> dict[str, Any]:
    rows = [dict(x) for x in events]
    output: dict[str, Any] = {"event_count": len(rows), "dimensions": {}}
    for dimension in dimensions:
        buckets: dict[str, list[float]] = defaultdict(list)
        counts: dict[str, int] = defaultdict(int)
        for row in rows:
            label = row.get(dimension)
            label = "MISSING_OR_UNVERIFIED" if label in (None, "") else str(label)
            counts[label] += 1
            try:
                value = float(row.get(return_field))
            except (TypeError, ValueError):
                continue
            if value == value and abs(value) != float("inf"):
                buckets[label].append(value)
        output["dimensions"][dimension] = {
            label: {"event_count": counts[label], "valid_return_count": len(buckets[label]),
                    "mean_return_pct": sum(buckets[label])/len(buckets[label]) if buckets[label] else None}
            for label in sorted(counts)
        }
    output["interpretation"] = "descriptive_association_only; no causal failure attribution"
    return output
